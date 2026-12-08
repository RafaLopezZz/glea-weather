import json
import os
from datetime import date
from hashlib import sha256

import numpy as np
import pandas as pd
import pytest

from glea import config, dataset, final_models, horizons, models, textio


VARIABLES = ("tmin", "tmax", "prec")
FROZEN_REPORTS = config.REPORTS_DIR
FROZEN_MODELS = config.ANALYSIS_ROOT / "models"


def make_records(dates, value=lambda day, variable: day.toordinal()):
    return pd.DataFrame({
        "record_date": [day.date() for day in dates],
        "payload": [
            {variable: str(value(day, variable)).replace(".", ",") for variable in VARIABLES}
            for day in dates
        ],
    })


@pytest.fixture
def small_protocol(monkeypatch):
    """Particiones cortas y rejillas mínimas para evaluar todos los k en segundos."""
    monkeypatch.setattr(config, "SPLIT_BOUNDS", {
        "train": (date(2010, 1, 1), date(2010, 3, 31)),
        "validation": (date(2010, 4, 1), date(2010, 5, 31)),
        "test": (date(2010, 6, 1), date(2010, 7, 31)),
    })
    monkeypatch.setattr(config, "CALENDAR_END", date(2010, 7, 31))
    monkeypatch.setattr(config, "RIDGE_GRID", {"alpha": (0.1, 10)})
    monkeypatch.setattr(config, "HGB_GRID", {"max_depth": (3,), "learning_rate": (0.1,), "max_iter": (5,)})
    monkeypatch.setattr(config, "B", 50)
    rng = np.random.default_rng(0)
    dates = pd.date_range("2010-01-01", "2010-07-31")
    noise = {(day, variable): rng.normal() for day in dates for variable in VARIABLES}
    records = make_records(
        dates, lambda day, variable: round(15 + 8 * np.sin(day.dayofyear / 58) + noise[day, variable], 1)
    )
    # Precipitación ausente en un día de test: la regla del protocolo descarta las fechas que la usan.
    records.at[dates.get_loc(pd.Timestamp("2010-06-20")), "payload"]["prec"] = "Ip"
    records = records.drop(index=dates.get_loc(pd.Timestamp("2010-02-10")))
    return records


@pytest.mark.parametrize("lead_days", horizons.LEADS)
def test_inputs_are_never_later_than_d_minus_k(lead_days):
    dates = pd.date_range("2010-01-01", "2010-02-15")
    frame = dataset.build_from_records(make_records(dates), "tmin", lead_days=lead_days).loc[dates]
    lags = range(lead_days, lead_days + 7)
    assert dataset.m1_features(lead_days) == [
        *(f"{variable}_lag{k}" for variable in VARIABLES[:2] for k in lags), "doy_sin", "doy_cos",
    ]
    assert dataset.m2_features(lead_days) == [
        *dataset.m1_features(lead_days), *(f"prec_lag{k}" for k in lags),
    ]

    for day, row in frame.iterrows():
        ordinal = day.toordinal()
        assert row["target"] == ordinal
        inputs = row[dataset.m2_features(lead_days)].drop(["doy_sin", "doy_cos"]).dropna()
        assert (inputs <= ordinal - lead_days).all()
        for variable in VARIABLES:
            for k in lags:
                value = row[f"{variable}_lag{k}"]
                assert pd.isna(value) if ordinal - k < dates[0].toordinal() else value == ordinal - k


def test_default_lead_keeps_frozen_columns():
    assert dataset.M1_FEATURES == dataset.m1_features(2)
    assert dataset.M2_FEATURES == dataset.m2_features(2)
    assert list(dataset.lags()) == list(config.LAGS)


@pytest.mark.parametrize("lead_days", [3, 5])
def test_lags_follow_the_calendar_across_gaps(lead_days):
    dates = pd.date_range("2010-01-01", "2010-01-31")
    missing = dates[12]
    frame = dataset.build_from_records(make_records(dates.drop(missing)), "tmax", lead_days=lead_days)

    affected = missing + pd.Timedelta(days=lead_days)
    assert pd.isna(frame.at[affected, f"tmax_lag{lead_days}"])
    assert frame.at[affected, f"tmax_lag{lead_days + 1}"] == (missing - pd.Timedelta(days=1)).toordinal()
    after = missing + pd.Timedelta(days=lead_days + 7)
    assert frame.loc[after, dataset.m2_features(lead_days)].notna().all()
    assert affected not in dataset.complete_rows(frame, lead_days).index


def test_k2_reproduces_frozen_test_metrics():
    frames = {
        target: pd.read_csv(FROZEN_REPORTS / f"dataset_{target}.csv", index_col="record_date", parse_dates=True)
        for target in ("tmin", "tmax")
    }
    result = horizons.evaluate_lead(frames, 2)
    frozen = pd.read_csv(FROZEN_REPORTS / "test_results.csv").dropna(subset=["model"])
    frozen = frozen.set_index(["target", "model"])

    assert len(result["metrics"]) == 6
    for row in result["metrics"]:
        reference = frozen.loc[(row["variable"], row["model"])]
        assert row["n"] == reference["n"]
        assert row["mae"] == pytest.approx(reference["mae"], abs=1e-9, rel=0)
        assert row["rmse"] == pytest.approx(reference["rmse"], abs=1e-9, rel=0)
    horizons._check_frozen_metrics(result, FROZEN_REPORTS)


def test_frozen_check_rejects_metric_drift(tmp_path):
    for name in ("protocol_frozen.json", "test_results.csv"):
        (tmp_path / name).write_bytes((FROZEN_REPORTS / name).read_bytes())
    protocol = json.loads((tmp_path / "protocol_frozen.json").read_text(encoding="utf-8"))
    frozen = pd.read_csv(tmp_path / "test_results.csv").dropna(subset=["model"])
    result = {
        "selected": {
            target: {family: protocol["selected"][target][family]["M1"]["params"] for family in ("ridge", "hgb")}
            for target in ("tmin", "tmax")
        },
        "metrics": [
            {"variable": row.target, "model": row.model, "n": row.n, "mae": row.mae, "rmse": row.rmse}
            for row in frozen.itertuples() if row.model in ("M0", "Ridge-M1", "HGB-M1")
        ],
    }
    horizons._check_frozen_metrics(result, tmp_path)

    result["metrics"][1]["mae"] += 1e-8
    with pytest.raises(ValueError, match="no reproduce el test congelado"):
        horizons._check_frozen_metrics(result, tmp_path)


def test_m0_and_m1_share_dates_for_each_lead(small_protocol):
    for lead_days in horizons.LEADS:
        frames = horizons.lead_frames(small_protocol, lead_days)
        result = horizons.evaluate_lead(frames, lead_days)
        for target, frame in frames.items():
            rows = result["predictions"].loc[result["predictions"]["target"] == target]
            test_dates = frame.index[frame["split"] == "test"].strftime("%Y-%m-%d").tolist()
            assert rows["record_date"].tolist() == test_dates
            assert not rows[["observed", "M0", "Ridge-M1", "HGB-M1"]].isna().any().any()
            assert (rows["M0"] == frame.loc[frame["split"] == "test", f"{target}_lag{lead_days}"].to_numpy()).all()
            # La precipitación ausente del 20-jun descarta las fechas que la usan como retardo.
            excluded = pd.date_range(f"2010-06-{20 + lead_days}", periods=7).strftime("%Y-%m-%d")
            assert not set(excluded) & set(test_dates)
            counts = {row["n"] for row in result["metrics"] if row["variable"] == target}
            assert counts == {len(test_dates)}


def test_scaling_is_fitted_only_on_training_rows(small_protocol):
    lead_days = 4
    frame = horizons.lead_frames(small_protocol, lead_days)["tmin"]
    features = dataset.m1_features(lead_days)
    train = frame.loc[frame["split"] == "train"]
    validation = frame.loc[frame["split"] == "validation"]

    model, _ = models._select("tmin", "ridge", "M1", train, validation, features)
    np.testing.assert_allclose(model.named_steps["scaler"].mean_, train[features].mean())

    final = horizons.evaluate_lead({"tmin": frame}, lead_days)["fitted"]["tmin", "ridge"]
    development = frame.loc[frame["split"] != "test", features]
    np.testing.assert_allclose(final.named_steps["scaler"].mean_, development.mean())
    assert not np.allclose(final.named_steps["scaler"].mean_, frame[features].mean())


@pytest.fixture
def analysis_root(tmp_path, monkeypatch, small_protocol):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "protocol_frozen.json").write_text("{}", encoding="utf-8")
    directory = tmp_path / "models"
    directory.mkdir()
    entries = {}
    for name in ("tmin-ridge-M1", "tmin-ridge-M2", "tmin-hgb-M1", "tmin-hgb-M2",
                 "tmax-ridge-M1", "tmax-ridge-M2", "tmax-hgb-M1", "tmax-hgb-M2"):
        content = name.encode()
        (directory / f"{name}.joblib").write_bytes(content)
        entries[name] = {"params": {}, "sha256": sha256(content).hexdigest()}
    (directory / "models_manifest.json").write_text(
        json.dumps({"training_run_id": config.RUN_ID, "models": entries}, indent=2) + "\n", encoding="utf-8"
    )
    monkeypatch.setattr(config, "ANALYSIS_ROOT", tmp_path)
    monkeypatch.setattr(config, "REPORTS_DIR", reports)
    monkeypatch.setattr(horizons.db, "load_records", lambda run_id: small_protocol)
    monkeypatch.setattr(horizons, "_check_frozen_dataset", lambda frames, reports: None)
    monkeypatch.setattr(horizons, "_check_frozen_metrics", lambda result, reports: None)
    # Simula un sistema con LF: los generadores deben fijar CRLF por su cuenta.
    monkeypatch.setattr(os, "linesep", "\n")
    return tmp_path


def test_main_publishes_reports_and_a_separate_manifest(analysis_root):
    models_dir = analysis_root / "models"
    original_before = (models_dir / "models_manifest.json").read_bytes()

    horizons.main()

    output = analysis_root / "reports" / "posthoc-horizons"
    assert {path.name for path in output.iterdir()} == {
        "horizons.csv", "horizons.md", "horizons.json", "selection.csv", "predictions.csv", "lead_contrasts.csv",
    }
    assert (output / "horizons.md").read_text(encoding="utf-8").splitlines()[0] == horizons.HEADER
    table = pd.read_csv(output / "horizons.csv")
    assert list(table.columns) == list(horizons._COLUMNS)
    assert set(table["k"]) == set(horizons.LEADS)
    assert table.loc[table["model"] == "M0", "skill"].eq(0).all()
    assert table.loc[table["model"] == "M0", ["delta_mae", "ci_lower", "ci_upper"]].isna().all().all()
    m1 = table.loc[table["model"] != "M0"]
    assert (m1["ci_lower"] <= m1["delta_mae"]).all() and (m1["delta_mae"] <= m1["ci_upper"]).all()

    assert (models_dir / "models_manifest.json").read_bytes() == original_before
    manifest = json.loads((models_dir / "models_manifest_posthoc.json").read_text(encoding="utf-8"))
    assert manifest["header"] == horizons.HEADER
    assert set(manifest["models"]) == {
        final_models.lead_model_name(target, family, k)
        for k in (3, 4, 5) for target in ("tmin", "tmax") for family in ("ridge", "hgb")
    }
    for name, entry in manifest["models"].items():
        content = (models_dir / f"{name}.joblib").read_bytes()
        assert entry["sha256"] == sha256(content).hexdigest()
        assert entry["input_columns"] == dataset.m1_features(entry["lead_days"])
        assert entry["max_abs_diff"] <= 1e-9
    assert set(final_models.load_lead_models()) == set(final_models._LEAD_KEYS)
    for path in [*output.iterdir(), models_dir / "models_manifest_posthoc.json"]:
        assert textio.only_crlf(path.read_bytes()), path.name

    snapshot = {path: path.read_bytes() for path in [*output.iterdir(), *models_dir.iterdir()]}
    horizons.main()
    assert {path: path.read_bytes() for path in snapshot} == snapshot


def test_manifests_reject_a_model_listed_in_both(analysis_root):
    horizons.main()
    models_dir = analysis_root / "models"
    path = models_dir / "models_manifest_posthoc.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    original = json.loads((models_dir / "models_manifest.json").read_text(encoding="utf-8"))
    manifest["models"]["tmin-ridge-M1"] = original["models"]["tmin-ridge-M1"]
    path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="a la vez"):
        final_models.verify_manifests()


def test_original_manifest_rejects_lead_models(analysis_root):
    path = analysis_root / "models" / "models_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["models"]["tmin-ridge-M1"]["lead_days"] = 3

    with pytest.raises(ValueError, match="ocho modelos"):
        final_models._verified_models(analysis_root / "models", manifest)


def test_original_manifest_matches_the_first_emission():
    first = json.loads((FROZEN_REPORTS / "estimates" / "estimates.jsonl").read_text(encoding="utf-8").splitlines()[0])
    content = (FROZEN_MODELS / "models_manifest.json").read_bytes()
    assert sha256(content).hexdigest() == first["models_manifest_sha256"]


def test_repository_manifests_are_disjoint_and_verified():
    original = json.loads((FROZEN_MODELS / "models_manifest.json").read_text(encoding="utf-8"))
    posthoc = json.loads((FROZEN_MODELS / "models_manifest_posthoc.json").read_text(encoding="utf-8"))
    assert not set(original["models"]) & set(posthoc["models"])
    assert all("lead_days" not in entry for entry in original["models"].values())
    assert {entry["lead_days"] for entry in posthoc["models"].values()} == {3, 4, 5}
    final_models.verify_manifests()


def test_main_refuses_to_overwrite_different_reports(analysis_root):
    horizons.main()
    target = analysis_root / "reports" / "posthoc-horizons" / "horizons.csv"
    target.write_text("distinto\n", encoding="utf-8")

    with pytest.raises(ValueError, match="no coincide"):
        horizons.main()
    assert target.read_text(encoding="utf-8") == "distinto\n"


def test_main_rejects_tampered_lead_model(analysis_root):
    horizons.main()
    path = analysis_root / "models" / f"{final_models.lead_model_name('tmin', 'hgb', 3)}.joblib"
    path.write_bytes(path.read_bytes() + b"x")

    with pytest.raises(ValueError, match="SHA-256"):
        horizons.main()
