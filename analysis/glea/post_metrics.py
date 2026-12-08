"""Calcula métricas descriptivas sobre las predicciones ya congeladas."""

import csv
import json
from datetime import date
from hashlib import file_digest
from pathlib import Path
from statistics import fmean

import numpy as np

from . import config, plots
from .evaluate import paired_bootstrap


_HEADER = (
    "Análisis posterior al congelado del protocolo (8-12-2026). "
    "No interviene en la selección de modelos ni en la conclusión principal."
)
_TARGETS = ("tmin", "tmax")
_MODELS = ("M0", "Ridge-M1", "Ridge-M2", "HGB-M1", "HGB-M2")
_SEASONS = ("DJF", "MAM", "JJA", "SON")
_SUBSETS = ("all", "extreme", *_SEASONS)
_COLUMNS = ("target", "model", "subset", "n", "mae", "bias", "skill", "note")
_MIN_EXTREMES = 20


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def _check_inputs(predictions: Path) -> dict:
    reports = predictions.parent
    protocol = json.loads((reports / "protocol_frozen.json").read_text(encoding="utf-8"))
    datasets = {}
    for target in _TARGETS:
        path = reports / f"dataset_{target}.csv"
        datasets[target] = _sha256(path)
        if datasets[target] != protocol["dataset_sha256"][target]:
            raise ValueError(f"El SHA-256 de {path.name} no coincide con el protocolo congelado.")
    digest = _sha256(predictions)
    registered = "test_predictions_sha256" in protocol
    if registered and digest != protocol["test_predictions_sha256"]:
        raise ValueError(f"El SHA-256 de {predictions.name} no coincide con el protocolo congelado.")
    return {
        "dataset_sha256": datasets,
        "test_predictions_sha256": digest,
        "test_predictions_hash_verified": registered,
    }


def _calculate(predictions: Path) -> tuple[list[dict], list[dict]]:
    grouped = {target: {subset: [] for subset in _SUBSETS} for target in _TARGETS}
    with predictions.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            target = row["target"]
            observed = float(row["observed"])
            errors = tuple(float(row[model]) - observed for model in _MODELS)
            season = _SEASONS[date.fromisoformat(row["record_date"]).month % 12 // 3]
            grouped[target]["all"].append(errors)
            grouped[target][season].append(errors)
            if (target == "tmin" and observed < config.EXTREME_TMIN_BELOW
                    or target == "tmax" and observed > config.EXTREME_TMAX_ABOVE):
                grouped[target]["extreme"].append(errors)

    metrics, comparisons = [], []
    for target, subsets in grouped.items():
        for subset, rows in subsets.items():
            n = len(rows)
            small = subset == "extreme" and n < _MIN_EXTREMES
            errors_by_model = dict(zip(_MODELS, zip(*rows))) if rows else {}
            absolute = {model: tuple(map(abs, errors)) for model, errors in errors_by_model.items()}
            maes = {model: fmean(errors) for model, errors in absolute.items()}
            baseline = maes.get("M0")
            for model in _MODELS:
                mae = maes.get(model)
                skill = None
                if n and model == "M0":
                    skill = 0.0
                elif baseline:
                    skill = 1 - mae / baseline
                metrics.append({
                    "target": target, "model": model, "subset": subset, "n": n,
                    "mae": mae, "bias": fmean(errors_by_model[model]) if n else None,
                    "skill": skill, "note": "muestra pequeña" if small else "",
                })
            if subset != "extreme":
                continue
            for family in ("Ridge", "HGB"):
                m1, m2 = f"{family}-M1", f"{family}-M2"
                low = high = None
                if small:
                    delta = maes[m2] - maes[m1] if n else None
                else:
                    delta, low, high = paired_bootstrap(np.array(absolute[m1]), np.array(absolute[m2]))
                comparisons.append({
                    "target": target, "family": family, "n": n, "delta_mae": delta,
                    "ci_lower": low, "ci_upper": high,
                    "note": "Sin IC: muestra pequeña" if small else "",
                })
    return metrics, comparisons


def _number(value: float | None) -> str:
    return "—" if value is None else f"{value:.4f}"


def _render_markdown(result: dict) -> str:
    hash_status = ("verificado con el protocolo" if result["test_predictions_hash_verified"]
                   else "calculado; no consta en el protocolo")
    lines = [
        _HEADER, "", "# Métricas posteriores", "",
        "MAE y sesgo en °C; un sesgo positivo indica sobreestimación. "
        "La habilidad se calcula frente a M0 del mismo subconjunto. "
        "«—» indica que la métrica no está definida.", "",
        f"Extremos observados: tmin < {config.EXTREME_TMIN_BELOW:g} °C, "
        f"tmax > {config.EXTREME_TMAX_ABOVE:g} °C.", "",
        "## SHA-256 de las entradas", "",
        *(f"- `dataset_{target}.csv`: `{digest}` (verificado con el protocolo)"
          for target, digest in result["dataset_sha256"].items()),
        f"- `test_predictions.csv`: `{result['test_predictions_sha256']}` ({hash_status})",
    ]
    for target in _TARGETS:
        rows = {(row["subset"], row["model"]): row for row in result["metrics"]
                if row["target"] == target}
        lines += [
            "", f"## {target}", "",
            "| Subconjunto | Modelo | N | MAE | Sesgo | Habilidad | Nota |",
            "| --- | --- | ---: | ---: | ---: | ---: | --- |",
        ]
        for subset, label in (("all", "Todo el test"), ("extreme", "Extremos")):
            for model in _MODELS:
                row = rows[subset, model]
                lines.append(
                    f"| {label} | {model} | {row['n']} | {_number(row['mae'])} | "
                    f"{_number(row['bias'])} | {_number(row['skill'])} | {row['note']} |"
                )
        lines += [
            "", "Por estación: N / MAE / sesgo / habilidad.", "",
            "| Modelo | DJF | MAM | JJA | SON |",
            "| --- | --- | --- | --- | --- |",
        ]
        for model in _MODELS:
            cells = []
            for season in _SEASONS:
                row = rows[season, model]
                scores = (_number(row[key]) for key in ("mae", "bias", "skill"))
                cells.append(" / ".join([str(row["n"]), *scores]))
            lines.append(f"| {model} | " + " | ".join(cells) + " |")
    lines += [
        "", "## ΔMAE M2−M1 en extremos", "",
        f"IC del 95 % por bootstrap pareado por fecha ({config.B} remuestreos, semilla {config.SEED}).",
        "", "| Objetivo | Familia | N | ΔMAE (°C) | IC del 95 % (°C) |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for row in result["extreme_deltas"]:
        interval = row["note"] or f"[{_number(row['ci_lower'])}, {_number(row['ci_upper'])}]"
        lines.append(
            f"| {row['target']} | {row['family']} | {row['n']} | {_number(row['delta_mae'])} | {interval} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    """Verifica las entradas y genera solo los informes y las figuras post_."""
    reports = config.REPORTS_DIR
    predictions = reports / "test_predictions.csv"
    hashes = _check_inputs(predictions)
    metrics, comparisons = _calculate(predictions)
    result = {"header": _HEADER, "metrics": metrics, "extreme_deltas": comparisons, **hashes}
    json_text = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
    with (reports / "post_metrics.csv").open("w", newline="", encoding="utf-8") as file:
        file.write(f"# {_HEADER}\n")
        writer = csv.DictWriter(file, fieldnames=_COLUMNS)
        writer.writeheader()
        writer.writerows(metrics)
    (reports / "post_metrics.md").write_text(_render_markdown(result), encoding="utf-8")
    (reports / "post_metrics.json").write_text(json_text + "\n", encoding="utf-8")
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    plots.post_mae_by_season(metrics, _SEASONS, _HEADER)
    plots.post_bias_extremes(metrics, _HEADER)


if __name__ == "__main__":
    main()
