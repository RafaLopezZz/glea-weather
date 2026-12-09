"""Estimación de Tmin y Tmax para hoy y mañana, y verificación diferida.

T es la fecha actual en Europe/Madrid y L, la última fecha con Tmin y Tmax
numéricas en el run. Para cada objetivo D ∈ {T, T + 1}, k = D − L. Solo se emite
si k ∈ {2, 3, 4, 5}, con el modelo directo de ese k y su MAE de test como error
típico. No es un pronóstico oficial.

El registro interno usa fechas ISO 8601 y solo añade líneas. Cada emisión
incluye ``inputs`` (lista ordenada de objetos con date, tmin y tmax) y
``predictions`` (listas por variable con model, family, predicted_c,
typical_error_c, extreme_warning y model_sha256). Cada verificación incluye
``observed_c`` por variable y ``absolute_errors_c`` (listas por variable con
model, family y abs_error_c).
"""

import argparse
import csv
import json
import sys
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from pandas import DataFrame

from . import config, dataset, db, final_models, parsing


CONTRACT_VERSION = "1.2.0"
REFERENCE_MODEL = "Ridge-M1"
SUPPORTED_LEADS = (2, 3, 4, 5)
ROLES = (("today", 0), ("tomorrow", 1))
_TIMEZONE = ZoneInfo("Europe/Madrid")
_TARGETS = ("tmin", "tmax")
_MODELS = (("M1", "ridge", "Ridge-M1"), ("M1", "hgb", "HGB-M1"), ("M0", None, "M0"))


def _run_uuid(value: str) -> str:
    try:
        normalized = str(UUID(value))
        if normalized == value.lower():
            return normalized
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("El identificador del run debe tener formato UUID.")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _madrid_today() -> date:
    return datetime.now(_TIMEZONE).date()


def _entries(path: Path):
    try:
        file = path.open(encoding="utf-8")
    except FileNotFoundError:
        return
    with file:
        for line in file:
            yield json.loads(line)


def _append(path: Path, entry: dict) -> None:
    line = json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(line)


def _observations(records: DataFrame) -> dict[date, dict[str, float | None]]:
    observations = {}
    for day, payload in zip(records["record_date"], records["payload"]):
        parsed = {target: parsing.to_float(payload.get(target)) for target in _TARGETS}
        observations[day] = {
            target: value if category == "numeric" else None
            for target, (value, category) in parsed.items()
        }
    return observations


def _missing(observations: dict[date, dict[str, float | None]], days: list[date]) -> list[dict]:
    missing = []
    for day in days:
        values = observations.get(day, {})
        variables = [target for target in _TARGETS if values.get(target) is None]
        if variables:
            missing.append({"date": day.isoformat(), "variables": variables})
    return missing


def _features(records: DataFrame, target_day: date, inputs: list[dict], lead_days: int) -> DataFrame:
    # Las columnas M1 son comunes a ambos objetivos y solo usan fechas ≤ L = D − k.
    frame = dataset.build_from_records(records, "tmin", calendar_end=target_day, lead_days=lead_days)
    features = frame.loc[[target_day.isoformat()], dataset.m1_features(lead_days)]
    row = features.iloc[0]
    for lag, item in enumerate(reversed(inputs), start=lead_days):
        for target in _TARGETS:
            if row[f"{target}_lag{lag}"] != item[target]:
                raise ValueError(f"El retardo {target}_lag{lag} no coincide con {item['date']}.")
    return features


def _sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _lead_models(lead_days: int) -> dict:
    """Modelos, hashes, errores típicos y manifiesto del k pedido; k = 2 sale solo del manifiesto original."""
    directory = config.ANALYSIS_ROOT / "models"
    if lead_days == 2:
        manifest_name = final_models._MANIFEST
        fitted = final_models.load_final_models()
        models = {(target, family): fitted[target, family, "M1"] for target in _TARGETS for family in ("ridge", "hgb")}
        names = {(target, family): f"{target}-{family}-M1" for target, family in models}
        with (config.REPORTS_DIR / "test_results.csv").open(encoding="utf-8", newline="") as file:
            errors = {(row["target"], row["model"]): float(row["mae"]) for row in csv.DictReader(file) if row["model"]}
    else:
        manifest_name = final_models._POSTHOC_MANIFEST
        fitted = final_models.load_lead_models()
        models = {(target, family): fitted[target, family, lead_days] for target in _TARGETS for family in ("ridge", "hgb")}
        names = {key: final_models.lead_model_name(*key, lead_days) for key in models}
        manifest = json.loads((directory / manifest_name).read_text(encoding="utf-8"))
        horizons = config.REPORTS_DIR / "posthoc-horizons" / "horizons.csv"
        if _sha256(horizons) != manifest["horizons_sha256"]:
            raise ValueError(f"horizons.csv no coincide con {manifest_name}.")
        with horizons.open(encoding="utf-8", newline="") as file:
            errors = {
                (row["variable"], row["model"]): float(row["mae"])
                for row in csv.DictReader(file) if int(row["k"]) == lead_days
            }
    manifest_path = directory / manifest_name
    entries = json.loads(manifest_path.read_text(encoding="utf-8"))["models"]
    return {
        "models": models,
        "model_sha256": {key: entries[name]["sha256"] for key, name in names.items()},
        "typical_error_c": errors,
        "manifest_file": f"models/{manifest_name}",
        "manifest_sha256": _sha256(manifest_path),
    }


def _predictions(features: DataFrame, lead_days: int, resources: dict) -> dict:
    predictions = {}
    for target in _TARGETS:
        predictions[target] = []
        for model, family, label in _MODELS:
            value = (
                float(features.iloc[0][f"{target}_lag{lead_days}"]) if family is None
                else float(resources["models"][target, family].predict(features)[0])
            )
            extreme = (
                value > config.EXTREME_TMAX_ABOVE if target == "tmax"
                else value < config.EXTREME_TMIN_BELOW
            )
            predictions[target].append({
                "model": model,
                "family": family,
                "predicted_c": value,
                "typical_error_c": resources["typical_error_c"][target, label],
                "extreme_warning": extreme,
                "model_sha256": None if family is None else resources["model_sha256"][target, family],
            })
    return predictions


def _refusal(lead_days: int | None, missing: list[dict]) -> tuple[str, str] | None:
    if lead_days is None:
        return "no_published_data", "No hay ningún día con tmin y tmax numéricos."
    if lead_days <= 0:
        return "already_observed", f"El dato de la fecha objetivo ya está publicado (k = {lead_days})."
    if lead_days not in SUPPORTED_LEADS:
        return "lead_not_supported", f"No hay modelo para un desfase de {lead_days} días (k admitidos: 2–5)."
    if missing:
        details = "; ".join(f"{row['date']}: {', '.join(row['variables'])}" for row in missing)
        return "missing_input", f"Faltan datos: {details}."
    return None


def _issue(run_id: str, records: DataFrame, directory: Path) -> int:
    today = _madrid_today()
    observations = _observations(records)
    cutoff = max(
        (day for day, values in observations.items() if None not in values.values()),
        default=None,
    )
    days = [cutoff - timedelta(days=offset) for offset in range(6, -1, -1)] if cutoff is not None else []
    missing = _missing(observations, days)
    estimates = directory / "estimates.jsonl"
    # Un único instante de emisión para los dos roles de la ejecución.
    issued_at = _utc_now()
    issued = 0
    for role, offset in ROLES:
        target_day = today + timedelta(days=offset)
        target_date = target_day.isoformat()
        lead_days = (target_day - cutoff).days if cutoff is not None else None
        if any(
            entry["acquisition_run_id"] == run_id and entry["target_date"] == target_date
            and entry.get("target_role") == role
            for entry in _entries(estimates)
        ):
            print(f"Ya existe una estimación de {role} para el run {run_id} y el día {target_date}.")
            issued += 1
            continue

        refusal = _refusal(lead_days, missing)
        if refusal is not None:
            code, reason = refusal
            _append(directory / "attempts.jsonl", {
                "attempted_at": _utc_now(),
                "acquisition_run_id": run_id,
                "data_cutoff": cutoff.isoformat() if cutoff is not None else None,
                "target_date": target_date,
                "target_role": role,
                "lead_days": lead_days,
                "reason": reason,
                "reason_code": code,
                "missing": missing if code == "missing_input" else [],
            })
            print(f"No se emite la estimación de {role} ({target_date}). {reason}", file=sys.stderr)
            continue

        inputs = [{"date": day.isoformat(), **observations[day]} for day in days]
        features = _features(records, target_day, inputs, lead_days)
        resources = _lead_models(lead_days)
        _append(estimates, {
            "estimate_id": str(uuid4()),
            "contract_version": CONTRACT_VERSION,
            "issued_at": issued_at,
            "acquisition_run_id": run_id,
            "training_run_id": config.RUN_ID,
            "data_cutoff": cutoff.isoformat(),
            "target_date": target_date,
            "target_role": role,
            "lead_days": lead_days,
            "expected_publication": (target_day + timedelta(days=4)).isoformat(),
            "reference_model": REFERENCE_MODEL,
            "models_manifest_file": resources["manifest_file"],
            "models_manifest_sha256": resources["manifest_sha256"],
            "inputs": inputs,
            "predictions": _predictions(features, lead_days, resources),
        })
        issued += 1
        print(f"Estimación de {role} registrada para el {target_date} (k = {lead_days}).")
    # Un rol no admitido es un resultado esperado; solo falla si no se emite ninguno.
    return 0 if issued else 1


def _verify(run_id: str, records: DataFrame, directory: Path) -> int:
    observations = _observations(records)
    verifications = directory / "verifications.jsonl"
    verified = {entry["estimate_id"] for entry in _entries(verifications)}
    count = 0
    for entry in _entries(directory / "estimates.jsonl"):
        estimate_id = entry["estimate_id"]
        if estimate_id in verified:
            continue
        observed = observations.get(date.fromisoformat(entry["target_date"]))
        if observed is None or None in observed.values():
            continue
        _append(verifications, {
            "estimate_id": estimate_id,
            "verified_at": _utc_now(),
            "verification_run_id": run_id,
            "observed_c": observed,
            "absolute_errors_c": {
                target: [
                    {
                        "model": prediction["model"],
                        "family": prediction["family"],
                        "abs_error_c": abs(observed[target] - prediction["predicted_c"]),
                    }
                    for prediction in entry["predictions"][target]
                ]
                for target in _TARGETS
            },
        })
        verified.add(estimate_id)
        count += 1
    print(f"Verificaciones añadidas: {count}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Emite las estimaciones de hoy y mañana o verifica las pendientes para el run indicado."""
    parser = argparse.ArgumentParser(
        description="Estima Tmin y Tmax de hoy y mañana con los últimos datos publicados. No es un pronóstico oficial."
    )
    parser.add_argument("--run", required=True, type=_run_uuid, help="UUID del run de adquisición.")
    parser.add_argument("--verify", action="store_true", help="Verifica las estimaciones pendientes.")
    args = parser.parse_args(argv)
    directory = config.REPORTS_DIR / "estimates"
    operation = _verify if args.verify else _issue
    try:
        return operation(args.run, db.load_records(args.run), directory)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
