"""Figuras con narrativa a partir de los informes existentes: python -m glea.story.

No conecta a la base de datos ni reajusta modelos. Los intervalos se calculan
por bootstrap sobre las predicciones ya publicadas, con los mismos B y semilla
que el protocolo.
"""

import json
from datetime import date
from io import BytesIO
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory

import matplotlib
import numpy as np
import pandas as pd
from jsonschema import Draft202012Validator

from . import config, post_metrics, textio

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.dates import MonthLocator, num2date
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator


SOURCE = "Fuente: elaboración propia con datos de AEMET OpenData (estación 7211B)"
SCHEMA = config.REPO_ROOT / "docs" / "viewer" / "story-index.schema.json"
_OUTPUT = ("figures", "story")
_SIZE = (16, 9)
_DPI = 100

# Mismos colores que el visor; las líneas y los marcadores evitan depender solo del color.
INK = "#1d1b1b"
MUTED = "#62595d"
GRID = "#e7e1e1"
OBSERVED = "#53444a"
M0 = "#7a7676"
M1 = "#e97132"
M2 = "#a14000"
_STYLE = {
    "observed": {"color": OBSERVED, "linestyle": "-"},
    "M0": {"color": M0, "linestyle": (0, (1, 2.5))},
    "M1": {"color": M1, "linestyle": (0, (6, 2))},
    "M2": {"color": M2, "linestyle": (0, (9, 2, 2, 2))},
}
_TARGETS = {"tmin": "Tmin", "tmax": "Tmax"}
_MARKERS = {"tmin": "o", "tmax": "s"}
_MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_RC = {
    "font.size": 17, "axes.titlesize": 19, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.labelsize": 17, "xtick.labelsize": 15, "ytick.labelsize": 15, "legend.fontsize": 15,
    "axes.edgecolor": MUTED, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 1, "axes.axisbelow": True,
    "legend.frameon": False, "lines.linewidth": 2.5, "svg.hashsalt": "glea-story", "svg.fonttype": "path",
}


def _decimal(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",").replace("-", "−")


def _comma_axis(axis, digits: int = 1) -> None:
    axis.set_major_formatter(FuncFormatter(lambda value, _: _decimal(value, digits)))


def _percent_axis(axis) -> None:
    axis.set_major_formatter(FuncFormatter(lambda value, _: f"{value * 100:.0f} %"))


def _fit_width(figure: Figure, text, minimum: float) -> None:
    """Reduce el cuerpo de un texto hasta que cabe en el ancho de la figura."""
    renderer = figure.canvas.get_renderer()
    limit = figure.bbox.width * 0.975
    while text.get_window_extent(renderer).x1 > limit and text.get_fontsize() > minimum:
        text.set_fontsize(text.get_fontsize() - 0.5)


def _figure(title: str, subtitle: str, note: str = "", **grid) -> tuple[Figure, np.ndarray]:
    figure, panels = plt.subplots(figsize=_SIZE, dpi=_DPI, layout="constrained", squeeze=False, **grid)
    footer_lines = note.count("\n") + 2 if note else 1
    bottom = 0.025 + 0.024 * footer_lines
    # rect = (izquierda, abajo, ancho, alto); el borde superior queda siempre bajo el subtítulo.
    figure.get_layout_engine().set(rect=(0.01, bottom, 0.98, 0.835 - bottom), w_pad=0.12, h_pad=0.1)
    _fit_width(figure, figure.text(0.012, 0.955, title, fontsize=28, fontweight="bold", va="top"), 20)
    _fit_width(figure, figure.text(0.012, 0.885, subtitle, fontsize=18, color=MUTED, va="top"), 14)
    footer = f"{note}\n{SOURCE}" if note else SOURCE
    figure.text(0.012, 0.012, footer, fontsize=13, color=MUTED, va="bottom", linespacing=1.5)
    return figure, panels


def _bootstrap_indices(n: int) -> np.ndarray:
    return np.random.default_rng(config.SEED).integers(n, size=(config.B, n))


def _mae_interval(errors: np.ndarray, indices: np.ndarray) -> tuple[float, float]:
    low, high = np.percentile(errors[indices].mean(axis=1), [2.5, 97.5])
    return float(low), float(high)


def _skill_interval(errors_m0: np.ndarray, errors_m1: np.ndarray) -> tuple[float, float]:
    indices = _bootstrap_indices(len(errors_m0))
    skills = 1 - errors_m1[indices].mean(axis=1) / errors_m0[indices].mean(axis=1)
    low, high = np.percentile(skills, [2.5, 97.5])
    return float(low), float(high)


def _absence_counts(audit: dict) -> pd.DataFrame:
    years = range(config.CALENDAR_START.year, config.CALENDAR_END.year + 1)
    counts = pd.DataFrame(0, index=["tmin", "tmax", "prec"], columns=list(years))
    for variable in counts.index:
        for category, dates in audit["variables"][variable]["special_dates"].items():
            for day in dates:
                counts.loc[variable, date.fromisoformat(day).year] += 1
    return counts


def f1_absences(audit: dict) -> dict:
    counts = _absence_counts(audit)
    total = audit["calendar"]["expected_days"]
    figure, panels = _figure(
        "Temperaturas casi completas; la lluvia tiene huecos en 2011, 2021 y 2022",
        f"Días sin dato numérico por año y variable · 2010–2025 · {total:,} días por variable".replace(",", "."),
        "Se cuentan los días ausentes y los valores no numéricos (por ejemplo, «Acum» en la precipitación).",
    )
    panel = panels[0, 0]
    ramp = LinearSegmentedColormap.from_list("absences", ["#fbf3ee", M2])
    image = np.ma.masked_equal(counts.to_numpy(), 0)
    panel.imshow(image, cmap=ramp, vmin=0, vmax=max(1, counts.to_numpy().max()), aspect="auto")
    panel.set_facecolor("white")
    panel.grid(False)
    panel.set_xticks(range(counts.shape[1]), counts.columns)
    labels = {"tmin": "Tmin", "tmax": "Tmax", "prec": "Precipitación"}
    panel.set_yticks(range(len(counts)), [
        f"{labels[variable]}\n{int(row.sum())} días · {_decimal(100 * row.sum() / total, 1)} %"
        for variable, row in counts.iterrows()
    ])
    panel.tick_params(axis="y", labelsize=17, labelcolor=INK, length=0)
    panel.tick_params(axis="x", length=0)
    for spine in panel.spines.values():
        spine.set_visible(False)
    threshold = counts.to_numpy().max() * 0.55
    for row, (_, values) in enumerate(counts.iterrows()):
        for column, value in enumerate(values):
            panel.text(column, row, str(value), ha="center", va="center", fontsize=16,
                       color="white" if value > threshold else (MUTED if value == 0 else INK))
    for row in range(len(counts) - 1):
        panel.axhline(row + 0.5, color="white", linewidth=4)
    for column in range(counts.shape[1] - 1):
        panel.axvline(column + 0.5, color="white", linewidth=4)
    return {"figure": figure, "counts": counts}


def _test_errors(predictions: pd.DataFrame, target: str, models: tuple[str, ...]) -> dict[str, np.ndarray]:
    rows = predictions.loc[predictions["target"] == target]
    return {model: (rows[model] - rows["observed"]).abs().to_numpy() for model in models}


def f2_mae(predictions: pd.DataFrame) -> dict:
    models = ("M0", "Ridge-M1", "Ridge-M2", "HGB-M1", "HGB-M2")
    n = int((predictions["target"] == "tmin").sum())
    figure, panels = _figure(
        "Los modelos reducen el error un 15–18 % frente a la persistencia",
        f"MAE en test 2024–2025 · N = {n} días por variable · IC del 95 % por bootstrap "
        f"({config.B:,} remuestreos)".replace(",", "."),
        "El porcentaje es la reducción del MAE frente a M0, la persistencia del último dato disponible (D − 2).",
        ncols=2, sharex=True,
    )
    values = {}
    for panel, (target, label) in zip(panels[0], _TARGETS.items()):
        errors = _test_errors(predictions, target, models)
        indices = _bootstrap_indices(len(errors["M0"]))
        baseline = errors["M0"].mean()
        for position, model in enumerate(models):
            mae = errors[model].mean()
            low, high = _mae_interval(errors[model], indices)
            configuration = model.split("-")[-1]
            color = _STYLE[configuration]["color"]
            hollow = model.startswith("HGB")
            panel.plot([low, high], [position, position], color=color, linewidth=3, solid_capstyle="round")
            panel.plot(mae, position, marker="s" if hollow else "o", markersize=13, color=color,
                       markerfacecolor="white" if hollow else color, markeredgewidth=2.5, linestyle="none")
            text = "referencia" if model == "M0" else f"−{_decimal(100 * (1 - mae / baseline), 1)} %"
            panel.annotate(f"{_decimal(mae)} °C · {text}", (high, position), xytext=(12, 0),
                           textcoords="offset points", va="center", fontsize=15, color=INK)
            values[target, model] = {"mae": mae, "ci": (low, high), "skill": 1 - mae / baseline}
        panel.set_yticks(range(len(models)), models)
        panel.invert_yaxis()
        panel.set_title(label)
        panel.set_xlabel("MAE (°C)")
        panel.grid(axis="y", visible=False)
        _comma_axis(panel.xaxis)
    left = min(value["ci"][0] for value in values.values())
    right = max(value["ci"][1] for value in values.values())
    panels[0, 0].set_xlim(left - 0.15, right + 1.2)
    return {"figure": figure, "values": values}


def f3_rain(results: pd.DataFrame) -> dict:
    rows = results.loc[results["delta_mae"].notna()].reset_index(drop=True)
    n = int(rows["n"].iloc[0])
    figure, panels = _figure(
        "Añadir la lluvia no reduce el error de forma demostrable",
        f"ΔMAE = MAE(M2, con precipitación) − MAE(M1) · test 2024–2025 · N = {n} · "
        f"IC del 95 % por bootstrap pareado",
        "Todos los intervalos contienen el 0: ninguna diferencia es demostrable. "
        "Valores negativos indicarían que la lluvia ayuda.",
    )
    panel = panels[0, 0]
    labels = []
    for position, row in rows.iterrows():
        panel.plot([row["ci_lower"], row["ci_upper"]], [position, position], color=M2, linewidth=4,
                   solid_capstyle="round")
        panel.plot(row["delta_mae"], position, marker="o", markersize=15, color=M2,
                   markeredgecolor="white", markeredgewidth=2)
        panel.annotate(
            f"{_decimal(row['delta_mae'], 3)} °C  [{_decimal(row['ci_lower'], 3)}; {_decimal(row['ci_upper'], 3)}]",
            (row["ci_upper"], position), xytext=(14, 0), textcoords="offset points", va="center", fontsize=16,
        )
        labels.append(f"{_TARGETS[row['target']]} · {row['family']}")
    panel.axvline(0, color=INK, linewidth=2)
    panel.annotate("sin diferencia", (0, len(rows) - 0.45), xytext=(8, 0), textcoords="offset points",
                   ha="left", va="bottom", fontsize=15, color=MUTED)
    panel.set_yticks(range(len(rows)), labels)
    panel.tick_params(axis="y", labelsize=18, labelcolor=INK)
    panel.set_ylim(len(rows) - 0.3, -0.6)
    panel.grid(axis="y", visible=False)
    span = max(abs(rows["ci_lower"]).max(), abs(rows["ci_upper"]).max())
    panel.set_xlim(-span * 1.6, span * 2.6)
    panel.set_xlabel("ΔMAE (°C)")
    _comma_axis(panel.xaxis, 2)
    return {"figure": figure, "rows": rows}


def f4_months(predictions: pd.DataFrame) -> dict:
    months = predictions["record_date"].dt.month
    counts = predictions.groupby([predictions["target"], months]).size()
    figure, panels = _figure(
        "El modelo supera a la persistencia todos los meses; en agosto, por muy poco",
        f"MAE mensual en test 2024–2025 · entre {counts.min()} y {counts.max()} días por mes y variable",
        "M0 es la persistencia (D − 2); Ridge-M1 es el modelo de referencia del proyecto.",
        ncols=2, sharey=True,
    )
    values = {}
    for panel, (target, label) in zip(panels[0], _TARGETS.items()):
        selected = predictions["target"] == target
        for model, style in (("M0", "M0"), ("Ridge-M1", "M1")):
            errors = (predictions.loc[selected, model] - predictions.loc[selected, "observed"]).abs()
            mae = errors.groupby(months[selected]).mean()
            values[target, model] = mae
            panel.plot(mae.index, mae.to_numpy(), marker="o", markersize=8, label=model, **_STYLE[style])
            panel.annotate(model, (12, mae.iloc[-1]), xytext=(10, 0), textcoords="offset points",
                           va="center", fontsize=15, color=INK)
        panel.set_xticks(range(1, 13), _MONTHS)
        panel.set_xlim(0.6, 13.4)
        panel.set_title(label)
        panel.set_ylabel("MAE (°C)")
        _comma_axis(panel.yaxis)
    top = max(series.max() for series in values.values())
    panels[0, 0].set_ylim(0, top * 1.12)
    panels[0, 0].legend(loc="lower left")
    return {"figure": figure, "values": values, "counts": counts}


def f5_extremes(predictions: pd.DataFrame) -> dict:
    model = config.FIGURE_MODEL
    thresholds = {
        "tmin": ("<", config.EXTREME_TMIN_BELOW), "tmax": (">", config.EXTREME_TMAX_ABOVE),
    }
    figure, panels = _figure(
        "En los extremos, el modelo se queda corto",
        f"Observado frente a predicho por {model} · test 2024–2025 · "
        f"resaltados los días con Tmin < {config.EXTREME_TMIN_BELOW:g} °C y Tmax > {config.EXTREME_TMAX_ABOVE:g} °C",
        "Sesgo = media de (predicho − observado). Por encima de la diagonal, el modelo sobrestima; "
        "por debajo, subestima.",
        ncols=2,
    )
    values = {}
    for panel, (target, label) in zip(panels[0], _TARGETS.items()):
        rows = predictions.loc[predictions["target"] == target]
        sign, threshold = thresholds[target]
        extreme = rows["observed"] < threshold if sign == "<" else rows["observed"] > threshold
        limits = [min(rows["observed"].min(), rows[model].min()) - 1, max(rows["observed"].max(), rows[model].max()) + 1]
        panel.plot(limits, limits, color=INK, linewidth=1.5, linestyle="--")
        panel.scatter(rows.loc[~extreme, "observed"], rows.loc[~extreme, model], s=22, color=M0, alpha=0.45,
                      linewidths=0, label="Resto de días")
        panel.scatter(rows.loc[extreme, "observed"], rows.loc[extreme, model], s=60, color=M2,
                      edgecolors="white", linewidths=1, label=f"{label} {sign} {threshold:g} °C")
        bias = float((rows.loc[extreme, model] - rows.loc[extreme, "observed"]).mean())
        values[target] = {"n": int(extreme.sum()), "bias": bias}
        panel.text(0.03, 0.95, f"{int(extreme.sum())} días extremos\nsesgo medio {_decimal(bias, 1)} °C",
                   transform=panel.transAxes, va="top", fontsize=16, color=INK,
                   bbox={"facecolor": "white", "edgecolor": GRID, "boxstyle": "round,pad=0.5"})
        panel.set(xlim=limits, ylim=limits, title=label)
        panel.set_aspect("equal", adjustable="box")
        panel.set_xlabel("Observado (°C)")
        panel.set_ylabel("Predicho (°C)")
        panel.legend(loc="lower right")
    return {"figure": figure, "values": values}


def _contrast_note(contrasts: pd.DataFrame) -> str:
    rows = contrasts.set_index(["contrast", "target"])

    def cell(contrast: str, target: str, digits: int, unit: str = "") -> str:
        row = rows.loc[(contrast, target)]
        sign = "+" if row["estimate"] >= 0 else ""
        return (f"{_TARGETS[target]} {sign}{_decimal(row['estimate'], digits)}{unit} "
                f"[{_decimal(row['ci_lower'], digits)}; {_decimal(row['ci_upper'], digits)}]")

    first, last = int(contrasts["first_k"].iloc[0]), int(contrasts["last_k"].iloc[0])
    return (
        f"Contrastes k = {last} frente a k = {first}, bootstrap pareado (IC del 95 %): "
        f"(i) skill(k = {last}) − skill(k = {first}): "
        + "; ".join(cell("skill_change", target, 3) for target in _TARGETS) + "."
        + f"\n(ii) [MAE_M0({last}) − MAE_M0({first})] − [MAE_Ridge({last}) − MAE_Ridge({first})]: "
        + "; ".join(cell("persistence_gap_change", target, 2, " °C") for target in _TARGETS) + "."
    )


def f6_leads(horizons: pd.DataFrame, lead_predictions: pd.DataFrame, contrasts: pd.DataFrame) -> dict:
    leads = sorted(horizons["k"].unique())
    n = int(horizons["n"].iloc[0])
    figure, panels = _figure(
        "Con más días de desfase, el modelo pierde menos acierto que la persistencia",
        f"Test 2024–2025 · las mismas {n} fechas para k = {leads[0]}…{leads[-1]} · IC del 95 % por bootstrap pareado",
        "k = días entre el último dato disponible y la fecha estimada. Análisis posterior al congelado. "
        "HGB-M1 (marcadores huecos, sin IC) sigue la misma tendencia.\n" + _contrast_note(contrasts),
        ncols=2,
    )
    absolute, relative = panels[0]
    values = {}
    for target, label in _TARGETS.items():
        rows = horizons.loc[horizons["variable"] == target].set_index(["model", "k"])["mae"]
        for model, style in (("M0", "M0"), ("Ridge-M1", "M1")):
            series = rows.loc[model].reindex(leads)
            absolute.plot(leads, series.to_numpy(), marker=_MARKERS[target], markersize=10, **_STYLE[style])
            absolute.annotate(f"{label} · {model}", (leads[-1], series.iloc[-1]), xytext=(12, 0),
                              textcoords="offset points", va="center", fontsize=15, color=INK)

        offset = -0.09 if target == "tmin" else 0.09
        skills, intervals = [], []
        for lead_days in leads:
            selected = lead_predictions.loc[(lead_predictions["k"] == lead_days) & (lead_predictions["target"] == target)]
            errors = {model: (selected[model] - selected["observed"]).abs().to_numpy() for model in ("M0", "Ridge-M1")}
            skills.append(1 - errors["Ridge-M1"].mean() / errors["M0"].mean())
            intervals.append(_skill_interval(errors["M0"], errors["Ridge-M1"]))
        positions = [lead_days + offset for lead_days in leads]
        low = [skill - interval[0] for skill, interval in zip(skills, intervals)]
        high = [interval[1] - skill for skill, interval in zip(skills, intervals)]
        relative.errorbar(positions, skills, yerr=[low, high], color=M1, marker=_MARKERS[target], markersize=11,
                          capsize=5, elinewidth=2.5, linewidth=2.5, label=f"{label} · Ridge-M1")
        hgb = horizons.loc[(horizons["variable"] == target) & (horizons["model"] == "HGB-M1")].set_index("k")["skill"]
        relative.plot(positions, hgb.reindex(leads).to_numpy(), color=M1, marker=_MARKERS[target], markersize=10,
                      markerfacecolor="white", markeredgewidth=2, linewidth=1.2, linestyle=(0, (2, 2)),
                      label=f"{label} · HGB-M1")
        relative.annotate(label, (positions[-1], skills[-1]), xytext=(16, 10 if target == "tmax" else -10),
                          textcoords="offset points", va="center", fontsize=15, color=INK)
        values[target] = {"skill": dict(zip(leads, skills)), "interval": dict(zip(leads, intervals))}

    absolute.set_title("(a) Error absoluto: crece para los dos")
    absolute.set_ylabel("MAE (°C)")
    absolute.set_ylim(bottom=0)
    _comma_axis(absolute.yaxis)
    relative.set_title("(b) Ventaja relativa: crece en Tmax;" + chr(10) + "en Tmin, tendencia no demostrable")
    relative.set_ylabel("Reducción del MAE frente a M0")
    relative.set_ylim(0, max(interval[1] for value in values.values() for interval in value["interval"].values()) * 1.15)
    _percent_axis(relative.yaxis)
    relative.legend(loc="lower right", ncols=2)
    for panel in panels[0]:
        panel.set_xticks(leads)
        panel.set_xlim(leads[0] - 0.3, leads[-1] + 0.9)
        panel.set_xlabel("Desfase k (días)")
    return {"figure": figure, "values": values}


def f7_summer(predictions: pd.DataFrame) -> dict:
    start = pd.Timestamp("2025-06-01")
    end = start + pd.Timedelta(days=89)
    window = predictions.loc[predictions["record_date"].between(start, end)]
    figure, panels = _figure(
        "En verano, el modelo suaviza los picos y la persistencia los repite dos días tarde",
        f"Del 1 de junio al 29 de agosto de 2025 · {window['record_date'].nunique()} días del test",
        "M0 repite el dato de dos días antes; Ridge-M1 combina la última semana disponible y la época del año.",
        nrows=2, sharex=True,
    )
    for panel, (target, label) in zip(panels[:, 0], (("tmax", "Tmax"), ("tmin", "Tmin"))):
        rows = window.loc[window["target"] == target]
        for column, style, name in (("observed", "observed", "Observado"), ("M0", "M0", "M0"),
                                    ("Ridge-M1", "M1", "Ridge-M1")):
            panel.plot(rows["record_date"], rows[column], label=name, **_STYLE[style])
        panel.set_title(label)
        panel.set_ylabel("°C")
        panel.yaxis.set_major_locator(MaxNLocator(integer=True))
    panels[0, 0].legend(loc="upper left", ncols=3)
    panels[1, 0].xaxis.set_major_locator(MonthLocator(bymonthday=1))
    panels[1, 0].xaxis.set_major_formatter(
        FuncFormatter(lambda value, _: f"1 {_MONTHS[num2date(value).month - 1]} 25")
    )
    return {"figure": figure, "window": window}


_SECTIONS = {
    "F1": "Datos", "F2": "Resultado principal", "F3": "Precipitación", "F4": "Estacionalidad",
    "F5": "Extremos", "F6": "Desfase", "F7": "Ejemplo",
}


def _inputs(reports: Path) -> dict:
    predictions_path = reports / "test_predictions.csv"
    post_metrics._check_inputs(predictions_path)
    return {
        "audit": json.loads((reports / "audit.json").read_text(encoding="utf-8")),
        "predictions": pd.read_csv(predictions_path, parse_dates=["record_date"]),
        "results": pd.read_csv(reports / "test_results.csv"),
        "horizons": pd.read_csv(reports / "posthoc-horizons" / "horizons.csv"),
        "lead_predictions": pd.read_csv(reports / "posthoc-horizons" / "predictions.csv"),
        "lead_contrasts": pd.read_csv(reports / "posthoc-horizons" / "lead_contrasts.csv"),
    }


def build(inputs: dict) -> dict[str, dict]:
    """Devuelve cada figura con los valores que dibuja, sin guardarla."""
    with plt.rc_context(_RC):
        return {
            "F1": f1_absences(inputs["audit"]),
            "F2": f2_mae(inputs["predictions"]),
            "F3": f3_rain(inputs["results"]),
            "F4": f4_months(inputs["predictions"]),
            "F5": f5_extremes(inputs["predictions"]),
            "F6": f6_leads(inputs["horizons"], inputs["lead_predictions"], inputs["lead_contrasts"]),
            "F7": f7_summer(inputs["predictions"]),
        }


def _texts(figure: Figure) -> tuple[str, str, str]:
    title, subtitle, footer = (text.get_text() for text in figure.texts[:3])
    return title, subtitle, footer.replace("\n", " ")


def _write(figures: dict[str, dict], directory: Path) -> dict:
    entries = []
    with plt.rc_context(_RC):
        for order, (figure_id, built) in enumerate(figures.items(), start=1):
            figure = built["figure"]
            title, subtitle, caption = _texts(figure)
            files = {"svg": f"{figure_id}.svg", "png": f"{figure_id}.png"}
            try:
                svg = BytesIO()
                figure.savefig(svg, format="svg", metadata={"Date": None})
                (directory / files["svg"]).write_bytes(textio.to_crlf(svg.getvalue()))
                figure.savefig(directory / files["png"], dpi=_DPI)
            finally:
                plt.close(figure)
            entries.append({
                "id": figure_id, "order": order, "section": _SECTIONS[figure_id],
                "title": title, "subtitle": subtitle, "caption": caption, "files": files,
                "sha256": {kind: post_metrics._sha256(directory / name) for kind, name in files.items()},
            })
    index = {"version": 1, "figures": entries}
    Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8"))).validate(index)
    (directory / "index.json").write_text(
        json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return index


def main() -> None:
    """Regenera las siete figuras y su índice; no forman parte de la evidencia congelada."""
    reports = config.REPORTS_DIR
    output = reports.joinpath(*_OUTPUT)
    output.parent.mkdir(parents=True, exist_ok=True)
    figures = build(_inputs(reports))
    with TemporaryDirectory(prefix=".story-", dir=output.parent) as directory:
        staged = Path(directory) / "story"
        staged.mkdir()
        _write(figures, staged)
        if output.exists():
            rmtree(output)
        staged.rename(output)
    print(f"Siete figuras e index.json en {output.relative_to(config.ANALYSIS_ROOT).as_posix()}/.")


if __name__ == "__main__":
    main()
