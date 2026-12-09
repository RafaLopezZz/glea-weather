import json
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from uuid import UUID

import pandas as pd
import pytest

from glea import config, dataset, db, estimate, export_viewer, final_models


RUN = "00000000-0000-4000-8000-000000000001"
SECOND_RUN = "00000000-0000-4000-8000-000000000002"
TODAY = date(2026, 12, 8)
TARGETS = ("tmin", "tmax")
FAMILIES = {"ridge": 0.25, "hgb": 0.75}


def _records(days, updates=None):
    rows = []
    for day in days:
        payload = {target: day.toordinal() for target in TARGETS}
        payload.update((updates or {}).get(day, {}))
        rows.append((day, payload))
    return pd.DataFrame.from_records(rows, columns=("record_date", "payload"))


def _window(cutoff):
    return [cutoff - timedelta(days=offset) for offset in range(6, -1, -1)]


def _read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _mae(target, model, lead_days):
    """MAE de test simulado, distinto por variable, modelo y k."""
    return {"M0": 1, "Ridge-M1": 2, "HGB-M1": 3}[model] + (TARGETS.index(target) * 10) + lead_days / 100


@pytest.fixture
def setup(tmp_path, monkeypatch):
    reports = tmp_path / "reports"
    (reports / "posthoc-horizons").mkdir(parents=True)
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    (reports / "test_results.csv").write_text(
        "target,model,family,mae\n"
        + "".join(f"{t},{m},,{_mae(t, m, 2)}\n" for t in TARGETS for m in ("M0", "Ridge-M1", "HGB-M1"))
        + "tmin,,Ridge,\n",
        encoding="utf-8",
    )
    horizons = reports / "posthoc-horizons" / "horizons.csv"
    horizons.write_text(
        "k,variable,model,mae\n" + "".join(
            f"{k},{t},{m},{_mae(t, m, k)}\n" for k in (2, 3, 4, 5) for t in TARGETS for m in ("M0", "Ridge-M1", "HGB-M1")
        ),
        encoding="utf-8",
    )
    original = {"models": {f"{t}-{f}-M1": {"sha256": sha256(f"{t}-{f}-k2".encode()).hexdigest()}
                           for t in TARGETS for f in FAMILIES}}
    posthoc = {
        "horizons_sha256": sha256(horizons.read_bytes()).hexdigest(),
        "models": {final_models.lead_model_name(t, f, k): {"sha256": sha256(f"{t}-{f}-k{k}".encode()).hexdigest()}
                   for k in (3, 4, 5) for t in TARGETS for f in FAMILIES},
    }
    (models_dir / final_models._MANIFEST).write_text(json.dumps(original), encoding="utf-8")
    (models_dir / final_models._POSTHOC_MANIFEST).write_text(json.dumps(posthoc), encoding="utf-8")
    monkeypatch.setattr(config, "ANALYSIS_ROOT", tmp_path)
    monkeypatch.setattr(config, "REPORTS_DIR", reports)
    monkeypatch.setattr(estimate, "_madrid_today", lambda: TODAY)
    runs = {}
    frames = []

    class Model:
        def __init__(self, value):
            self.value = value

        def predict(self, frame):
            frames.append(frame)
            return [self.value]

    def value(target, family, lead_days):
        return 100 * lead_days + FAMILIES[family] + TARGETS.index(target)

    monkeypatch.setattr(db, "load_records", runs.__getitem__)
    monkeypatch.setattr(final_models, "load_final_models", lambda: {
        (t, f, "M1"): Model(value(t, f, 2)) for t in TARGETS for f in FAMILIES
    })
    monkeypatch.setattr(final_models, "load_lead_models", lambda: {
        (t, f, k): Model(value(t, f, k)) for k in (3, 4, 5) for t in TARGETS for f in FAMILIES
    })
    return {"directory": reports / "estimates", "runs": runs, "frames": frames, "value": value, "models": models_dir}


@pytest.mark.parametrize(("cutoff", "emitted", "refused"), [
    (date(2026, 12, 5), {"today": 3, "tomorrow": 4}, {}),
    (date(2026, 12, 4), {"today": 4, "tomorrow": 5}, {}),
    (date(2026, 12, 3), {"today": 5}, {"tomorrow": (6, "lead_not_supported")}),
    (date(2026, 12, 7), {"tomorrow": 2}, {"today": (1, "lead_not_supported")}),
    (date(2026, 12, 8), {}, {"today": (0, "already_observed"), "tomorrow": (1, "lead_not_supported")}),
    (date(2026, 12, 9), {}, {"today": (-1, "already_observed"), "tomorrow": (0, "already_observed")}),
])
def test_today_and_tomorrow_use_the_lead_of_each_target(setup, cutoff, emitted, refused):
    setup["runs"][RUN] = _records(_window(cutoff))

    assert estimate.main(["--run", RUN]) == (0 if emitted else 1)

    estimates = setup["directory"] / "estimates.jsonl"
    lines = _read(estimates) if estimates.exists() else []
    assert {line["target_role"]: line["lead_days"] for line in lines} == emitted
    for line in lines:
        target_day = date.fromisoformat(line["target_date"])
        assert target_day == TODAY + timedelta(days=line["target_role"] == "tomorrow")
        assert (target_day - date.fromisoformat(line["data_cutoff"])).days == line["lead_days"]
        assert line["data_cutoff"] == cutoff.isoformat()
        assert line["expected_publication"] == (target_day + timedelta(days=4)).isoformat()
    attempts = setup["directory"] / "attempts.jsonl"
    rows = _read(attempts) if attempts.exists() else []
    assert {row["target_role"]: (row["lead_days"], row["reason_code"]) for row in rows} == refused
    for row in rows:
        assert row["data_cutoff"] == cutoff.isoformat() and row["missing"] == []
        assert f"{row['lead_days']}" in row["reason"]


@pytest.mark.parametrize("lead_days", [2, 3, 5])
def test_each_lead_uses_its_model_error_hashes_and_manifest(setup, lead_days):
    setup["runs"][RUN] = _records(_window(TODAY - timedelta(days=lead_days)))
    assert estimate.main(["--run", RUN]) == 0

    line = next(row for row in _read(setup["directory"] / "estimates.jsonl") if row["target_role"] == "today")
    manifest_name = final_models._MANIFEST if lead_days == 2 else final_models._POSTHOC_MANIFEST
    manifest_path = setup["models"] / manifest_name
    assert line["contract_version"] == "1.2.0"
    assert line["reference_model"] == "Ridge-M1"
    assert line["models_manifest_file"] == f"models/{manifest_name}"
    assert line["models_manifest_sha256"] == sha256(manifest_path.read_bytes()).hexdigest()
    assert UUID(line["estimate_id"]).version == 4
    assert line["issued_at"].endswith("+00:00")
    entries = json.loads(manifest_path.read_text(encoding="utf-8"))["models"]
    cutoff = TODAY - timedelta(days=lead_days)
    for target in TARGETS:
        rows = {row["family"]: row for row in line["predictions"][target]}
        assert rows[None] == {
            "model": "M0", "family": None, "predicted_c": cutoff.toordinal(),
            "typical_error_c": _mae(target, "M0", lead_days), "extreme_warning": target == "tmax",
            "model_sha256": None,
        }
        for family, label in (("ridge", "Ridge-M1"), ("hgb", "HGB-M1")):
            name = f"{target}-{family}-M1" if lead_days == 2 else final_models.lead_model_name(target, family, lead_days)
            assert rows[family]["predicted_c"] == setup["value"](target, family, lead_days)
            assert rows[family]["typical_error_c"] == _mae(target, label, lead_days)
            assert rows[family]["model_sha256"] == entries[name]["sha256"]


def test_both_roles_of_a_run_share_one_issued_at(setup, monkeypatch):
    clock = iter(f"2026-12-08T20:48:{second:02d}+00:00" for second in range(60))
    monkeypatch.setattr(estimate, "_utc_now", lambda: next(clock))
    setup["runs"][RUN] = _records(_window(date(2026, 12, 5)))

    assert estimate.main(["--run", RUN]) == 0
    lines = _read(setup["directory"] / "estimates.jsonl")
    assert [line["target_role"] for line in lines] == ["today", "tomorrow"]
    assert lines[0]["issued_at"] == lines[1]["issued_at"]


def test_inputs_are_never_later_than_l_and_ignore_later_partial_days(setup):
    cutoff = date(2026, 12, 5)
    before, after = cutoff - timedelta(days=7), cutoff + timedelta(days=1)
    setup["runs"][RUN] = _records([before, *_window(cutoff), after], {after: {"tmax": "Ip"}})

    assert estimate.main(["--run", RUN]) == 0

    lines = _read(setup["directory"] / "estimates.jsonl")
    assert len(lines) == 2 and len(setup["frames"]) == 8
    for line in lines:
        assert line["inputs"] == [
            {"date": day.isoformat(), "tmin": day.toordinal(), "tmax": day.toordinal()} for day in _window(cutoff)
        ]
        assert all(date.fromisoformat(item["date"]) <= cutoff for item in line["inputs"])
    for frame in setup["frames"]:
        lead_days = (frame.index[0].date() - cutoff).days
        assert list(frame.columns) == dataset.m1_features(lead_days)
        for target in TARGETS:
            values = [frame.iloc[0][f"{target}_lag{lag}"] for lag in dataset.lags(lead_days)]
            assert values == [day.toordinal() for day in reversed(_window(cutoff))]
        assert after.toordinal() not in frame.iloc[0].to_numpy()


def test_missing_input_refuses_both_roles_without_falling_back(setup, capsys):
    cutoff = date(2026, 12, 5)
    missing = cutoff - timedelta(days=2)
    older = _window(missing - timedelta(days=1))
    setup["runs"][RUN] = _records(
        sorted(set(older + _window(cutoff))), {missing: {"tmin": None, "tmax": "no numérico"}},
    )

    assert estimate.main(["--run", RUN]) == 1

    assert not (setup["directory"] / "estimates.jsonl").exists()
    assert not setup["frames"]
    attempts = _read(setup["directory"] / "attempts.jsonl")
    assert [(row["target_role"], row["lead_days"]) for row in attempts] == [("today", 3), ("tomorrow", 4)]
    for row in attempts:
        assert row["attempted_at"].endswith("+00:00")
        assert row["acquisition_run_id"] == RUN
        assert row["data_cutoff"] == cutoff.isoformat()
        assert row["reason_code"] == "missing_input"
        assert row["missing"] == [{"date": missing.isoformat(), "variables": ["tmin", "tmax"]}]
        assert f"{missing.isoformat()}: tmin, tmax" in row["reason"]
    assert attempts[0]["reason"] in capsys.readouterr().err


def test_no_complete_day_records_both_roles_without_lead(setup):
    setup["runs"][RUN] = _records([TODAY], {TODAY: {"tmax": "NaN"}})

    assert estimate.main(["--run", RUN]) == 1

    attempts = _read(setup["directory"] / "attempts.jsonl")
    assert [(row["target_role"], row["target_date"]) for row in attempts] == [
        ("today", TODAY.isoformat()), ("tomorrow", (TODAY + timedelta(days=1)).isoformat()),
    ]
    for row in attempts:
        assert (row["data_cutoff"], row["lead_days"], row["reason_code"], row["missing"]) == (
            None, None, "no_published_data", [],
        )


def test_registry_keeps_previous_bytes_and_ignores_duplicates(setup, capsys):
    path = setup["directory"] / "estimates.jsonl"
    path.parent.mkdir(parents=True)
    legacy = (json.dumps({"estimate_id": "legacy", "acquisition_run_id": "legacy-run",
                          "target_date": "2026-12-07"}) + "\r\n").encode()
    path.write_bytes(legacy)
    setup["runs"][RUN] = _records(_window(date(2026, 12, 5)))
    setup["runs"][SECOND_RUN] = _records(_window(date(2026, 12, 4)))

    assert estimate.main(["--run", RUN]) == 0
    prefix = path.read_bytes()
    assert prefix.startswith(legacy)
    assert estimate.main(["--run", SECOND_RUN]) == 0
    after = path.read_bytes()
    assert after.startswith(prefix)
    assert b"\r" not in after[len(legacy):]
    assert [row["acquisition_run_id"] for row in _read(path)] == ["legacy-run", RUN, RUN, SECOND_RUN, SECOND_RUN]
    assert estimate.main(["--run", RUN]) == 0
    assert path.read_bytes() == after
    assert "ya existe" in capsys.readouterr().out.lower()


def test_new_emissions_have_a_role_and_validate_against_contract_1_2_0(setup):
    setup["runs"][RUN] = _records(_window(date(2026, 12, 4)))
    assert estimate.main(["--run", RUN]) == 0

    validator = export_viewer._validators()["latest"]
    for line in _read(setup["directory"] / "estimates.jsonl"):
        assert line["target_role"] in ("today", "tomorrow")
        provenance = export_viewer._provenance(line)
        for variable in TARGETS:
            body = export_viewer._estimate_body(line, variable, None, provenance)
            validator.validate(body)
            assert (body["leadDays"], body["targetRole"], body["referenceModel"]) == (
                line["lead_days"], line["target_role"], "Ridge-M1",
            )


def test_verification_requires_both_observations_and_only_appends(setup):
    directory, runs = setup["directory"], setup["runs"]
    runs[RUN] = _records(_window(date(2026, 12, 5)))
    emission = directory / "estimates.jsonl"
    verification = directory / "verifications.jsonl"
    assert estimate.main(["--run", RUN]) == 0
    issued = {row["target_date"]: row for row in _read(emission)}
    original_hash = sha256(emission.read_bytes()).digest()
    runs[SECOND_RUN] = _records([TODAY], {TODAY: {"tmin": "6,5", "tmax": "Ip"}})

    assert estimate.main(["--verify", "--run", SECOND_RUN]) == 0
    assert not verification.exists()

    observed = {"tmin": 6.5, "tmax": 27.0}
    runs[SECOND_RUN] = _records([TODAY], {TODAY: observed})
    assert estimate.main(["--verify", "--run", SECOND_RUN]) == 0
    [line] = _read(verification)
    entry = issued[TODAY.isoformat()]
    assert line["estimate_id"] == entry["estimate_id"]
    assert line["verification_run_id"] == SECOND_RUN
    assert line["verified_at"].endswith("+00:00")
    assert line["observed_c"] == observed
    for target in TARGETS:
        assert line["absolute_errors_c"][target] == [
            {"model": p["model"], "family": p["family"], "abs_error_c": abs(observed[target] - p["predicted_c"])}
            for p in entry["predictions"][target]
        ]
    verified = verification.read_bytes()
    assert estimate.main(["--verify", "--run", SECOND_RUN]) == 0
    assert sha256(emission.read_bytes()).digest() == original_hash
    assert verification.read_bytes() == verified


def test_extreme_warnings_use_strict_thresholds(setup, monkeypatch):
    setup["runs"][RUN] = _records(_window(date(2026, 12, 6)))
    monkeypatch.setattr(final_models, "load_final_models", lambda: {
        ("tmin", "ridge", "M1"): type("M", (), {"predict": lambda self, f: [config.EXTREME_TMIN_BELOW - 0.1]})(),
        ("tmin", "hgb", "M1"): type("M", (), {"predict": lambda self, f: [config.EXTREME_TMIN_BELOW]})(),
        ("tmax", "ridge", "M1"): type("M", (), {"predict": lambda self, f: [config.EXTREME_TMAX_ABOVE + 0.1]})(),
        ("tmax", "hgb", "M1"): type("M", (), {"predict": lambda self, f: [config.EXTREME_TMAX_ABOVE]})(),
    })
    assert estimate.main(["--run", RUN]) == 0

    line = next(row for row in _read(setup["directory"] / "estimates.jsonl") if row["lead_days"] == 2)
    for target in TARGETS:
        by_family = {p["family"]: p["extreme_warning"] for p in line["predictions"][target]}
        assert by_family == {"ridge": True, "hgb": False, None: target == "tmax"}


def test_horizons_mismatch_prevents_lead_emission(setup, capsys):
    (config.REPORTS_DIR / "posthoc-horizons" / "horizons.csv").write_text("k,variable,model,mae\n", encoding="utf-8")
    setup["runs"][RUN] = _records(_window(date(2026, 12, 5)))

    assert estimate.main(["--run", RUN]) == 1
    assert "horizons.csv" in capsys.readouterr().err
    assert not (setup["directory"] / "estimates.jsonl").exists()


def test_rejected_models_prevent_emission(setup, monkeypatch, capsys):
    def reject_models():
        raise ValueError("El SHA-256 del modelo no coincide.")

    monkeypatch.setattr(final_models, "load_lead_models", reject_models)
    setup["runs"][RUN] = _records(_window(date(2026, 12, 5)))
    assert estimate.main(["--run", RUN]) == 1
    assert "SHA-256" in capsys.readouterr().err
    assert not (setup["directory"] / "estimates.jsonl").exists()


def test_issuance_date_is_the_current_day_in_madrid(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 8, 23, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(estimate, "datetime", Clock)
    assert estimate._madrid_today() == date(2026, 12, 9)


def test_invalid_uuid_is_usage_error_without_loading_records(monkeypatch, capsys):
    monkeypatch.setattr(db, "load_records", lambda _: pytest.fail("No debe consultar el run"))

    with pytest.raises(SystemExit) as exc:
        estimate.main(["--run", "not-a-uuid"])

    assert exc.value.code == 2
    assert "UUID" in capsys.readouterr().err
