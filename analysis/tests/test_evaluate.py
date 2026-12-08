import csv
import json
from hashlib import sha256

import numpy as np
import pytest

from glea import config, dataset, evaluate


@pytest.fixture(autouse=True)
def isolated_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)


@pytest.mark.parametrize(
    ("errors_m2", "expected", "conclusion"),
    [
        ([3, 5, 7], 0, "sin mejora demostrable"),
        ([2, 3, 4], -2, "M2 mejora a M1"),
        ([4, 7, 10], 2, "M2 empeora a M1"),
    ],
)
def test_paired_bootstrap(errors_m2, expected, conclusion):
    delta, low, high = evaluate.paired_bootstrap(np.array([3, 5, 7]), np.array(errors_m2))

    assert delta == expected
    assert (low, high) == {
        -2: (-3, -1), 0: (0, 0), 2: (1, 3),
    }[expected]
    assert evaluate._conclusion(low, high) == conclusion


def test_freeze_refuses_existing_file_without_changing_it(tmp_path):
    path = tmp_path / "protocol_frozen.json"
    original = b'{"sentinel": true}\n'
    path.write_bytes(original)

    with pytest.raises(FileExistsError, match="protocol_frozen.json"):
        evaluate.freeze()

    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


@pytest.fixture
def selected_reports(tmp_path):
    selected = {
        target: {
            "ridge": {"M1": {"params": {"alpha": 1}}, "M2": {"params": {"alpha": 10}}},
            "hgb": {"M1": {"params": {"max_iter": 2}}, "M2": {"params": {"max_iter": 3}}},
        }
        for target in ("tmin", "tmax")
    }
    (tmp_path / "selected.json").write_text(json.dumps(selected), encoding="utf-8")
    columns = ["record_date", *dataset.M2_FEATURES, "target", "split"]
    for target in selected:
        with (tmp_path / f"dataset_{target}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=columns)
            writer.writeheader()
            writer.writerow(dict.fromkeys(columns, "invalid") | {"split": "train"})
            writer.writerow(dict.fromkeys(columns, 2) | {
                "record_date": "2024-01-01", "target": 3, "split": "test",
            })
    return selected


def test_evaluate_checks_both_hashes_before_reading_any_test_rows(
    tmp_path, monkeypatch, selected_reports,
):
    evaluate.freeze()
    (tmp_path / "dataset_tmax.csv").write_text("changed", encoding="utf-8")
    monkeypatch.setattr(evaluate, "_load_test", lambda *_: pytest.fail("Test leído antes del SHA-256"))

    with pytest.raises(ValueError, match="SHA-256.*dataset_tmax.csv"):
        evaluate.evaluate()

    assert not list(tmp_path.glob("test_*"))


def test_first_evaluation_uses_frozen_selection_and_main_does_not_repeat(
    tmp_path, monkeypatch, selected_reports,
):
    class Model:
        def __init__(self, value):
            self.value = value

        def predict(self, features):
            assert list(features) in (dataset.M1_FEATURES, dataset.M2_FEATURES)
            return np.full(len(features), self.value)

    calls = []

    def refit(target, family, configuration, params):
        assert params == selected_reports[target][family][configuration]["params"]
        calls.append((target, family, configuration))
        return Model(3 if configuration == "M2" else 1)

    monkeypatch.setattr(evaluate.models, "refit", refit)
    evaluate.freeze()
    protocol = json.loads((tmp_path / "protocol_frozen.json").read_text(encoding="utf-8"))
    assert protocol["frozen_at_utc"].endswith("+00:00")
    assert protocol["run_id"] == config.RUN_ID
    assert protocol["lags"] == list(config.LAGS)
    assert protocol["split_bounds"]["test"] == ["2024-01-01", "2025-12-31"]
    assert protocol["selected"] == selected_reports
    assert set(protocol["versions"]) == {"python", "pandas", "numpy", "scikit-learn", "matplotlib"}
    assert protocol["dataset_sha256"] == {
        target: sha256((tmp_path / f"dataset_{target}.csv").read_bytes()).hexdigest()
        for target in selected_reports
    }
    (tmp_path / "selected.json").write_text("{}", encoding="utf-8")
    evaluate.evaluate()

    assert len(set(calls)) == 8
    with (tmp_path / "test_predictions.csv").open(newline="", encoding="utf-8") as file:
        predictions = list(csv.DictReader(file))
    assert predictions == [{
        "record_date": "2024-01-01", "target": target, "observed": "3", "M0": "2",
        "Ridge-M1": "1", "Ridge-M2": "3", "HGB-M1": "1", "HGB-M2": "3",
    } for target in selected_reports]
    with (tmp_path / "test_results.csv").open(newline="", encoding="utf-8") as file:
        results = list(csv.DictReader(file))
    assert len(results) == 14
    assert {row["n"] for row in results} == {"1"}
    assert {float(row["mae"]) for row in results if row["model"] == "M0"} == {1}
    assert {float(row["rmse"]) for row in results if row["model"] == "M0"} == {1}
    assert {(float(row["delta_mae"]), float(row["ci_lower"]), float(row["ci_upper"]))
            for row in results if row["family"]} == {(-2, -2, -2)}
    assert "M2 mejora a M1" in (tmp_path / "test_results.md").read_text(encoding="utf-8")

    outputs = {path: path.read_bytes() for path in tmp_path.glob("test_*")}
    with pytest.raises(FileExistsError, match="protocol_frozen.json"):
        evaluate.main()
    assert {path: path.read_bytes() for path in outputs} == outputs
