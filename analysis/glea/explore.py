"""Exploración de precipitación y HGB sin utilizar las fechas del test."""

import json
from hashlib import file_digest
from itertools import product
from math import nan

import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from . import config, dataset, db, parsing, plots
from .evaluate import paired_bootstrap


HEADER = (
    "Exploratorio (8-12-2026). Evaluado solo en validación; el test permanece reservado. "
    "No modifica la conclusión principal del proyecto."
)
HGB_GRID = {
    "max_depth": (2, 3, 4, 6),
    "learning_rate": (0.02, 0.05, 0.1),
    "max_iter": (100, 200, 400),
    "min_samples_leaf": (20, 50),
}
_RAIN_FEATURES = ("dry_days", "prec_30", "prec_90")
_FEATURES = {
    "M1": dataset.M1_FEATURES,
    "M2": dataset.M2_FEATURES,
    "M3": [*dataset.M2_FEATURES, *_RAIN_FEATURES],
}
_PARTITIONS = {"train": "Entrenamiento", "validation": "Validación"}
_FROZEN_PATTERNS = (
    "protocol_frozen.json", "test_*", "validation.csv", "selected.json",
    "dataset_*.csv", "post_metrics.*",
)


def rain_features(precipitation: pd.Series) -> pd.DataFrame:
    """Calcula rachas y acumulados a partir de una serie diaria sin huecos en el índice."""
    streak = 0
    has_rain = False
    dry_days = []
    for value in precipitation:
        if pd.isna(value):
            streak, has_rain = 0, False
        elif value >= 0.1:
            streak, has_rain = 0, True
        else:
            streak = min(streak + 1, 120)
        dry_days.append(streak if has_rain or streak == 120 else nan)

    return pd.DataFrame({
        "dry_days": pd.Series(dry_days, index=precipitation.index, dtype=float),
        "prec_30": precipitation.rolling(30, min_periods=30).sum(),
        "prec_90": precipitation.rolling(90, min_periods=90).sum(),
    }).shift(2)


def training_folds(train: pd.DataFrame):
    """Divide por posición el entrenamiento previamente ordenado por fecha."""
    return TimeSeriesSplit(n_splits=5).split(train)


def _estimator(family: str, params: dict) -> Pipeline:
    if family == "Ridge":
        return Pipeline([("scaler", StandardScaler()), ("model", Ridge(**params))])
    return Pipeline([("model", HistGradientBoostingRegressor(random_state=config.SEED, **params))])


def select_model(family: str, features: list[str], train: pd.DataFrame) -> tuple[Pipeline, dict, float]:
    """Selecciona por MAE medio de CV temporal y reajusta en todo el entrenamiento."""
    grid = config.RIDGE_GRID if family == "Ridge" else HGB_GRID
    folds = list(training_folds(train))
    inputs, observed = train[features], train["target"]
    best_mae = float("inf")
    for values in product(*grid.values()):
        params = dict(zip(grid, values))
        scores = []
        for fitting, scoring in folds:
            model = _estimator(family, params).fit(inputs.iloc[fitting], observed.iloc[fitting])
            scores.append(mean_absolute_error(observed.iloc[scoring], model.predict(inputs.iloc[scoring])))
        mean_mae = sum(scores) / len(scores)
        # La comparación estricta da prioridad al primer candidato en caso de empate.
        if mean_mae < best_mae:
            best_params, best_mae = params, mean_mae
    return _estimator(family, best_params).fit(inputs, observed), best_params, best_mae


def validation_metrics(target: str, observed: pd.Series, predicted) -> dict:
    """Resume el error y los extremos definidos por la temperatura observada."""
    errors = predicted - observed
    extreme = (observed.gt(config.EXTREME_TMAX_ABOVE) if target == "tmax"
               else observed.lt(config.EXTREME_TMIN_BELOW))
    n_extreme = int(extreme.sum())
    return {
        "n": len(observed),
        "mae": mean_absolute_error(observed, predicted),
        "rmse": root_mean_squared_error(observed, predicted),
        "bias": float(errors.mean()),
        "extreme_n": n_extreme,
        "extreme_mae": float(errors[extreme].abs().mean()) if n_extreme else None,
        "extreme_note": "muestra pequeña" if n_extreme < 20 else "",
    }


def _partition(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    missing = frame[list(_RAIN_FEATURES)].isna()
    missing["M2"] = frame[dataset.M2_FEATURES].isna().any(axis=1)
    missing["target"] = frame["target"].isna()
    discarded = missing.any(axis=1)
    common = frame.loc[~discarded].sort_index()
    return common, {
        "calendar_rows": len(frame),
        "retained_rows": len(common),
        "discarded_total": int(discarded.sum()),
        "discarded_by_reason": {
            reason: int(missing[reason].sum()) for reason in ("target", "M2", *_RAIN_FEATURES)
        },
    }


def run_experiment(records: pd.DataFrame, protocol_summary: dict) -> tuple[dict, list[dict], list[dict]]:
    """Compara modelos sobre las mismas fechas por objetivo, sin preparar filas de test."""
    end = config.SPLIT_BOUNDS["validation"][1]
    dates = pd.to_datetime(records["record_date"])
    records = records.loc[dates.le(pd.Timestamp(end))]
    calendar = pd.date_range(config.CALENDAR_START, end, freq="D", name="record_date")
    precipitation = pd.Series(
        [parsing.to_float(payload.get("prec"))[0] for payload in records["payload"]],
        index=pd.to_datetime(records["record_date"]), dtype=float,
    ).reindex(calendar)
    rain = rain_features(precipitation)
    coverage, metrics, comparisons = {}, [], []
    for target in ("tmin", "tmax"):
        frame = dataset.build_from_records(records, target, calendar_end=end)
        frame = frame.loc[frame["split"].isin(_PARTITIONS)].join(rain)
        train, train_coverage = _partition(frame.loc[frame["split"] == "train"])
        validation, validation_coverage = _partition(frame.loc[frame["split"] == "validation"])
        coverage[target] = {
            "train": train_coverage,
            "validation": validation_coverage,
            "protocol_m2_validation_rows": protocol_summary[target]["rows_by_split"]["validation"],
        }
        observed = validation["target"]
        metrics.append({
            "target": target, "family": "—", "configuration": "M0",
            **validation_metrics(target, observed, validation[f"{target}_lag2"]),
        })
        for family in ("Ridge", "HGB"):
            errors = {}
            for configuration, features in _FEATURES.items():
                model, params, cv_mae = select_model(family, features, train)
                predicted = model.predict(validation[features])
                errors[configuration] = (predicted - observed).abs().to_numpy()
                metrics.append({
                    "target": target, "family": family, "configuration": configuration,
                    "params": params, "cv_mae": cv_mae,
                    "hgb_edges": {
                        name: value in (min(HGB_GRID[name]), max(HGB_GRID[name]))
                        for name, value in params.items()
                    } if family == "HGB" else {},
                    **validation_metrics(target, observed, predicted),
                })
            for candidate, reference in (("M3", "M1"), ("M3", "M2"), ("M2", "M1")):
                delta, low, high = paired_bootstrap(errors[reference], errors[candidate])
                comparisons.append({
                    "target": target, "family": family, "comparison": f"{candidate}−{reference}",
                    "n": len(observed), "delta_mae": delta, "ci_lower": low, "ci_upper": high,
                })
    return coverage, metrics, comparisons


def _table(headers, rows) -> list[str]:
    return [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
        *("| " + " | ".join(map(str, row)) + " |" for row in rows),
        "",
    ]


def _format(value) -> str:
    return "—" if value is None else f"{value:.4f}".replace(".", ",")


def _markdown(coverage: dict, metrics: list[dict], comparisons: list[dict]) -> str:
    lines = [
        HEADER, "",
        "## Cobertura de las fechas comunes", "",
        "Se exige objetivo y M3 completos para todos los modelos. Los motivos pueden solaparse; "
        "la columna «Perdidas» cuenta cada fecha una sola vez. No se imputa precipitación.", "",
        *_table(
            ("Objetivo", "Partición", "Calendario", "Conservadas", "Perdidas", "Objetivo ausente",
             "Variables de M2", "dry_days", "prec_30", "prec_90", "Validación M2 del protocolo"),
            ((target, label, row["calendar_rows"], row["retained_rows"], row["discarded_total"],
              *row["discarded_by_reason"].values(),
              partitions["protocol_m2_validation_rows"] if split == "validation" else "—")
             for target, partitions in coverage.items() for split, label in _PARTITIONS.items()
             for row in (partitions[split],)),
        ),
        "## Hiperparámetros elegidos", "",
        "Menor MAE medio en cinco pliegues temporales dentro del entrenamiento. En caso de empate "
        "se conserva el primer candidato de la rejilla. La validación no participa en la elección.", "",
        *_table(
            ("Objetivo", "Familia", "Configuración", "Hiperparámetros", "MAE medio de CV (°C)"),
            ((row["target"], row["family"], row["configuration"],
              ", ".join(f"{name}={value}" for name, value in row["params"].items()), _format(row["cv_mae"]))
             for row in metrics if "params" in row),
        ),
        "## Métricas de validación", "",
        "Sesgo = predicho − observado. M0 usa la persistencia D−2.", "",
        *_table(
            ("Objetivo", "Familia", "Configuración", "N", "MAE (°C)", "RMSE (°C)", "Sesgo (°C)"),
            ((row["target"], row["family"], row["configuration"], row["n"],
              *(_format(row[key]) for key in ("mae", "rmse", "bias"))) for row in metrics),
        ),
        "## Extremos de validación", "",
        f"Según el valor observado: tmin < {config.EXTREME_TMIN_BELOW:g} °C "
        f"y tmax > {config.EXTREME_TMAX_ABOVE:g} °C.", "",
        *_table(
            ("Objetivo", "Familia", "Configuración", "N", "MAE (°C)", "Nota"),
            ((row["target"], row["family"], row["configuration"], row["extreme_n"],
              _format(row["extreme_mae"]), row["extreme_note"]) for row in metrics),
        ),
        "## Diferencias de MAE en validación", "",
        f"IC del 95 % por bootstrap pareado ({config.B} réplicas, semilla {config.SEED}). "
        "ΔMAE negativo favorece a la primera configuración; si el IC incluye 0, no hay mejora demostrable.", "",
        *_table(
            ("Objetivo", "Familia", "Comparación", "N", "ΔMAE (°C)", "IC 95 % inferior", "IC 95 % superior"),
            ((row["target"], row["family"], row["comparison"], row["n"],
              *(_format(row[key]) for key in ("delta_mae", "ci_lower", "ci_upper"))) for row in comparisons),
        ),
        "## Bordes de la rejilla HGB", "",
        "`min_samples_leaf` solo tiene dos valores, por lo que siempre se elige un extremo.", "",
        *_table(
            ("Objetivo", "Configuración", *HGB_GRID),
            ((row["target"], row["configuration"], *("Sí" if edge else "No" for edge in row["hgb_edges"].values()))
             for row in metrics if row["family"] == "HGB"),
        ),
    ]
    return "\n".join(lines)


def _frozen_hashes() -> dict:
    hashes = {}
    for pattern in _FROZEN_PATTERNS:
        for path in config.REPORTS_DIR.glob(pattern):
            if path.is_file():
                with path.open("rb") as file:
                    hashes[path] = file_digest(file, "sha256").hexdigest()
    return hashes


def _check_frozen(before: dict) -> None:
    after = _frozen_hashes()
    changed = sorted(path.name for path in before.keys() | after.keys() if before.get(path) != after.get(path))
    if changed:
        raise RuntimeError(f"Cambiaron los SHA-256 de los ficheros congelados: {', '.join(changed)}.")


def _write_outputs(coverage: dict, metrics: list[dict], comparisons: list[dict]) -> None:
    reports = config.REPORTS_DIR
    outputs = {
        "explore_coverage.json": json.dumps({"header": HEADER, "targets": coverage}, ensure_ascii=False, indent=2) + "\n",
        "explore_results.json": json.dumps(
            {"header": HEADER, "metrics": metrics, "comparisons": comparisons}, ensure_ascii=False, indent=2,
        ) + "\n",
        "explore_results.md": _markdown(coverage, metrics, comparisons),
    }
    rows = [{
        "kind": "metric", **row,
        **{key: json.dumps(row[key], ensure_ascii=False) for key in ("params", "hgb_edges") if key in row},
    } for row in metrics]
    outputs["explore_results.csv"] = f"# {HEADER}\n" + pd.DataFrame(
        [*rows, *({"kind": "comparison", **row} for row in comparisons)]
    ).to_csv(index=False, lineterminator="\n")
    for name, content in outputs.items():
        with (reports / name).open("x", encoding="utf-8", newline="") as file:
            file.write(content)
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    plots.explore_delta_mae(comparisons, HEADER)


def main() -> None:
    """Lee el run una vez y escribe solo salidas exploratorias nuevas."""
    reports = config.REPORTS_DIR
    outputs = [*(reports / f"explore_results.{ext}" for ext in ("csv", "md", "json")),
               reports / "explore_coverage.json", config.FIGURES_DIR / "explore_delta_mae.png"]
    for path in outputs:
        if path.exists():
            raise FileExistsError(f"No se sobrescribe la salida exploratoria existente: {path.name}.")
    before = _frozen_hashes()
    summary = json.loads((reports / "dataset_summary.json").read_text(encoding="utf-8"))
    coverage, metrics, comparisons = run_experiment(db.load_records(config.RUN_ID), summary)
    _check_frozen(before)
    try:
        _write_outputs(coverage, metrics, comparisons)
    finally:
        _check_frozen(before)


if __name__ == "__main__":
    main()
