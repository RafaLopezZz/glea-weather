"""Dibuja las figuras del experimento a partir de los informes existentes."""

import csv

import matplotlib
import pandas as pd

from . import config

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.figure import Figure


_TARGET_LABELS = {"tmin": "Temperatura mínima", "tmax": "Temperatura máxima"}
_LAG_VARIABLES = ("tmin", "tmax", "prec")


def _save(figure: Figure, name: str, *, note: str = "") -> None:
    source = f"Fuente: AEMET OpenData, estación 7211B, run {config.RUN_ID}"
    figure.supxlabel(f"{note}\n{source}" if note else source, fontsize=9)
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


def _predicted_vs_observed(predictions: pd.DataFrame) -> None:
    figure, panels = plt.subplots(1, 2, figsize=(10, 5), layout="constrained")
    figure.suptitle("Predicción frente a observación en el conjunto de test")
    model = config.FIGURE_MODEL
    for (target, label), panel in zip(_TARGET_LABELS.items(), panels):
        rows = predictions.loc[predictions["target"] == target]
        observed, predicted = rows["observed"], rows[model]
        limits = [min(observed.min(), predicted.min()), max(observed.max(), predicted.max())]
        panel.scatter(observed, predicted, s=12, alpha=0.5)
        panel.plot(limits, limits, color="0.35", linestyle="--", linewidth=1)
        panel.set(title=f"{label} · {model}", xlabel="Observado (°C)", ylabel="Predicho (°C)")
        panel.set_aspect("equal", adjustable="box")
    _save(
        figure, "predicted_vs_observed.png",
        note="Ridge-M1 (configuración térmica), el modelo recomendado; "
             "Ridge-M2 es visualmente indistinguible",
    )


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
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    _residuals(predictions)
    _predicted_vs_observed(predictions)
    _lag_correlation()


def post_mae_by_season(metrics: list[dict], seasons: tuple[str, ...], header: str) -> None:
    """Compara el MAE estacional de M0 y las dos variantes de Ridge."""
    figure, panels = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    figure.suptitle(f"MAE por estación en el conjunto de test\n{header}", fontsize=10)
    models = ("M0", "Ridge-M1", "Ridge-M2")
    for (target, label), panel in zip(_TARGET_LABELS.items(), panels):
        values = {(row["model"], row["subset"]): row["mae"] for row in metrics
                  if row["target"] == target}
        for offset, model in enumerate(models, start=-1):
            heights = [values[model, season] for season in seasons]
            panel.bar([index + offset * 0.25 for index in range(len(seasons))],
                      [float("nan") if value is None else value for value in heights],
                      width=0.25, label=model)
        panel.set_xticks(range(len(seasons)), seasons)
        panel.set(title=label, xlabel="Estación del año", ylabel="MAE (°C)")
        panel.legend()
    _save(figure, "post_mae_by_season.png")


def post_bias_extremes(metrics: list[dict], header: str) -> None:
    """Contrasta el sesgo general y extremo de Ridge-M1."""
    figure, panels = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    figure.suptitle(f"Sesgo de Ridge-M1: todo el test frente a extremos\n{header}", fontsize=10)
    for (target, label), panel in zip(_TARGET_LABELS.items(), panels):
        values = {row["subset"]: row["bias"] for row in metrics
                  if row["target"] == target and row["model"] == "Ridge-M1"}
        heights = [values["all"], values["extreme"]]
        panel.bar(["Todo el test", "Extremos"],
                  [float("nan") if value is None else value for value in heights])
        panel.axhline(0, color="0.35", linestyle="--", linewidth=1)
        panel.set(title=label, xlabel="Subconjunto", ylabel="Sesgo: predicho − observado (°C)")
    _save(figure, "post_bias_extremes.png")


def explore_delta_mae(comparisons: list[dict], header: str) -> None:
    """Dibuja las diferencias pareadas y sus IC en validación, frente a M1."""
    figure, panels = plt.subplots(1, 2, figsize=(12, 4.5), sharey=True, layout="constrained")
    figure.suptitle("Diferencia de MAE frente a M1 en validación · IC del 95 %")
    families = ("Ridge", "HGB")
    for (target, label), panel in zip(_TARGET_LABELS.items(), panels):
        for comparison, offset, color in (("M2−M1", -0.13, "C0"), ("M3−M1", 0.13, "C1")):
            rows = {row["family"]: row for row in comparisons
                    if row["target"] == target and row["comparison"] == comparison}
            positions = [i + offset for i in range(len(families))]
            for position, family in zip(positions, families):
                row = rows[family]
                low, high = row["ci_lower"], row["ci_upper"]
                panel.errorbar(position, (low + high) / 2, yerr=(high - low) / 2,
                               color=color, capsize=4, fmt="none")
            panel.scatter(positions, [rows[family]["delta_mae"] for family in families],
                          color=color, label=comparison, zorder=3)
        panel.axhline(0, color="0.35", linestyle="--", linewidth=1)
        panel.set_xticks(range(len(families)), families)
        panel.set(title=label, xlabel="Familia de modelos", ylabel="ΔMAE (°C)")
        panel.legend()
    _save(figure, "explore_delta_mae.png", note=header)


if __name__ == "__main__":
    main()
