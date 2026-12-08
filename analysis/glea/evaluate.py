"""Congela el protocolo y evalúa una sola vez: python -m glea.evaluate."""

import csv
import json
import platform
from datetime import datetime, timezone
from hashlib import file_digest
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from . import config, dataset, models


_TARGETS = ("tmin", "tmax")
_FAMILIES = {"ridge": "Ridge", "hgb": "HGB"}
_FEATURES = {"M1": dataset.M1_FEATURES, "M2": dataset.M2_FEATURES}
_RESULT_COLUMNS = [
    "target", "model", "family", "n", "mae", "rmse",
    "delta_mae", "ci_lower", "ci_upper", "conclusion",
]


def _dataset_path(target: str) -> Path:
    return config.REPORTS_DIR / f"dataset_{target}.csv"


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def freeze() -> None:
    """Guarda el protocolo sin interpretar ninguna fila del dataset."""
    protocol_path = config.REPORTS_DIR / "protocol_frozen.json"
    if protocol_path.exists():
        raise FileExistsError("Ya existe protocol_frozen.json; no se volverá a evaluar el test.")

    protocol = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "run_id": config.RUN_ID,
        "lags": config.LAGS,
        "split_bounds": {
            split: [start.isoformat(), end.isoformat()]
            for split, (start, end) in config.SPLIT_BOUNDS.items()
        },
        "selected": json.loads((config.REPORTS_DIR / "selected.json").read_text(encoding="utf-8")),
        "versions": {
            "python": platform.python_version(),
            **{name: version(name) for name in ("pandas", "numpy", "scikit-learn", "matplotlib")},
        },
        "dataset_sha256": {target: _sha256(_dataset_path(target)) for target in _TARGETS},
    }
    with protocol_path.open("x", encoding="utf-8") as file:
        file.write(json.dumps(protocol, indent=2) + "\n")


def _load_test(target: str) -> pd.DataFrame:
    with _dataset_path(target).open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        frame = pd.DataFrame((row for row in reader if row["split"] == "test"), columns=reader.fieldnames)
    if frame.empty:
        raise ValueError(f"No hay fechas de test para {target}.")
    numeric = [*dataset.M2_FEATURES, "target"]
    frame[numeric] = frame[numeric].apply(pd.to_numeric)
    return frame


def paired_bootstrap(errors_m1: np.ndarray, errors_m2: np.ndarray) -> tuple[float, float, float]:
    """Calcula ΔMAE y su IC del 95 % a partir de errores absolutos emparejados."""
    differences = errors_m2 - errors_m1
    rng = np.random.default_rng(config.SEED)
    indices = rng.integers(len(differences), size=(config.B, len(differences)))
    low, high = np.percentile(differences[indices].mean(axis=1), [2.5, 97.5])
    return float(differences.mean()), float(low), float(high)


def _conclusion(low: float, high: float) -> str:
    if high < 0:
        return "M2 mejora a M1"
    if low > 0:
        return "M2 empeora a M1"
    return "sin mejora demostrable"


def _render_markdown(metrics: list[dict], comparisons: list[dict]) -> str:
    lines = [
        "# Resultados del test (2024–2025)",
        "",
        "MAE y RMSE en °C. N es el número de fechas comunes por objetivo.",
        "",
        "| Objetivo | Modelo | N | MAE | RMSE |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for row in metrics:
        lines.append(
            "| {target} | {model} | {n} | {mae:.4f} | {rmse:.4f} |".format(**row)
        )
    lines.extend([
        "",
        "ΔMAE = MAE(M2) − MAE(M1), en °C. IC del 95 % por bootstrap pareado por fecha "
        f"({config.B} remuestreos, semilla {config.SEED}).",
        "",
        "| Objetivo | Familia | N | ΔMAE | IC 95 % | Conclusión |",
        "| --- | --- | ---: | ---: | --- | --- |",
    ])
    for row in comparisons:
        lines.append(
            "| {target} | {family} | {n} | {delta_mae:.4f} | "
            "[{ci_lower:.4f}, {ci_upper:.4f}] | {conclusion} |".format(**row)
        )
    return "\n".join(lines) + "\n"


def evaluate() -> None:
    """Verifica el protocolo congelado y exporta las métricas y predicciones."""
    protocol = json.loads((config.REPORTS_DIR / "protocol_frozen.json").read_text(encoding="utf-8"))
    for target in _TARGETS:
        path = _dataset_path(target)
        if _sha256(path) != protocol["dataset_sha256"][target]:
            raise ValueError(f"El SHA-256 de {path.name} no coincide con el protocolo congelado.")

    metrics, comparisons, predictions = [], [], []
    for target in _TARGETS:
        frame = _load_test(target)
        observed = frame["target"]
        rows = pd.DataFrame({
            "record_date": frame["record_date"], "target": target,
            "observed": observed, "M0": frame[f"{target}_lag2"],
        })
        for family, label in _FAMILIES.items():
            for configuration, features in _FEATURES.items():
                params = protocol["selected"][target][family][configuration]["params"]
                model = models.refit(target, family, configuration, params)
                rows[f"{label}-{configuration}"] = model.predict(frame[features])
            error_m1 = (observed - rows[f"{label}-M1"]).abs().to_numpy()
            error_m2 = (observed - rows[f"{label}-M2"]).abs().to_numpy()
            delta, low, high = paired_bootstrap(error_m1, error_m2)
            comparisons.append({
                "target": target, "family": label, "n": len(frame),
                "delta_mae": delta, "ci_lower": low, "ci_upper": high,
                "conclusion": _conclusion(low, high),
            })
        for model in rows.columns[3:]:
            metrics.append({
                "target": target, "model": model, "n": len(frame),
                "mae": mean_absolute_error(observed, rows[model]),
                "rmse": root_mean_squared_error(observed, rows[model]),
            })
        predictions.append(rows)

    with (config.REPORTS_DIR / "test_results.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=_RESULT_COLUMNS)
        writer.writeheader()
        writer.writerows(metrics + comparisons)
    (config.REPORTS_DIR / "test_results.md").write_text(
        _render_markdown(metrics, comparisons), encoding="utf-8"
    )
    pd.concat(predictions).to_csv(config.REPORTS_DIR / "test_predictions.csv", index=False)


def main() -> None:
    """Congela y evalúa; un protocolo existente impide repetir el comando."""
    freeze()
    evaluate()


if __name__ == "__main__":
    try:
        main()
    except FileExistsError as error:
        raise SystemExit(str(error)) from error
