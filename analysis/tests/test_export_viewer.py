import csv
import json
from datetime import date
from hashlib import sha256
from math import sqrt
from pathlib import Path

import pandas as pd
import pytest
from jsonschema import ValidationError

from glea import config, dataset, db, export_viewer, models


class OutsideValidation:
    def get(self, _key):
        pytest.fail("No se debe analizar el contenido de registros fuera de validación")


@pytest.fixture
def observation_records(monkeypatch):
    records = pd.DataFrame([
        (date(2021, 12, 31), OutsideValidation()),
        (date(2022, 1, 1), {"tmin": "10", "tmax": "10"}),
        (date(2022, 1, 2), {"tmin": "8,5", "tmax": "0"}),
        (date(2022, 1, 3), {"tmin": "Varias", "tmax": ""}),
        (date(2024, 1, 1), OutsideValidation()),
        (date(2025, 12, 31), OutsideValidation()),
    ], columns=["record_date", "payload"])

    def load_records(run_id):
        assert run_id == config.RUN_ID
        return records

    monkeypatch.setattr(db, "load_records", load_records)
    return records


@pytest.fixture
def reports(tmp_path, monkeypatch, observation_records):
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)
    protocol = {
        "frozen_at_utc": "2026-12-08T09:00:00+01:00", "dataset_sha256": {}, "selected": {},
    }
    validation = ["target,family,configuration,mae,rmse,n_validation,selected"]
    for variable in ("tmin", "tmax"):
        path = tmp_path / f"dataset_{variable}.csv"
        features = ",".join("8" for _ in dataset.M2_FEATURES)
        path.write_text(
            f"record_date,split,target,{','.join(dataset.M2_FEATURES)}\n"
            f"2021-12-31,train,9,{features}\n2022-01-01,validation,10,{features}\n"
            "2024-01-01,test,no debe convertirse\n",
            encoding="utf-8",
        )
        protocol["dataset_sha256"][variable] = sha256(path.read_bytes()).hexdigest()
        protocol["selected"][variable] = {
            family: {model: {"params": {"tag": f"{variable}/{family}/{model}"}}
                     for model in ("M1", "M2")}
            for family in ("ridge", "hgb")
        }
        validation.append(f"{variable},m0,M0,2,2,1,False")
        for family in ("ridge", "hgb"):
            for model in ("M1", "M2"):
                validation.append(f"{variable},{family},{model},99,99,1,False")
                validation.append(f"{variable},{family},{model},1,1,1,True")
    (tmp_path / "protocol_frozen.json").write_text(json.dumps(protocol), encoding="utf-8")
    (tmp_path / "validation.csv").write_text("\n".join(validation), encoding="utf-8")

    class Model:
        def predict(self, frame):
            assert [day.date() for day in frame.index] == [date(2022, 1, 1)]
            return [11]

    monkeypatch.setattr(models, "_fit", lambda *_: Model())
    monkeypatch.setattr(models, "refit", lambda *_: pytest.fail("No se debe reajustar con validación"))
    predictions = ["record_date,target,observed,M0,Ridge-M1,Ridge-M2,HGB-M1,HGB-M2"]
    results = ["target,model,family,n,mae,rmse,delta_mae"]
    for variable in ("tmin", "tmax"):
        for day, values in enumerate(("0,4,1,,1,", "10,12,14,13,14,13",
                                      "10,,10,16,10,16", ",0,8,9,8,9"), 1):
            predictions.append(f"2024-01-0{day},{variable},{values}")
        results.append(f"{variable},M0,,2,3,{sqrt(10)},")
        for family in ("Ridge", "HGB"):
            results.extend([
                f"{variable},{family}-M1,,3,{5 / 3},{sqrt(17 / 3)},",
                f"{variable},{family}-M2,,2,4.5,{sqrt(22.5)},",
                f"{variable},,{family},2,,,2.5",
            ])
    (tmp_path / "test_predictions.csv").write_text("\n".join(predictions), encoding="utf-8")
    (tmp_path / "test_results.csv").write_text("\n".join(results), encoding="utf-8")
    return tmp_path


def _read(reports, name, context="755bbf9d-ridge/test/tmin"):
    return json.loads((reports / "viewer/v1" / context / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("existing", [False, True])
def test_invalid_body_is_not_written(reports, monkeypatch, existing):
    if existing:
        export_viewer.main()
    before = {path: path.read_bytes() for path in reports.rglob("*") if path.is_file()}
    build = export_viewer._predictions

    def omit_model(*args):
        body = build(*args)
        body["points"][0]["predictions"].pop()
        return body

    monkeypatch.setattr(export_viewer, "_predictions", omit_model)
    with pytest.raises(ValidationError):
        export_viewer.main()
    assert {path: path.read_bytes() for path in reports.rglob("*") if path.is_file()} == before
    assert (reports / "viewer").exists() == existing


def test_missing_values_and_full_calendar(reports):
    export_viewer.main()
    body = _read(reports, "predictions.json")
    points = body["points"]
    assert body["period"] == {"from": "2024-01-01", "to": "2025-12-31"}
    assert len({point["targetDate"] for point in points}) == len(points) == 731
    assert [point["targetDate"] for point in points] == sorted(point["targetDate"] for point in points)
    assert points[0]["observedC"] == points[3]["predictions"][0]["predictedC"] == 0
    assert points[0]["predictions"][2]["predictedC"] is None
    assert points[3]["observedC"] is None
    assert points[-1] == {
        "targetDate": "2025-12-31", "observedC": None,
        "predictions": [{"model": model, "predictedC": None} for model in ("M0", "M1", "M2")],
    }


def test_comparisons_use_separate_intersections(reports):
    export_viewer.main()
    body = _read(reports, "evaluation.json")
    assert [metric["n"] for metric in body["models"]] == [2, 3, 2]
    assert [(row["model"], row["referenceModel"], row["n"], row["modelMaeC"],
             row["referenceMaeC"], row["deltaMaeC"], row["reason"])
            for row in body["comparisons"]] == [
        ("M1", "M0", 2, 2.5, 3.0, -0.5, None), ("M2", "M1", 2, 4.5, 2.0, 2.5, None)
    ]


@pytest.mark.parametrize(("values", "reason"), [
    ((None, None, 2), "reference_unavailable"),
    ((1, 2, None), "model_unavailable"),
    ((1, 2, 3), "no_common_observations"),
])
def test_unavailable_comparison_variants(values, reason):
    m0, m1, m2 = values
    points = [
        {"targetDate": day, "observedC": 1, "predictions": [
            {"model": model, "predictedC": value}
            for model, value in zip(("M0", "M1", "M2"), predictions)
        ]}
        for day, predictions in [("2024-01-01", (m0, m1, None)), ("2024-01-02", (None, None, m2))]
    ]
    body = export_viewer._evaluation({
        "context": {"runId": "test-run", "stationId": "7211B", "horizonDays": 1,
                    "split": "test", "variable": "tmin"},
        "period": {"from": "2024-01-01", "to": "2025-12-31"},
        "points": points,
    })
    export_viewer._validators()["evaluation"].validate(body)
    assert body["comparisons"][1] == {
        "model": "M2", "referenceModel": "M1", "available": False, "n": 0,
        "modelMaeC": None, "referenceMaeC": None, "deltaMaeC": None, "reason": reason,
    }


@pytest.mark.parametrize("source", ["test_predictions.csv", "dataset_tmax.csv"])
def test_mismatched_hash_fails_before_csv_parse(reports, monkeypatch, source):
    protocol = reports / "protocol_frozen.json"
    content = json.loads(protocol.read_text(encoding="utf-8"))
    content["test_predictions_sha256"] = sha256((reports / "test_predictions.csv").read_bytes()).hexdigest()
    protocol.write_text(json.dumps(content), encoding="utf-8")
    with (reports / source).open("a", encoding="utf-8") as file:
        file.write("\nchanged")
    monkeypatch.setattr(csv, "DictReader", lambda *_: pytest.fail("No debe analizar ningún CSV"))
    with pytest.raises(ValueError, match="SHA-256"):
        export_viewer.main()
    assert not (reports / "viewer").exists()


def test_all_seventeen_bodies_validate_and_replace(reports):
    export_viewer.main()
    root = reports / "viewer/v1"
    expected = {Path("runs.json")} | {
        Path(f"755bbf9d-{family}/{split}/{variable}/{kind}.json")
        for family in ("ridge", "hgb") for variable in ("tmin", "tmax")
        for split in ("validation", "test")
        for kind in ("predictions", "evaluation")
    }
    (root / "obsolete.json").touch()
    export_viewer.main()
    paths = {path.relative_to(root) for path in root.rglob("*.json")}
    assert paths == expected
    validators = export_viewer._validators()
    for path in paths:
        validators[path.stem].validate(json.loads((root / path).read_text(encoding="utf-8")))
    runs = _read(reports, "runs.json", "")["runs"]
    assert [run["label"] for run in runs] == ["Ridge · adquisición 755bbf9d", "HGB · adquisición 755bbf9d"]
    assert all(run["createdAt"] == "2026-12-08T08:00:00+00:00" for run in runs)
    assert all(run["splits"] == ["validation", "test"] for run in runs)


def test_validation_fit_uses_only_training_rows_and_selected_parameters(reports, monkeypatch):
    fit = models._fit
    fitted = []

    def spy(family, features, params, train):
        variable, fitted_family, model = params["tag"].split("/")
        assert fitted_family == family
        assert features == {"M1": dataset.M1_FEATURES, "M2": dataset.M2_FEATURES}[model]
        assert [day.date() for day in train.index] == [date(2021, 12, 31)]
        fitted.append((variable, family, model))
        return fit(family, features, params, train)

    monkeypatch.setattr(models, "_fit", spy)
    export_viewer.main()
    assert len(fitted) == 8
    assert set(fitted) == {
        (variable, family, model) for variable in ("tmin", "tmax")
        for family in ("ridge", "hgb") for model in ("M1", "M2")
    }


@pytest.mark.parametrize("column", ["mae", "rmse", "n_validation"])
def test_validation_metric_mismatch_leaves_no_export(reports, column):
    path = reports / "validation.csv"
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    row = next(row for row in rows if row["target"] == "tmax" and row["family"] == "hgb"
               and row["configuration"] == "M2" and row["selected"] == "True")
    row[column] = "2"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    before = {path: path.read_bytes() for path in reports.rglob("*") if path.is_file()}
    with pytest.raises(ValueError, match=rf"tmax/hgb/M2/{column}.*validation\.csv"):
        export_viewer.main()
    assert {path: path.read_bytes() for path in reports.rglob("*") if path.is_file()} == before
    assert not (reports / "viewer").exists()


def test_validation_observed_mismatch_leaves_no_export(reports, observation_records):
    observation_records.loc[1, "payload"]["tmin"] = "10,000000000001"
    before = {path: path.read_bytes() for path in reports.rglob("*") if path.is_file()}
    with pytest.raises(ValueError, match="tmin/2022-01-01"):
        export_viewer.main()
    assert {path: path.read_bytes() for path in reports.rglob("*") if path.is_file()} == before
    assert not (reports / "viewer").exists()


def test_validation_calendar_and_observations_without_predictions(reports):
    export_viewer.main()
    context = "755bbf9d-ridge/validation/tmin"
    body = _read(reports, "predictions.json", context)
    points = body["points"]
    dates = [point["targetDate"] for point in points]
    assert body["context"]["split"] == "validation"
    assert body["period"] == {"from": "2022-01-01", "to": "2023-12-31"}
    assert len(set(dates)) == len(dates) == 730
    assert dates == sorted(dates)
    assert (dates[0], dates[-1]) == ("2022-01-01", "2023-12-31")
    assert [point["observedC"] for point in points[:4]] == [10, 8.5, None, None]
    assert [row["predictedC"] for row in points[0]["predictions"]] == [8, 11, 11]
    assert all(point["predictions"] == [
        {"model": model, "predictedC": None} for model in ("M0", "M1", "M2")
    ] for point in points[1:])
    evaluation = _read(reports, "evaluation.json", context)
    assert [row["n"] for row in evaluation["models"]] == [1, 1, 1]
    assert [row["n"] for row in evaluation["comparisons"]] == [1, 1]


def test_validation_filters_database_dates_before_parsing(reports, monkeypatch):
    parsed = []
    convert = export_viewer.parsing.to_float

    def spy(value):
        parsed.append(value)
        return convert(value)

    monkeypatch.setattr(export_viewer.parsing, "to_float", spy)
    export_viewer.main()
    assert sorted(parsed) == ["", "0", "10", "10", "8,5", "Varias"]


def test_invalid_calendar_date_rejected_by_schema(reports):
    export_viewer.main()
    body = _read(reports, "predictions.json")
    body["points"][0]["targetDate"] = "2024-02-30"
    with pytest.raises(ValidationError, match="not a 'date'"):
        export_viewer._validators()["predictions"].validate(body)


def test_metric_mismatch_leaves_no_export(reports):
    results = reports / "test_results.csv"
    results.write_text(results.read_text(encoding="utf-8").replace(",2,3,", ",2,4,"), encoding="utf-8")
    with pytest.raises(ValueError, match="test_results.csv"):
        export_viewer.main()
    assert not (reports / "viewer").exists()


def test_timestamp_without_zone_leaves_no_export(reports):
    protocol = reports / "protocol_frozen.json"
    protocol.write_text(protocol.read_text(encoding="utf-8").replace("+01:00", ""), encoding="utf-8")
    with pytest.raises(ValueError, match="frozen_at_utc"):
        export_viewer.main()
    assert not (reports / "viewer").exists()


def test_publication_failure_restores_previous_export(reports, monkeypatch):
    export_viewer.main()
    before = {path: path.read_bytes() for path in reports.rglob("*") if path.is_file()}
    rename = Path.rename

    def fail_publication(path, target):
        if path.name == "new":
            raise OSError("fallo simulado al publicar")
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", fail_publication)
    with pytest.raises(OSError, match="fallo simulado"):
        export_viewer.main()
    assert {path: path.read_bytes() for path in reports.rglob("*") if path.is_file()} == before
