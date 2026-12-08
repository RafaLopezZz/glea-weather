import json
from math import cos, pi, sin

import pandas as pd
import pytest

from glea import config, dataset


VARIABLES = ("tmin", "tmax", "prec")
LAGS = range(2, 9)


def make_records(dates):
    return pd.DataFrame(
        {
            "record_date": [day.date() for day in dates],
            "payload": [{variable: f"{day.toordinal()},0" for variable in VARIABLES} for day in dates],
        }
    )


def test_missing_calendar_day_is_not_skipped():
    dates = pd.date_range("2010-01-01", "2010-01-15")
    missing, target_day = dates[8], dates[10]
    frame = dataset.build_from_records(make_records(dates.drop(missing)), "tmin")

    assert pd.isna(frame.at[missing, "target"])
    for variable in VARIABLES:
        assert pd.isna(frame.at[target_day, f"{variable}_lag2"])
        assert frame.at[target_day, f"{variable}_lag3"] == dates[7].toordinal()


def test_features_respect_cutoff_and_use_target_day_for_seasonality():
    dates = pd.date_range("2010-01-01", "2010-01-20")
    frame = dataset.build_from_records(make_records(dates[::-1]), "tmax").loc[dates]
    thermal = [f"{variable}_lag{k}" for variable in VARIABLES[:2] for k in LAGS]
    rain = [f"prec_lag{k}" for k in LAGS]
    assert dataset.M1_FEATURES == [*thermal, "doy_sin", "doy_cos"]
    assert dataset.M2_FEATURES == [*dataset.M1_FEATURES, *rain]
    assert list(frame.columns) == [*thermal, *rain, "doy_sin", "doy_cos", "target", "split"]

    for day, row in frame.iterrows():
        ordinal = day.toordinal()
        assert row["target"] == ordinal
        angle = 2 * pi * day.dayofyear / 365.25
        assert row["doy_sin"] == pytest.approx(sin(angle))
        assert row["doy_cos"] == pytest.approx(cos(angle))
        assert not row[dataset.M2_FEATURES].isin([ordinal, ordinal - 1]).any()
        for variable in VARIABLES:
            for k in LAGS:
                value = row[f"{variable}_lag{k}"]
                if ordinal - k < dates[0].toordinal():
                    assert pd.isna(value)
                else:
                    assert value == ordinal - k


@pytest.mark.parametrize("value", ["Acum", "Ip", "Varias", "otro", None])
def test_nonnumeric_precipitation_is_missing_and_discards_row(monkeypatch, value):
    dates = pd.date_range("2010-01-01", "2010-01-17")
    records = make_records(dates)
    records.at[8, "payload"]["prec"] = value
    target_day = dates[10]
    monkeypatch.setattr(dataset.db, "load_records", lambda run_id: records)

    assert pd.isna(dataset.build_from_records(records, "tmin").at[target_day, "prec_lag2"])
    assert target_day not in dataset.build("tmin").index


def test_splits_cover_the_calendar_without_overlap():
    dates = pd.date_range("2010-01-01", "2025-12-31", name="record_date")
    frame = dataset.build_from_records(make_records(dates[:1]), "tmin")

    pd.testing.assert_index_equal(frame.index, dates)
    for split, start, end in [
        ("train", "2010-01-01", "2021-12-31"),
        ("validation", "2022-01-01", "2023-12-31"),
        ("test", "2024-01-01", "2025-12-31"),
    ]:
        pd.testing.assert_index_equal(frame.index[frame["split"] == split], dates[(dates >= start) & (dates <= end)])


@pytest.mark.parametrize("target", ["tmin", "tmax"])
def test_models_share_the_same_complete_dates(monkeypatch, target):
    dates = pd.date_range("2010-01-01", "2010-01-18", name="record_date")
    records = make_records(dates)
    records.at[10, "payload"].pop(target)

    def load_records(run_id):
        assert run_id == config.RUN_ID
        return records

    monkeypatch.setattr(dataset.db, "load_records", load_records)
    frame = dataset.build(target)
    expected = dates[[8, 9, 11]]
    for columns in [[f"{target}_lag2"], dataset.M1_FEATURES, dataset.M2_FEATURES]:
        inputs = frame[columns]
        pd.testing.assert_index_equal(inputs.index, expected)
        assert not inputs.isna().any().any()
    assert not frame["target"].isna().any()


def test_reports_count_all_discard_reasons_without_double_counting(monkeypatch, tmp_path):
    dates = pd.date_range("2010-01-01", "2010-01-10")
    records = make_records(dates)
    records.at[8, "payload"] = {"tmax": "12,3", "prec": "Acum"}
    monkeypatch.setattr(config, "CALENDAR_END", dates[-1].date())
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(dataset.db, "load_records", lambda run_id: records)

    dataset.main()
    summary = json.loads((tmp_path / "dataset_summary.json").read_text(encoding="utf-8"))
    reasons = {
        "objetivo ausente": 1,
        "retardo ausente: tmin": 8,
        "retardo ausente: tmax": 8,
        "retardo ausente: prec": 8,
        "sin historial suficiente": 8,
    }
    for target, kept, absent in [("tmin", 1, 1), ("tmax", 2, 0)]:
        assert summary[target] == {
            "rows_by_split": {"train": kept, "validation": 0, "test": 0},
            "discarded_total": 10 - kept,
            "discarded_by_reason": {**reasons, "objetivo ausente": absent},
        }
        csv = pd.read_csv(tmp_path / f"dataset_{target}.csv", index_col="record_date", parse_dates=True)
        assert csv.index.tolist() == dates[-kept:].tolist()
