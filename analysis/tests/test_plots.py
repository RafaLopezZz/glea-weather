import csv
import json

import pytest
from matplotlib.figure import Figure

from glea import config, plots


def test_plots_use_validation_mae_and_only_training_correlations(tmp_path, monkeypatch):
    reports = tmp_path / "reports"
    reports.mkdir()
    figures = tmp_path / "figures"
    monkeypatch.setattr(config, "REPORTS_DIR", reports)
    monkeypatch.setattr(config, "FIGURES_DIR", figures)
    targets = ("tmin", "tmax")
    candidates = ("Ridge-M1", "Ridge-M2", "HGB-M1", "HGB-M2")
    winners = {"tmin": "HGB-M2", "tmax": "Ridge-M1"}
    selected = {
        target: {family.lower(): {
            mode: {"mae": 1 if f"{family}-{mode}" == winners[target] else 2}
            for mode in ("M1", "M2")
        } for family in ("Ridge", "HGB")} for target in targets
    }
    (reports / "selected.json").write_text(json.dumps(selected), encoding="utf-8")
    with (reports / "test_predictions.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["record_date", "target", "observed", "M0", *candidates])
        for target in targets:
            for day in (1, 2):
                writer.writerow([f"2024-01-0{day}", target, day, day, *(
                    day + offset + 1 if model == winners[target] else day
                    for offset, model in enumerate(candidates)
                )])
    for target in targets:
        with (reports / f"dataset_{target}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["split", "target", *(
                f"{variable}_lag{k}" for variable in (*targets, "prec") for k in config.LAGS
            )])
            writer.writerows((split, observed, *([lag] * 21)) for split, observed, lag in (
                ("train", 1, 2), ("train", 2, 4), ("train", 3, 6),
                ("validation", 100, -100), ("test", 200, -200),
            ))

    saved = {}
    savefig = Figure.savefig

    def inspect(figure, path, **kwargs):
        assert kwargs["dpi"] == 150
        assert any(text.get_text() == (
            f"Fuente: AEMET OpenData, estación 7211B, run {config.RUN_ID}"
        ) for text in figure.texts)
        saved[path.name] = figure.axes[:2]
        return savefig(figure, path, **kwargs)

    monkeypatch.setattr(Figure, "savefig", inspect)
    plots.main()

    assert {path.name for path in figures.iterdir()} == {
        "residuals_time.png", "predicted_vs_observed.png", "lag_correlation.png",
    }
    for path in figures.iterdir():
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    for target, panel in zip(targets, saved["predicted_vs_observed.png"]):
        assert winners[target] in panel.get_title()
        offset = candidates.index(winners[target]) + 1
        assert panel.collections[0].get_offsets().tolist() == [[1, 1 + offset], [2, 2 + offset]]
        assert list(panel.lines[0].get_xdata()) == list(panel.lines[0].get_ydata())
    for target, panel in zip(targets, saved["residuals_time.png"]):
        series = {line.get_label(): list(line.get_ydata()) for line in panel.lines}
        assert series["Ridge-M1"] == ([-1, -1] if target == "tmax" else [0, 0])
        assert series["Ridge-M2"] == [0, 0]
    for panel in saved["lag_correlation.png"]:
        values = panel.images[0].get_array()
        assert values.shape == (3, 7)
        assert values.flatten().tolist() == pytest.approx([1.0] * 21)
        assert len(panel.texts) == 21
