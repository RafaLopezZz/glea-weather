import json
from datetime import date, timedelta
from hashlib import sha256
from uuid import UUID

import pandas as pd
import pytest

from glea import config, dataset, db, estimate, final_models


RUN = "00000000-0000-4000-8000-000000000001"
SECOND_RUN = "00000000-0000-4000-8000-000000000002"
CUTOFF = date(2026, 11, 12)
TARGET = CUTOFF + timedelta(days=2)
TARGETS = ("tmin", "tmax")


def _records(days, updates=None):
    rows = []
    for day in days:
        payload = {target: day.toordinal() for target in TARGETS}
        payload.update((updates or {}).get(day, {}))
        rows.append((day, payload))
    return pd.DataFrame.from_records(rows, columns=("record_date", "payload"))


def _window(cutoff=CUTOFF):
    return [cutoff - timedelta(days=offset) for offset in range(6, -1, -1)]


def _read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    reports = tmp_path / "reports"
    reports.mkdir()
    models = tmp_path / "models"
    models.mkdir()
    manifest = models / "models_manifest.json"
    manifest.write_text('{"models": {}}\n', encoding="utf-8")
    (reports / "test_results.csv").write_text(
        "target,model,mae\n"
        "tmin,M0,1.25\ntmin,Ridge-M1,2.25\ntmin,HGB-M1,3.25\n"
        "tmax,M0,4.25\ntmax,Ridge-M1,5.25\ntmax,HGB-M1,6.25\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "ANALYSIS_ROOT", tmp_path)
    monkeypatch.setattr(config, "REPORTS_DIR", reports)
    runs = {RUN: _records(_window())}
    frames = []

    class Model:
        def __init__(self, value):
            self.value = value

        def predict(self, frame):
            frames.append(frame)
            return [self.value]

    monkeypatch.setattr(db, "load_records", runs.__getitem__)
    monkeypatch.setattr(final_models, "load_final_models", lambda: {
        ("tmin", "ridge", "M1"): Model(config.EXTREME_TMIN_BELOW - 0.1),
        ("tmin", "hgb", "M1"): Model(config.EXTREME_TMIN_BELOW),
        ("tmax", "ridge", "M1"): Model(config.EXTREME_TMAX_ABOVE + 0.1),
        ("tmax", "hgb", "M1"): Model(config.EXTREME_TMAX_ABOVE),
    })
    return reports / "estimates", manifest, runs, frames


def test_inference_uses_exact_window_and_ignores_later_partial_days(setup):
    directory, manifest, runs, frames = setup
    before = CUTOFF - timedelta(days=7)
    after = CUTOFF + timedelta(days=1)
    runs[RUN] = _records(
        [before, *_window(), after, TARGET],
        {after: {"tmin": "Ip"}, TARGET: {"tmax": None}},
    )

    assert estimate.main(["--run", RUN]) == 0

    [line] = _read(directory / "estimates.jsonl")
    assert UUID(line["estimate_id"]).version == 4
    assert line["issued_at"].endswith("+00:00")
    assert line["acquisition_run_id"] == RUN
    assert line["training_run_id"] == config.RUN_ID
    assert line["data_cutoff"] == CUTOFF.isoformat()
    assert line["target_date"] == TARGET.isoformat()
    assert line["expected_publication"] == (TARGET + timedelta(days=4)).isoformat()
    assert line["models_manifest_sha256"] == sha256(manifest.read_bytes()).hexdigest()
    assert line["inputs"] == [
        {"date": day.isoformat(), "tmin": day.toordinal(), "tmax": day.toordinal()} for day in _window()
    ]
    assert len(frames) == 4
    for frame in frames:
        assert list(frame.columns) == dataset.M1_FEATURES
        assert list(frame.index) == [pd.Timestamp(TARGET)]
        for target in TARGETS:
            assert [
                frame.iloc[0][f"{target}_lag{lag}"] for lag in range(2, 9)
            ] == [day.toordinal() for day in reversed(_window())]
    assert all(date.fromisoformat(item["date"]) < TARGET - timedelta(days=1) for item in line["inputs"])


def test_incomplete_window_records_reason_without_falling_back(setup, capsys):
    directory, _, runs, frames = setup
    missing = CUTOFF - timedelta(days=2)
    older_days = _window(missing - timedelta(days=1))
    runs[RUN] = _records(
        sorted(set(older_days + _window())), {missing: {"tmin": None, "tmax": "no numérico"}},
    )

    assert estimate.main(["--run", RUN]) == 1

    assert not (directory / "estimates.jsonl").exists()
    assert not frames
    [attempt] = _read(directory / "attempts.jsonl")
    assert attempt["attempted_at"].endswith("+00:00")
    assert attempt["acquisition_run_id"] == RUN
    assert attempt["data_cutoff"] == CUTOFF.isoformat()
    assert attempt["target_date"] == TARGET.isoformat()
    assert attempt["reason_code"] == "missing_input"
    assert attempt["missing"] == [{"date": missing.isoformat(), "variables": ["tmin", "tmax"]}]
    assert f"{missing.isoformat()}: tmin, tmax" in attempt["reason"]
    assert attempt["reason"] in capsys.readouterr().err


def test_no_complete_day_records_null_cutoff(setup):
    directory, _, runs, _ = setup
    runs[RUN] = _records([CUTOFF], {CUTOFF: {"tmax": "NaN"}})

    assert estimate.main(["--run", RUN]) == 1

    [attempt] = _read(directory / "attempts.jsonl")
    assert attempt["data_cutoff"] is None
    assert attempt["target_date"] is None
    assert attempt["reason_code"] == "no_published_data"
    assert attempt["missing"] == []
    assert f"{CUTOFF.isoformat()}: tmax" in attempt["reason"]


def test_appends_preserving_prefix_and_ignores_duplicate(setup, capsys):
    directory, _, runs, frames = setup
    runs[SECOND_RUN] = _records(_window(CUTOFF + timedelta(days=1)))
    path = directory / "estimates.jsonl"

    assert estimate.main(["--run", RUN]) == 0
    prefix = path.read_bytes()
    assert estimate.main(["--run", SECOND_RUN]) == 0
    after = path.read_bytes()
    assert sha256(after[:len(prefix)]).digest() == sha256(prefix).digest()
    assert after.count(b"\n") == 2
    assert b"\r" not in after
    assert [row["acquisition_run_id"] for row in _read(path)] == [RUN, SECOND_RUN]
    assert estimate.main(["--run", RUN]) == 0
    assert path.read_bytes() == after
    assert len(frames) == 8
    assert "ya existe" in capsys.readouterr().out.lower()


def test_verification_requires_both_observations_and_only_appends(setup):
    directory, _, runs, _ = setup
    emission = directory / "estimates.jsonl"
    verification = directory / "verifications.jsonl"
    assert estimate.main(["--run", RUN]) == 0
    [issued] = _read(emission)
    original_hash = sha256(emission.read_bytes()).digest()
    runs[SECOND_RUN] = _records([TARGET], {TARGET: {"tmin": "6,5", "tmax": "Ip"}})

    assert estimate.main(["--verify", "--run", SECOND_RUN]) == 0
    assert not verification.exists()

    observed = {"tmin": 6.5, "tmax": 27.0}
    runs[SECOND_RUN] = _records([TARGET], {TARGET: observed})
    assert estimate.main(["--verify", "--run", SECOND_RUN]) == 0
    [line] = _read(verification)
    assert line["estimate_id"] == issued["estimate_id"]
    assert line["verification_run_id"] == SECOND_RUN
    assert line["verified_at"].endswith("+00:00")
    assert line["observed_c"] == observed
    for target in TARGETS:
        assert line["absolute_errors_c"][target] == [
            {"model": p["model"], "family": p["family"], "abs_error_c": abs(observed[target] - p["predicted_c"])}
            for p in issued["predictions"][target]
        ]
    verified = verification.read_bytes()
    assert estimate.main(["--verify", "--run", SECOND_RUN]) == 0
    assert sha256(emission.read_bytes()).digest() == original_hash
    assert verification.read_bytes() == verified


def test_predictions_use_test_mae_and_strict_extreme_thresholds(setup):
    directory, _, _, _ = setup
    assert estimate.main(["--run", RUN]) == 0

    [line] = _read(directory / "estimates.jsonl")
    for target, offset in (("tmin", 0), ("tmax", 3)):
        by_family = {p["family"]: p for p in line["predictions"][target]}
        assert by_family[None] == {
            "model": "M0",
            "family": None,
            "predicted_c": CUTOFF.toordinal(),
            "typical_error_c": 1.25 + offset,
            "extreme_warning": target == "tmax",
        }
        assert by_family["ridge"]["typical_error_c"] == 2.25 + offset
        assert by_family["hgb"]["typical_error_c"] == 3.25 + offset
        assert by_family["ridge"]["extreme_warning"] is True
        assert by_family["hgb"]["extreme_warning"] is False


def test_invalid_uuid_is_usage_error_without_loading_records(monkeypatch, capsys):
    monkeypatch.setattr(db, "load_records", lambda _: pytest.fail("No debe consultar el run"))

    with pytest.raises(SystemExit) as exc:
        estimate.main(["--run", "not-a-uuid"])

    assert exc.value.code == 2
    assert "UUID" in capsys.readouterr().err


def test_rejected_models_prevent_emission(setup, monkeypatch, capsys):
    directory, _, _, _ = setup

    def reject_models():
        raise ValueError("El SHA-256 del modelo no coincide.")

    monkeypatch.setattr(final_models, "load_final_models", reject_models)
    assert estimate.main(["--run", RUN]) == 1
    assert "SHA-256" in capsys.readouterr().err
    assert not (directory / "estimates.jsonl").exists()
