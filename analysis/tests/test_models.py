import csv
import json

import numpy as np
import pandas as pd
import pytest

from glea import config, dataset, models


@pytest.fixture
def reports(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)
    for target in ("tmin", "tmax"):
        with (tmp_path / f"dataset_{target}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["record_date", *dataset.M2_FEATURES, "target", "split"])
            for date, value, split in [
                ("2021-12-30", 0, "train"),
                ("2021-12-31", 2, "train"),
                ("2022-01-01", 100, "validation"),
                ("2022-01-02", 104, "validation"),
                ("2024-01-01", 10000, "test"),
                ("invalid date", "invalid value", "test"),
            ]:
                writer.writerow([date, *([value] * len(dataset.M2_FEATURES)), 5, split])
    return tmp_path


def test_load_discards_test_before_parsing_dates_and_values(reports):
    frame = models.load_dataset("tmin")

    assert frame.index.equals(pd.date_range("2021-12-30", periods=4, name="record_date"))
    assert frame["split"].tolist() == ["train", "train", "validation", "validation"]
    assert frame["tmin_lag2"].tolist() == [0, 2, 100, 104]


def test_selection_and_refit_scale_only_their_training_rows(reports):
    frame = models.load_dataset("tmin")
    train = frame.loc[frame["split"] == "train"]
    validation = frame.loc[frame["split"] == "validation"]
    model, rows = models._select("tmin", "ridge", "M1", train, validation)
    scaler = model.named_steps["scaler"]
    dev_values = np.array([0, 2, 100, 104])

    np.testing.assert_allclose(scaler.mean_, np.ones(len(dataset.M1_FEATURES)))
    np.testing.assert_allclose(scaler.scale_, np.ones(len(dataset.M1_FEATURES)))
    assert not np.allclose(scaler.mean_, dev_values.mean())
    assert not np.allclose(scaler.scale_, dev_values.std())

    params = next(row["params"] for row in rows if row["selected"])
    model = models.refit("tmin", "ridge", "M1", json.loads(params))
    scaler = model.named_steps["scaler"]
    np.testing.assert_allclose(scaler.mean_, dev_values.mean())
    np.testing.assert_allclose(scaler.scale_, dev_values.std())
    assert scaler.n_samples_seen_ == 4


def test_selection_keeps_first_grid_entry_on_mae_tie(reports, monkeypatch):
    monkeypatch.setattr(config, "RIDGE_GRID", {"alpha": (100, 1, 10)})
    frame = models.load_dataset("tmin")
    train = frame.loc[frame["split"] == "train"]
    validation = frame.loc[frame["split"] == "validation"]
    model, rows = models._select("tmin", "ridge", "M1", train, validation)

    assert [row["mae"] for row in rows] == [0, 0, 0]
    assert [row["selected"] for row in rows] == [True, False, False]
    assert model.named_steps["model"].alpha == 100


def test_main_reports_every_candidate_and_m0_for_both_targets(reports, monkeypatch):
    monkeypatch.setattr(config, "RIDGE_GRID", {"alpha": (1, 10)})
    monkeypatch.setattr(
        config, "HGB_GRID", {"max_depth": (3, None), "learning_rate": (0.1,), "max_iter": (1,)}
    )

    models.main()

    results = pd.read_csv(reports / "validation.csv")
    selected = json.loads((reports / "selected.json").read_text(encoding="utf-8"))
    assert results.columns.tolist() == [
        "target", "family", "configuration", "params", "mae", "rmse",
        "n_train", "n_validation", "selected",
    ]
    assert len(results) == 18
    assert results["n_train"].eq(2).all() and results["n_validation"].eq(2).all()
    for target in ("tmin", "tmax"):
        rows = results.loc[results["target"] == target]
        m0 = rows.loc[rows["family"] == "m0"].iloc[0]
        assert (m0["configuration"], m0["params"], m0["mae"], m0["selected"]) == (
            "M0", "{}", 97, False,
        )
        assert m0["rmse"] == pytest.approx(np.sqrt((95**2 + 99**2) / 2))
        for family in ("ridge", "hgb"):
            for configuration in ("M1", "M2"):
                candidates = rows.loc[
                    (rows["family"] == family) & (rows["configuration"] == configuration)
                ]
                assert len(candidates) == 2
                assert candidates["selected"].sum() == 1
                winner = candidates.loc[candidates["selected"]].iloc[0]
                assert winner["mae"] == candidates["mae"].min()
                assert winner["params"] == json.dumps(json.loads(winner["params"]), sort_keys=True)
                assert selected[target][family][configuration] == {
                    "params": json.loads(winner["params"]), "mae": winner["mae"], "rmse": winner["rmse"],
                }
