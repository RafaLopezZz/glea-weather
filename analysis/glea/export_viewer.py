"""Exporta los cuerpos del visor a partir de las predicciones congeladas."""

import csv
import json
from datetime import date, datetime, timedelta, timezone
from math import isclose, isfinite, isnan, sqrt
from pathlib import Path
from shutil import rmtree
from statistics import fmean
from tempfile import mkdtemp

from jsonschema import Draft202012Validator
from referencing import Registry
from referencing.jsonschema import DRAFT202012

from . import config, post_metrics


_OPENAPI = Path(__file__).resolve().parents[2] / "docs" / "viewer" / "openapi-v1.json"
_PERIOD = {"from": "2024-01-01", "to": "2025-12-31"}
_VARIABLES = ("tmin", "tmax")
_MODELS = ("M0", "M1", "M2")
_OPERATIONS = {
    "runs": "/runs",
    "predictions": "/runs/{runId}/predictions",
    "evaluation": "/runs/{runId}/evaluation",
}


def _validators() -> dict:
    document = json.loads(_OPENAPI.read_text(encoding="utf-8"))
    uri = _OPENAPI.as_uri()
    registry = Registry().with_resource(uri, DRAFT202012.create_resource(document))
    validators = {}
    for kind, operation in _OPERATIONS.items():
        pointer = operation.replace("~", "~0").replace("/", "~1")
        validators[kind] = Draft202012Validator(
            {"$ref": f"{uri}#/paths/{pointer}/get/responses/200/content/application~1json/schema"},
            registry=registry,
            format_checker=Draft202012Validator.FORMAT_CHECKER,
        )
    return validators


def _created_at(value: str) -> str:
    try:
        timestamp = datetime.fromisoformat(value)
        if timestamp.utcoffset() is not None:
            return timestamp.astimezone(timezone.utc).isoformat()
    except ValueError:
        pass
    raise ValueError("frozen_at_utc debe ser una fecha-hora ISO 8601 con zona.")


def _number(value: str) -> float | None:
    if not value.strip():
        return None
    number = float(value)
    if isnan(number):
        return None
    if not isfinite(number):
        raise ValueError("Se encontró un valor no finito en un CSV congelado.")
    return number


def _csv_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def _predictions(context: dict, columns: tuple, rows: dict) -> dict:
    day, end = (date.fromisoformat(_PERIOD[key]) for key in ("from", "to"))
    points = []
    while day <= end:
        target_date = day.isoformat()
        row = rows.get((context["variable"], target_date))
        points.append({
            "targetDate": target_date,
            "observedC": _number(row["observed"]) if row else None,
            "predictions": [
                {"model": model, "predictedC": _number(row[column]) if row else None}
                for model, column in zip(_MODELS, columns)
            ],
        })
        day += timedelta(days=1)
    return {"context": context, "period": _PERIOD, "points": points}


def _evaluation(predictions: dict) -> dict:
    errors = {model: {} for model in _MODELS}
    for point in predictions["points"]:
        observed = point["observedC"]
        if observed is not None:
            for prediction in point["predictions"]:
                value = prediction["predictedC"]
                if value is not None:
                    errors[prediction["model"]][point["targetDate"]] = abs(value - observed)

    models = [
        {"model": model, "available": bool(values), "n": len(values),
         "maeC": fmean(values.values()) if values else None,
         "rmseC": sqrt(fmean(error**2 for error in values.values())) if values else None}
        for model, values in errors.items()
    ]
    comparisons = []
    for model, reference in (("M1", "M0"), ("M2", "M1")):
        values, baseline = errors[model], errors[reference]
        dates = sorted(values.keys() & baseline.keys())
        mae = fmean(values[day] for day in dates) if dates else None
        reference_mae = fmean(baseline[day] for day in dates) if dates else None
        reason = None
        if not dates:
            reason = ("model_unavailable" if not values else
                      "reference_unavailable" if not baseline else "no_common_observations")
        comparisons.append({
            "model": model, "referenceModel": reference, "available": bool(dates), "n": len(dates),
            "modelMaeC": mae, "referenceMaeC": reference_mae,
            "deltaMaeC": mae - reference_mae if dates else None, "reason": reason,
        })
    return {"context": predictions["context"], "period": _PERIOD,
            "models": models, "comparisons": comparisons}


def _check_metrics(evaluation: dict, family: str, columns: tuple, expected: dict) -> None:
    variable = evaluation["context"]["variable"]
    checks = [
        (column, field, model[key])
        for column, model in zip(columns, evaluation["models"])
        for field, key in (("mae", "maeC"), ("rmse", "rmseC"))
    ]
    checks.append((family, "delta_mae", evaluation["comparisons"][1]["deltaMaeC"]))
    for name, field, actual in checks:
        row = expected.get((variable, name))
        if row is not None:
            frozen = _number(row[field])
            if actual is None or frozen is None:
                if actual is frozen:
                    continue
            elif isclose(actual, frozen, rel_tol=0, abs_tol=1e-9):
                continue
        raise ValueError(f"{variable}/{name}/{field} no coincide con test_results.csv.")


def _publish(reports: Path, contents: dict) -> None:
    temp = Path(mkdtemp(prefix=".viewer-", dir=reports))
    staged, backup = temp / "new", temp / "previous"
    parent = reports / "viewer"
    output = parent / "v1"
    created_parent = False
    published = False
    try:
        for relative, text in contents.items():
            path = staged / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        if not parent.exists():
            parent.mkdir()
            created_parent = True
        if output.exists():
            # Windows no permite reemplazar un directorio no vacío en un renombrado.
            output.rename(backup)
        try:
            staged.rename(output)
        except BaseException:
            if backup.exists():
                backup.rename(output)
            raise
        published = True
    finally:
        # Si el sistema impide restaurar, conservamos la copia anterior para recuperarla.
        if published or not backup.exists():
            rmtree(temp)
        if created_parent and not published:
            parent.rmdir()


def main() -> None:
    """Comprueba las entradas y publica solo una exportación completa y válida."""
    reports = config.REPORTS_DIR
    predictions_path = reports / "test_predictions.csv"
    post_metrics._check_inputs(predictions_path)
    protocol = json.loads((reports / "protocol_frozen.json").read_text(encoding="utf-8"))
    created_at = _created_at(protocol["frozen_at_utc"])

    rows = {}
    for row in _csv_rows(predictions_path):
        key = (row["target"], row["record_date"])
        if key in rows or key[0] not in _VARIABLES or not _PERIOD["from"] <= key[1] <= _PERIOD["to"]:
            raise ValueError("Fecha o variable inesperada, o fecha repetida, en test_predictions.csv.")
        if date.fromisoformat(key[1]).isoformat() != key[1]:
            raise ValueError("Fecha no canónica en test_predictions.csv.")
        rows[key] = row
    expected = {(row["target"], row["model"] or row["family"]): row
                for row in _csv_rows(reports / "test_results.csv")}

    validators = _validators()
    runs = []
    bodies = {Path("runs.json"): {"runs": runs}}
    for family in ("Ridge", "HGB"):
        run_id = f"755bbf9d-{family.lower()}"
        common = {"runId": run_id, "stationId": "7211B", "horizonDays": 1}
        runs.append({**common, "label": f"{family} · adquisición 755bbf9d",
                     "createdAt": created_at, "splits": ["test"], "variables": list(_VARIABLES)})
        columns = ("M0", f"{family}-M1", f"{family}-M2")
        for variable in _VARIABLES:
            context = {**common, "split": "test", "variable": variable}
            dest = Path(run_id) / "test" / variable
            predictions = _predictions(context, columns, rows)
            validators["predictions"].validate(predictions)
            evaluation = _evaluation(predictions)
            validators["evaluation"].validate(evaluation)
            _check_metrics(evaluation, family, columns, expected)
            bodies[dest / "predictions.json"] = predictions
            bodies[dest / "evaluation.json"] = evaluation

    validators["runs"].validate(bodies[Path("runs.json")])
    contents = {path: json.dumps(body, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
                for path, body in bodies.items()}
    _publish(reports, contents)


if __name__ == "__main__":
    main()
