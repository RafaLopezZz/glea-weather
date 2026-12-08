"""Emisión retrospectiva y verificación diferida de Tmin y Tmax.

El registro interno usa fechas ISO 8601. Cada emisión incluye ``inputs``
(lista ordenada de objetos con date, tmin y tmax) y ``predictions`` (listas
por variable con model, family, predicted_c, typical_error_c y extreme_warning).
Cada verificación incluye ``observed_c`` por variable y ``absolute_errors_c``
(listas por variable con model, family y abs_error_c).
"""

import argparse
import csv
import json
import sys
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

from pandas import DataFrame

from . import config, dataset, db, final_models, parsing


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


def _features(records: DataFrame, target_day: date, inputs: list[dict]) -> DataFrame:
    # Las columnas M1 son comunes a ambos objetivos y no incluyen la observación de D.
    frame = dataset.build_from_records(records, "tmin", calendar_end=target_day)
    features = frame.loc[[target_day.isoformat()], dataset.M1_FEATURES]
    row = features.iloc[0]
    for lag, item in enumerate(reversed(inputs), start=2):
        for target in _TARGETS:
            if row[f"{target}_lag{lag}"] != item[target]:
                raise ValueError(f"El retardo {target}_lag{lag} no coincide con {item['date']}.")
    return features


def _predictions(features: DataFrame, reports: Path) -> dict:
    fitted = final_models.load_final_models()
    with (reports / "test_results.csv").open(encoding="utf-8", newline="") as file:
        mae = {(row["target"], row["model"]): row["mae"] for row in csv.DictReader(file)}
    predictions = {}
    for target in _TARGETS:
        predictions[target] = []
        for model, family, label in _MODELS:
            value = (
                float(features.iloc[0][f"{target}_lag2"]) if family is None
                else float(fitted[target, family, model].predict(features)[0])
            )
            extreme = (
                value > config.EXTREME_TMAX_ABOVE if target == "tmax"
                else value < config.EXTREME_TMIN_BELOW
            )
            predictions[target].append({
                "model": model,
                "family": family,
                "predicted_c": value,
                "typical_error_c": float(mae[target, label]),
                "extreme_warning": extreme,
            })
    return predictions


def _issue(run_id: str, records: DataFrame, directory: Path) -> int:
    observations = _observations(records)
    cutoff = max(
        (day for day, values in observations.items() if None not in values.values()),
        default=None,
    )
    target_day = cutoff + timedelta(days=2) if cutoff is not None else None
    target_date = target_day.isoformat() if target_day is not None else None
    estimates = directory / "estimates.jsonl"
    if target_date is not None and any(
        entry["acquisition_run_id"] == run_id and entry["target_date"] == target_date
        for entry in _entries(estimates)
    ):
        print(f"Ya existe una estimación para el run {run_id} y el día {target_date}.")
        return 0

    days = (
        [cutoff - timedelta(days=offset) for offset in range(6, -1, -1)]
        if cutoff is not None else sorted(observations)
    )
    missing = _missing(observations, days)
    if cutoff is None or missing:
        reason = "No hay ningún día con tmin y tmax numéricos." if cutoff is None else ""
        if missing:
            details = "; ".join(f"{row['date']}: {', '.join(row['variables'])}" for row in missing)
            reason = f"{reason} Faltan datos: {details}.".strip()
        _append(directory / "attempts.jsonl", {
            "attempted_at": _utc_now(),
            "acquisition_run_id": run_id,
            "data_cutoff": cutoff.isoformat() if cutoff is not None else None,
            "target_date": target_date,
            "reason": reason,
            "reason_code": "no_published_data" if cutoff is None else "missing_input",
            "missing": [] if cutoff is None else missing,
        })
        print(f"No se emite la estimación. {reason}", file=sys.stderr)
        return 1

    inputs = [{"date": day.isoformat(), **observations[day]} for day in days]
    features = _features(records, target_day, inputs)
    predictions = _predictions(features, directory.parent)
    manifest = config.ANALYSIS_ROOT / "models" / "models_manifest.json"
    _append(estimates, {
        "estimate_id": str(uuid4()),
        "issued_at": _utc_now(),
        "acquisition_run_id": run_id,
        "training_run_id": config.RUN_ID,
        "data_cutoff": cutoff.isoformat(),
        "target_date": target_date,
        "expected_publication": (target_day + timedelta(days=4)).isoformat(),
        "models_manifest_sha256": sha256(manifest.read_bytes()).hexdigest(),
        "inputs": inputs,
        "predictions": predictions,
    })
    print(f"Estimación registrada para el {target_date}.")
    return 0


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
    """Emite o verifica estimaciones para el run indicado."""
    parser = argparse.ArgumentParser(description="Estima temperaturas de un día pasado aún no publicado.")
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
