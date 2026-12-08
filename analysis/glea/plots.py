"""Dibuja las figuras del experimento a partir de los informes existentes."""

import csv
import json

import matplotlib
import pandas as pd

from . import config

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.figure import Figure


_TARGET_LABELS = {"tmin": "Temperatura mínima", "tmax": "Temperatura máxima"}
_LAG_VARIABLES = ("tmin", "tmax", "prec")
_FAMILIES = {"ridge": "Ridge", "hgb": "HGB"}


def _best_model(selection: dict) -> str:
    _, model = min(
        (selection[key][mode]["mae"], f"{label}-{mode}")
        for key, label in _FAMILIES.items()
        for mode in ("M1", "M2")
    )
    return model


def _save(figure: Figure, name: str) -> None:
    figure.supxlabel(
        f"Fuente: AEMET OpenData, estación 7211B, run {config.RUN_ID}", fontsize=9
    )
    try:
        figure.savefig(config.FIGURES_DIR / name, dpi=150)
    finally:
        plt.close(figure)


def _residuals(predictions: pd.DataFrame) -> None:
    figure, panels = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    figure.suptitle("Residuos de Ridge en el conjunto de test")
    for (target, label), panel in zip(_TARGET_LABELS.items(), panels):
        rows = predictions.loc[predictions["target"] == target].sort_values("record_date")
        for model in ("Ridge-M1", "Ridge-M2"):
            panel.plot(rows["record_date"], rows["observed"] - rows[model],
                       label=model, linewidth=0.8, alpha=0.8)
        panel.axhline(0, color="0.35", linestyle="--", linewidth=1)
        panel.set(title=label, xlabel="Fecha", ylabel="Observado − predicho (°C)")
        panel.tick_params(axis="x", labelrotation=30)
        panel.legend()
    _save(figure, "residuals_time.png")


def _predicted_vs_observed(predictions: pd.DataFrame, selected: dict) -> None:
    figure, panels = plt.subplots(1, 2, figsize=(10, 5), layout="constrained")
    figure.suptitle("Predicción frente a observación en el conjunto de test")
    for (target, label), panel in zip(_TARGET_LABELS.items(), panels):
        model = _best_model(selected[target])
        rows = predictions.loc[predictions["target"] == target]
        observed, predicted = rows["observed"], rows[model]
        limits = [min(observed.min(), predicted.min()), max(observed.max(), predicted.max())]
        panel.scatter(observed, predicted, s=12, alpha=0.5)
        panel.plot(limits, limits, color="0.35", linestyle="--", linewidth=1)
        panel.set(title=f"{label} · {model}", xlabel="Observado (°C)", ylabel="Predicho (°C)")
        panel.set_aspect("equal", adjustable="box")
    _save(figure, "predicted_vs_observed.png")


def _training_correlations(target: str):
    features = [f"{variable}_lag{k}" for variable in _LAG_VARIABLES for k in config.LAGS]
    columns = [*features, "target"]
    with (config.REPORTS_DIR / f"dataset_{target}.csv").open(
        newline="", encoding="utf-8"
    ) as file:
        train = pd.DataFrame(
            ([row[name] for name in columns] for row in csv.DictReader(file) if row["split"] == "train"),
            columns=columns, dtype=float,
        )
    return train[features].corrwith(train["target"]).to_numpy().reshape(
        len(_LAG_VARIABLES), len(config.LAGS)
    )


def _lag_correlation() -> None:
    figure, panels = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    figure.suptitle("Correlación con el objetivo (solo entrenamiento)")
    for (target, label), panel in zip(_TARGET_LABELS.items(), panels):
        correlations = _training_correlations(target)
        image = panel.imshow(correlations, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto")
        panel.set_xticks(range(len(config.LAGS)), config.LAGS)
        panel.set_yticks(range(len(_LAG_VARIABLES)), _LAG_VARIABLES)
        panel.set(title=label, xlabel="Retardo k (días)", ylabel="Variable")
        for row, values in enumerate(correlations):
            for col, value in enumerate(values):
                text = "—" if pd.isna(value) else f"{value:.2f}"
                panel.text(col, row, text, ha="center", va="center",
                           color="white" if abs(value) > 0.6 else "black")
    figure.colorbar(image, ax=panels, label="Correlación de Pearson")
    _save(figure, "lag_correlation.png")


def main() -> None:
    """Genera los tres PNG sin conectar a la base de datos."""
    predictions = pd.read_csv(
        config.REPORTS_DIR / "test_predictions.csv", parse_dates=["record_date"]
    )
    selected = json.loads((config.REPORTS_DIR / "selected.json").read_text(encoding="utf-8"))
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    _residuals(predictions)
    _predicted_vs_observed(predictions, selected)
    _lag_correlation()


if __name__ == "__main__":
    main()
