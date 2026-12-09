"""Exporta los cuerpos de validación, test y estimaciones para el visor."""

import csv
import json
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from math import isclose, isfinite, isnan, sqrt
from pathlib import Path
from shutil import rmtree
from statistics import fmean
from tempfile import mkdtemp

from jsonschema import Draft202012Validator
from referencing import Registry
from referencing.jsonschema import DRAFT202012

from . import config, db, final_models, models, parsing, post_metrics


_OPENAPI = Path(__file__).resolve().parents[2] / "docs" / "viewer" / "openapi-v1.json"
_PERIOD = {"from": "2024-01-01", "to": "2025-12-31"}
_VALIDATION_PERIOD = dict(zip(("from", "to"), (
    day.isoformat() for day in config.SPLIT_BOUNDS["validation"]
)))
_VARIABLES = ("tmin", "tmax")
_MODELS = ("M0", "M1", "M2")
_FAMILIES = ("Ridge", "HGB")
_OPERATIONS = {
    "runs": "/runs",
    "predictions": "/runs/{runId}/predictions",
    "evaluation": "/runs/{runId}/evaluation",
    "latest": "/estimates/latest",
    "history": "/estimates",
}
# La primera emisión es anterior al contrato 1.2.0 y no registra rol ni desfase.
# El registro no guarda la versión del emisor, así que el corte es su issued_at.
_LEGACY_ISSUED_UNTIL = datetime.fromisoformat("2026-12-08T17:28:40.059969+00:00")
_ROLES = ("today", "tomorrow")
_MANIFESTS = {2: f"models/{final_models._MANIFEST}", "posthoc": f"models/{final_models._POSTHOC_MANIFEST}"}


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


def _predictions(context: dict, columns: tuple, rows: dict, period: dict) -> dict:
    day, end = (date.fromisoformat(period[key]) for key in ("from", "to"))
    points = []
    while day <= end:
        target_date = day.isoformat()
        row = rows.get((context["variable"], target_date), {})
        points.append({
            "targetDate": target_date,
            "observedC": row.get("observed"),
            "predictions": [
                {"model": model, "predictedC": row.get(column)}
                for model, column in zip(_MODELS, columns)
            ],
        })
        day += timedelta(days=1)
    return {"context": context, "period": period, "points": points}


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
    return {"context": predictions["context"], "period": predictions["period"],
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


def _validation_rows(selected: dict) -> dict:
    start, end = config.SPLIT_BOUNDS["validation"]
    records = db.load_records(config.RUN_ID)
    records = records.loc[(records["record_date"] >= start) & (records["record_date"] <= end)]
    rows = {}
    for variable in _VARIABLES:
        for day, payload in zip(records["record_date"], records["payload"]):
            number, category = parsing.to_float(payload.get(variable))
            rows[variable, day.isoformat()] = {"observed": number if category == "numeric" else None}

        frame = models.load_dataset(variable)
        train = frame.loc[frame["split"] == "train"]
        validation = frame.loc[frame["split"] == "validation"]
        days = [day.date().isoformat() for day in validation.index]
        for day, target, lag in zip(days, validation["target"], validation[f"{variable}_lag2"]):
            row = rows.get((variable, day))
            if row is None or row["observed"] != target:
                raise ValueError(f"{variable}/{day}: la observación de la BD no coincide con el dataset.")
            row["M0"] = float(lag)

        for family in _FAMILIES:
            for model, features in models._FEATURES.items():
                params = selected[variable][family.lower()][model]["params"]
                fitted = models._fit(family.lower(), features, params, train)
                for day, value in zip(days, fitted.predict(validation[features]), strict=True):
                    rows[variable, day][f"{family}-{model}"] = float(value)
    return rows


def _check_validation_metrics(evaluation: dict, family: str, expected: dict) -> None:
    variable = evaluation["context"]["variable"]
    for metric in evaluation["models"]:
        model = metric["model"]
        name = "m0" if model == "M0" else family.lower()
        row = expected.get((variable, name, model))
        for field, key in (("mae", "maeC"), ("rmse", "rmseC"), ("n_validation", "n")):
            actual = metric[key]
            frozen = _number(row[field]) if row is not None else None
            if actual is None or frozen is None or not isclose(actual, frozen, rel_tol=0, abs_tol=1e-9):
                raise ValueError(f"{variable}/{name}/{model}/{field} no coincide con validation.csv.")


def _jsonl_rows(path: Path):
    try:
        file = path.open(encoding="utf-8")
    except FileNotFoundError:
        return
    with file:
        for line in file:
            yield json.loads(line)


def _verified_manifest(file: str, digest: str) -> dict:
    """Lee un manifiesto solo si conserva el hash que registró la emisión."""
    if file not in _MANIFESTS.values():
        raise ValueError(f"Manifiesto de modelos no admitido: {file}.")
    content = (config.ANALYSIS_ROOT / file).read_bytes()
    if sha256(content).hexdigest() != digest:
        raise ValueError(f"{file} no conserva el SHA-256 registrado en la emisión; no se publica.")
    return json.loads(content)


def _provenance(entry: dict) -> dict:
    """Desfase, rol y hashes de los modelos de una emisión, comprobados contra su manifiesto."""
    estimate_id = entry["estimate_id"]
    lead_days = (date.fromisoformat(entry["target_date"]) - date.fromisoformat(entry["data_cutoff"])).days
    if "target_role" not in entry and "lead_days" not in entry:
        if datetime.fromisoformat(entry["issued_at"]) > _LEGACY_ISSUED_UNTIL:
            raise ValueError(f"La emisión {estimate_id} no registra rol ni desfase y es posterior a 1.2.0.")
        role, file = None, _MANIFESTS[2]
    else:
        role = entry.get("target_role")
        if role not in _ROLES:
            raise ValueError(f"La emisión {estimate_id} tiene un rol no válido: {role!r}.")
        if entry.get("lead_days") != lead_days:
            raise ValueError(f"El desfase de la emisión {estimate_id} no coincide con sus fechas.")
        file = _MANIFESTS[2] if lead_days == 2 else _MANIFESTS["posthoc"]
        if entry.get("models_manifest_file") != file:
            raise ValueError(f"La emisión {estimate_id} no usa el manifiesto de su desfase.")
    manifest = _verified_manifest(file, entry["models_manifest_sha256"])
    hashes = {}
    for variable in _VARIABLES:
        for family in ("ridge", "hgb"):
            name = (f"{variable}-{family}-M1" if lead_days == 2
                    else final_models.lead_model_name(variable, family, lead_days))
            hashes[variable, family] = manifest["models"][name]["sha256"]
        if role is not None and any(
            row["model_sha256"] != (None if row["family"] is None else hashes[variable, row["family"]])
            for row in entry["predictions"][variable]
        ):
            raise ValueError(f"Los hashes de modelo de la emisión {estimate_id} no coinciden con {file}.")
    return {"leadDays": lead_days, "targetRole": role, "hashes": hashes}


def _estimate_body(entry: dict, variable: str, verification: dict | None, provenance: dict) -> dict:
    return {
        "context": {"stationId": "7211B", "horizonDays": 1, "variable": variable},
        "estimateId": entry["estimate_id"],
        "acquisitionRunId": entry["acquisition_run_id"],
        "trainingRunId": entry["training_run_id"],
        "issuedAt": entry["issued_at"],
        "dataCutoff": entry["data_cutoff"],
        "targetDate": entry["target_date"],
        "expectedPublication": entry["expected_publication"],
        "leadDays": provenance["leadDays"],
        "targetRole": provenance["targetRole"],
        "referenceModel": entry.get("reference_model", "Ridge-M1"),
        "inputs": [{"date": row["date"], "observedC": row[variable]} for row in entry["inputs"]],
        "predictions": [
            {"model": row["model"], "family": row["family"], "predictedC": row["predicted_c"],
             "typicalErrorC": row["typical_error_c"], "extremeWarning": row["extreme_warning"],
             "modelSha256": None if row["family"] is None else provenance["hashes"][variable, row["family"]]}
            for row in entry["predictions"][variable]
        ],
        "verification": None if verification is None else {
            "observedC": verification["observed_c"][variable],
            "errors": [
                {"model": row["model"], "family": row["family"], "absErrorC": row["abs_error_c"]}
                for row in verification["absolute_errors_c"][variable]
            ],
        },
    }


def _last_attempt(path: Path) -> dict | None:
    latest = None
    latest_time = None
    for row in _jsonl_rows(path):
        if "reason_code" not in row:
            raise ValueError(f"Intento sin reason_code en {path.name}.")
        attempted_at = datetime.fromisoformat(row["attempted_at"])
        if latest_time is None or attempted_at > latest_time:
            latest, latest_time = row, attempted_at
    if latest is None:
        return None

    code = latest["reason_code"]
    first = latest["missing"][0] if code == "missing_input" else None
    return {
        "attemptedAt": latest["attempted_at"],
        "reason": {
            "code": code,
            "date": first["date"] if first else None,
            "variable": first["variables"][0] if first and len(first["variables"]) == 1 else None,
        },
        "message": latest["reason"],
    }


def _estimate_bodies(directory: Path, validators: dict) -> dict:
    entries = list(_jsonl_rows(directory / "estimates.jsonl"))
    estimate_ids = {entry["estimate_id"] for entry in entries}
    verifications = {}
    for row in _jsonl_rows(directory / "verifications.jsonl"):
        estimate_id = row["estimate_id"]
        if estimate_id in verifications:
            raise ValueError(f"Verificación duplicada para {estimate_id}.")
        if estimate_id not in estimate_ids:
            raise ValueError(f"Verificación sin emisión para {estimate_id}.")
        verifications[estimate_id] = row

    last_attempt = _last_attempt(directory / "attempts.jsonl")
    provenance = {entry["estimate_id"]: _provenance(entry) for entry in entries}
    bodies = {}
    for variable in _VARIABLES:
        estimates = [
            _estimate_body(
                entry, variable, verifications.get(entry["estimate_id"]), provenance[entry["estimate_id"]]
            )
            for entry in entries
        ]
        dest = Path("estimates") / variable
        history = {"estimates": estimates, "lastAttempt": last_attempt}
        validators["history"].validate(history)
        # La más reciente primero; en empate de issuedAt, hoy antes que el resto.
        estimates.sort(
            key=lambda body: (datetime.fromisoformat(body["issuedAt"]), body["targetRole"] == "today"),
            reverse=True,
        )
        bodies[dest / "history.json"] = history
        if estimates:
            validators["latest"].validate(estimates[0])
            bodies[dest / "latest.json"] = estimates[0]
    return bodies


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

    test_columns = ("observed", "M0", *(
        f"{family}-{model}" for family in _FAMILIES for model in _MODELS[1:]
    ))
    rows = {}
    for row in _csv_rows(predictions_path):
        key = (row["target"], row["record_date"])
        if key in rows or key[0] not in _VARIABLES or not _PERIOD["from"] <= key[1] <= _PERIOD["to"]:
            raise ValueError("Fecha o variable inesperada, o fecha repetida, en test_predictions.csv.")
        if date.fromisoformat(key[1]).isoformat() != key[1]:
            raise ValueError("Fecha no canónica en test_predictions.csv.")
        rows[key] = {column: _number(row[column]) for column in test_columns}
    expected = {(row["target"], row["model"] or row["family"]): row
                for row in _csv_rows(reports / "test_results.csv")}
    validation_expected = {
        (row["target"], row["family"], row["configuration"]): row
        for row in _csv_rows(reports / "validation.csv")
        if row["family"] == "m0" or row["selected"] == "True"
    }
    validation_rows = _validation_rows(protocol["selected"])

    validators = _validators()
    runs = []
    bodies = {Path("runs.json"): {"runs": runs}}
    for family in _FAMILIES:
        run_id = f"755bbf9d-{family.lower()}"
        common = {"runId": run_id, "stationId": "7211B", "horizonDays": 1}
        runs.append({**common, "label": f"{family} · adquisición 755bbf9d",
                      "createdAt": created_at, "splits": ["validation", "test"], "variables": list(_VARIABLES)})
        columns = ("M0", f"{family}-M1", f"{family}-M2")
        for split, period, partition_rows in (
            ("test", _PERIOD, rows),
            ("validation", _VALIDATION_PERIOD, validation_rows),
        ):
            for variable in _VARIABLES:
                context = {**common, "split": split, "variable": variable}
                dest = Path(run_id) / split / variable
                predictions = _predictions(context, columns, partition_rows, period)
                validators["predictions"].validate(predictions)
                evaluation = _evaluation(predictions)
                validators["evaluation"].validate(evaluation)
                if split == "test":
                    _check_metrics(evaluation, family, columns, expected)
                else:
                    _check_validation_metrics(evaluation, family, validation_expected)
                bodies[dest / "predictions.json"] = predictions
                bodies[dest / "evaluation.json"] = evaluation

    validators["runs"].validate(bodies[Path("runs.json")])
    bodies.update(_estimate_bodies(reports / "estimates", validators))
    contents = {path: json.dumps(body, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
                for path, body in bodies.items()}
    _publish(reports, contents)


if __name__ == "__main__":
    main()
