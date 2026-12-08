from hashlib import sha256
import json

import pandas as pd
import pytest
from sklearn.pipeline import Pipeline

from glea import config, dataset, explore


def test_precipitation_cutoff():
    dates = pd.date_range("2022-01-01", periods=100)
    precipitation = pd.Series(0.0, index=dates)
    precipitation.iloc[-3] = 0.1
    expected = explore.rain_features(precipitation).iloc[-1]
    assert tuple(expected) == pytest.approx((0, 0.1, 0.1))
    precipitation.iloc[-2:] = [40, 100]
    pd.testing.assert_series_equal(explore.rain_features(precipitation).iloc[-1], expected)


@pytest.mark.parametrize(("rain", "gap", "expected"), [
    (-3, None, 0), (-13, None, 10), (-13, -8, None),
    (-130, -123, 120), (None, None, 120),
])
def test_dry_days(rain, gap, expected):
    precipitation = pd.Series(0.0, index=pd.date_range("2022-01-01", periods=140))
    if rain is not None:
        precipitation.iloc[rain] = 0.1
    if gap is not None:
        precipitation.iloc[gap] = float("nan")
    result = explore.rain_features(precipitation)["dry_days"].iloc[-1]
    if expected is None:
        assert pd.isna(result)
    else:
        assert result == expected


def test_calendar_start_does_not_count_as_dry():
    precipitation = pd.Series(0.0, index=pd.date_range("2022-01-01", periods=91))
    result = explore.rain_features(precipitation).iloc[-1]
    assert result["prec_30"] == 0
    assert pd.isna(result["dry_days"])
    assert pd.isna(result["prec_90"])


def test_accumulations_require_complete_windows():
    precipitation = pd.Series(1.0, index=pd.date_range("2022-01-01", periods=100))
    result = explore.rain_features(precipitation).iloc[-1]
    assert (result["prec_30"], result["prec_90"]) == (30, 90)
    precipitation.iloc[-32] = float("nan")  # D−31 está dentro del acumulado de 30 días.
    result = explore.rain_features(precipitation).iloc[-1]
    assert result[["prec_30", "prec_90"]].isna().all()


def test_temporal_folds():
    dates = pd.date_range("2019-01-01", periods=30, freq="2D")
    train = pd.DataFrame(index=dates)
    folds = list(explore.training_folds(train))
    assert len(folds) == 5
    for fitting, scoring in folds:
        assert dates[fitting].max() < dates[scoring].min()


def test_metrics_use_observed_extremes_and_signed_bias():
    observed = pd.Series([36., 35., 30.])
    metrics = explore.validation_metrics("tmax", observed, pd.Series([34., 36., 40.]))
    assert metrics["n"] == 3
    assert metrics["mae"] == pytest.approx(13 / 3)
    assert metrics["rmse"] == pytest.approx((105 / 3) ** .5)
    assert metrics["bias"] == 3
    assert metrics["extreme_n"] == 1
    assert metrics["extreme_mae"] == 2
    assert metrics["extreme_note"] == "muestra pequeña"


def test_first_grid_candidate_wins_ties(monkeypatch):
    dates = pd.date_range("2019-01-01", periods=12)
    train = pd.DataFrame({"x": 1., "target": 0.}, index=dates)
    fitted = []

    def fit(self, inputs, observed):
        fitted.append(self.named_steps["model"].alpha)
        return self

    monkeypatch.setattr(Pipeline, "fit", fit)
    monkeypatch.setattr(Pipeline, "predict", lambda self, inputs: [0.] * len(inputs))
    _, params, score = explore.select_model("Ridge", ["x"], train)
    assert set(fitted[:-1]) == set(config.RIDGE_GRID["alpha"])
    assert fitted[-1] == params["alpha"] == config.RIDGE_GRID["alpha"][0]
    assert score == 0


def test_exploration_excludes_test_and_preserves_frozen_files(monkeypatch, tmp_path):
    dates = pd.date_range("2021-08-01", "2024-01-04")
    test_start = pd.Timestamp(config.SPLIT_BOUNDS["test"][0])
    records = pd.DataFrame({
        "record_date": dates[::-1],
        "payload": [
            {"tmin": 4, "tmax": 36, "prec": "0,1"} if day < test_start else None
            for day in dates[::-1]
        ],
    })
    gap = records.index[records["record_date"] == "2022-05-01"][0]
    records.at[gap, "payload"] = {"tmin": 4, "tmax": 36, "prec": "Acum"}
    reports = tmp_path / "reports"
    figures = tmp_path / "figures"
    reports.mkdir()
    monkeypatch.setattr(config, "REPORTS_DIR", reports)
    monkeypatch.setattr(config, "FIGURES_DIR", figures)
    monkeypatch.setattr(explore, "HGB_GRID", {key: values[:2] for key, values in explore.HGB_GRID.items()})
    frozen = [
        reports / name for name in (
            "protocol_frozen.json", "test_results.md", "test_predictions.csv", "validation.csv",
            "selected.json", "dataset_tmin.csv", "dataset_tmax.csv", "post_metrics.json",
        )
    ]
    for path in frozen:
        path.write_text(path.name, encoding="utf-8")
    before = {path: sha256(path.read_bytes()).hexdigest() for path in frozen}
    (reports / "dataset_summary.json").write_text(json.dumps({
        target: {"rows_by_split": {"validation": 700}} for target in ("tmin", "tmax")
    }), encoding="utf-8")
    calls = {"load": 0, "dataset": 0, "fit": 0, "predict": 0, "metrics": 0}
    original_builder = dataset.build_from_records
    original_metrics = explore.validation_metrics

    def load(run_id):
        assert run_id == config.RUN_ID
        calls["load"] += 1
        return records

    def build(inputs, target, **kwargs):
        assert inputs["record_date"].max() < test_start
        frame = original_builder(inputs, target, **kwargs)
        assert frame.index.max() < test_start
        calls["dataset"] += 1
        return frame

    def fit(self, inputs, observed):
        assert inputs.index.max() < pd.Timestamp("2022-01-01")
        assert inputs.index.is_monotonic_increasing
        assert observed.index.equals(inputs.index)
        calls["fit"] += 1
        return self

    def predict(self, inputs):
        assert inputs.index.max() < test_start
        calls["predict"] += 1
        return [14.] * len(inputs)

    def metrics(target, observed, predicted):
        assert pd.Timestamp("2022-01-01") <= observed.index.min() <= observed.index.max() < test_start
        calls["metrics"] += 1
        return original_metrics(target, observed, predicted)

    monkeypatch.setattr(explore.db, "load_records", load)
    monkeypatch.setattr(dataset, "build_from_records", build)
    monkeypatch.setattr(Pipeline, "fit", fit)
    monkeypatch.setattr(Pipeline, "predict", predict)
    monkeypatch.setattr(explore, "validation_metrics", metrics)
    explore.main()

    assert {path: sha256(path.read_bytes()).hexdigest() for path in frozen} == before
    assert calls["load"] == 1 and calls["dataset"] == 2 and calls["metrics"] == 14
    assert calls["fit"] == calls["predict"] > 12
    coverage = json.loads((reports / "explore_coverage.json").read_text(encoding="utf-8"))
    assert coverage["header"] == explore.HEADER
    assert coverage["targets"]["tmax"]["protocol_m2_validation_rows"] == 700
    for target in coverage["targets"].values():
        validation = target["validation"]
        assert validation["calendar_rows"] == 730
        assert validation["discarded_total"] == 90
        assert validation["discarded_by_reason"] == {
            "target": 0, "M2": 7, "dry_days": 1, "prec_30": 30, "prec_90": 90,
        }
    results = json.loads((reports / "explore_results.json").read_text(encoding="utf-8"))
    assert len(results["metrics"]) == 14
    assert all(row["n"] == 640 for row in results["metrics"])
    assert len(results["comparisons"]) == 12
    assert (reports / "explore_results.csv").read_text(encoding="utf-8").startswith(f"# {explore.HEADER}\n")
    assert (reports / "explore_results.md").read_text(encoding="utf-8").startswith(f"{explore.HEADER}\n")
    assert (figures / "explore_delta_mae.png").stat().st_size > 0


def test_changed_frozen_input_prevents_writing(monkeypatch, tmp_path):
    protocol = tmp_path / "protocol_frozen.json"
    protocol.write_text("before")
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(config, "FIGURES_DIR", tmp_path / "figures")
    monkeypatch.setattr(explore.db, "load_records", lambda run_id: protocol.write_text("after"))
    monkeypatch.setattr(explore, "run_experiment", lambda records, summary: ({}, [], []))
    (tmp_path / "dataset_summary.json").write_text("{}")
    with pytest.raises(RuntimeError, match="SHA-256"):
        explore.main()
    assert not list(tmp_path.rglob("explore_*"))
