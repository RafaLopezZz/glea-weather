import csv
import json
from hashlib import sha256

import pytest

from glea import config, post_metrics


_MODELS = ("M0", "Ridge-M1", "Ridge-M2", "HGB-M1", "HGB-M2")


@pytest.fixture
def reports(tmp_path, monkeypatch):
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setattr(config, "REPORTS_DIR", reports)
    monkeypatch.setattr(config, "FIGURES_DIR", tmp_path / "figures")
    return reports


def _write_inputs(reports, rows, predictions_hash=None):
    hashes = {}
    for target in ("tmin", "tmax"):
        data = target.encode()
        (reports / f"dataset_{target}.csv").write_bytes(data)
        hashes[target] = sha256(data).hexdigest()
    path = reports / "test_predictions.csv"
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("record_date", "target", "observed", *_MODELS))
        writer.writerows(rows)
    protocol = {"dataset_sha256": hashes}
    if predictions_hash is not None:
        protocol["test_predictions_sha256"] = (
            sha256(path.read_bytes()).hexdigest() if predictions_hash == "actual" else predictions_hash
        )
    (reports / "protocol_frozen.json").write_text(json.dumps(protocol), encoding="utf-8")


def _run(reports):
    post_metrics.main()
    return json.loads((reports / "post_metrics.json").read_text(encoding="utf-8"))


def _metric(result, target, model, subset):
    return next(row for row in result["metrics"]
                if (row["target"], row["model"], row["subset"]) == (target, model, subset))


def test_bias_and_skill_use_same_subset_baseline(reports):
    _write_inputs(reports, [
        ("2024-01-01", "tmin", 2, 6, 2, 1, 0, 3),
        ("2024-04-01", "tmin", 8, 10, 8, 9, 8, 8),
    ])
    result = _run(reports)
    baseline = _metric(result, "tmin", "M0", "all")
    perfect = _metric(result, "tmin", "Ridge-M1", "all")
    assert (baseline["mae"], baseline["bias"], baseline["skill"]) == (3, 3, 0)
    assert (perfect["mae"], perfect["bias"], perfect["skill"]) == (0, 0, 1)
    extreme = _metric(result, "tmin", "Ridge-M2", "extreme")
    assert (extreme["bias"], extreme["skill"]) == (-1, 0.75)


def test_extremes_use_observed_values_and_strict_thresholds(reports):
    _write_inputs(reports, [
        ("2024-01-01", "tmin", 4, 6, 6, 6, 6, 6),
        ("2024-01-02", "tmin", 5, 1, 1, 1, 1, 1),
        ("2024-01-03", "tmax", 36, 32, 32, 32, 32, 32),
        ("2024-01-04", "tmax", 35, 40, 40, 40, 40, 40),
    ])
    result = _run(reports)
    for target, bias in (("tmin", 2), ("tmax", -4)):
        row = _metric(result, target, "Ridge-M1", "extreme")
        assert (row["n"], row["bias"]) == (1, bias)


def test_december_is_djf(reports):
    _write_inputs(reports, [("2024-12-01", "tmin", 6, 7, 7, 7, 7, 7)])
    result = _run(reports)
    assert _metric(result, "tmin", "M0", "DJF")["n"] == 1
    assert _metric(result, "tmin", "M0", "SON")["n"] == 0


@pytest.mark.parametrize("filename", ["test_predictions.csv", "dataset_tmin.csv", "dataset_tmax.csv"])
def test_hash_mismatch_stops_before_reading_predictions_or_writing(reports, filename):
    _write_inputs(reports, [], predictions_hash="actual")
    (reports / filename).write_bytes(b"modificado")
    before = {path.name: path.read_bytes() for path in reports.iterdir()}
    with pytest.raises(ValueError, match=filename.replace(".", r"\.")):
        _run(reports)
    assert {path.name: path.read_bytes() for path in reports.iterdir()} == before
    assert not config.FIGURES_DIR.exists()


def test_small_extreme_sample_keeps_delta_but_has_no_interval(reports):
    _write_inputs(reports, [("2024-01-01", "tmin", 2, 7, 4, 3, 2, 5)])
    result = _run(reports)
    row = _metric(result, "tmin", "Ridge-M1", "extreme")
    assert row["note"] == "muestra pequeña"
    ridge = next(row for row in result["extreme_deltas"]
                 if (row["target"], row["family"]) == ("tmin", "Ridge"))
    assert ridge["delta_mae"] == -1
    assert ridge["ci_lower"] is None and ridge["ci_upper"] is None
    assert "Sin IC" in (reports / "post_metrics.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("registered", [False, True])
def test_bootstrap_at_twenty_and_exports_keep_protocol(reports, registered):
    _write_inputs(reports, [
        (f"2024-01-{day:02}", "tmin", 3, 9, 5, 4, 6, 7) for day in range(1, 21)
    ], predictions_hash="actual" if registered else None)
    original = (reports / "protocol_frozen.json").read_bytes()
    result = _run(reports)
    assert (reports / "protocol_frozen.json").read_bytes() == original
    digest = sha256((reports / "test_predictions.csv").read_bytes()).hexdigest()
    assert result["test_predictions_sha256"] == digest
    assert result["test_predictions_hash_verified"] is registered
    assert result["dataset_sha256"] == json.loads(original)["dataset_sha256"]
    ridge = next(row for row in result["extreme_deltas"]
                 if (row["target"], row["family"]) == ("tmin", "Ridge"))
    assert (ridge["delta_mae"], ridge["ci_lower"], ridge["ci_upper"]) == (-1, -1, -1)
    assert _metric(result, "tmin", "Ridge-M1", "extreme")["note"] == ""
    markdown = (reports / "post_metrics.md").read_text(encoding="utf-8")
    assert markdown.startswith(result["header"] + "\n\n")
    assert digest in markdown
    with (reports / "post_metrics.csv").open(newline="", encoding="utf-8") as file:
        assert file.readline().strip() == "# " + result["header"]
        rows = list(csv.DictReader(file))
    assert list(rows[0]) == ["target", "model", "subset", "n", "mae", "bias", "skill", "note"]
    assert len(rows) == 60
    assert {path.name for path in config.FIGURES_DIR.iterdir()} == {
        "post_mae_by_season.png", "post_bias_extremes.png",
    }
