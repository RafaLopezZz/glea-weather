import csv

import pytest
from matplotlib.figure import Figure

from glea import config, plots


@pytest.mark.parametrize("figure_model", [None, "HGB-M1"])
def test_plots_use_configured_model_and_only_training_correlations(tmp_path, monkeypatch, figure_model):
    reports = tmp_path / "reports"
    reports.mkdir()
    figures = tmp_path / "figures"
    monkeypatch.setattr(config, "REPORTS_DIR", reports)
    monkeypatch.setattr(config, "FIGURES_DIR", figures)
    targets = ("tmin", "tmax")
    candidates = ("Ridge-M1", "Ridge-M2", "HGB-M1", "HGB-M2")
    if figure_model is not None:
        monkeypatch.setattr(config, "FIGURE_MODEL", figure_model)
    with (reports / "test_predictions.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["record_date", "target", "observed", "M0", *candidates])
        for target in targets:
            for day in (1, 2):
                writer.writerow([f"2024-01-0{day}", target, day, day, *(
                    day + offset for offset in range(1, len(candidates) + 1)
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
        footer = [f"Fuente: AEMET OpenData, estación 7211B, run {config.RUN_ID}"]
        if path.name == "predicted_vs_observed.png":
            footer.insert(0, "Ridge-M1 (configuración térmica), el modelo recomendado; "
                             "Ridge-M2 es visualmente indistinguible")
        assert any(text.get_text().splitlines() == footer for text in figure.texts)
        saved[path.name] = figure.axes[:2]
        return savefig(figure, path, **kwargs)

    monkeypatch.setattr(Figure, "savefig", inspect)
    plots.main()

    assert {path.name for path in figures.iterdir()} == {
        "residuals_time.png", "predicted_vs_observed.png", "lag_correlation.png",
    }
    for path in figures.iterdir():
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    expected_model = figure_model or "Ridge-M1"
    assert config.FIGURE_MODEL == expected_model
    for panel in saved["predicted_vs_observed.png"]:
        assert expected_model in panel.get_title()
        offset = candidates.index(expected_model) + 1
        assert panel.collections[0].get_offsets().tolist() == [[1, 1 + offset], [2, 2 + offset]]
        assert list(panel.lines[0].get_xdata()) == list(panel.lines[0].get_ydata())
    for panel in saved["residuals_time.png"]:
        series = {line.get_label(): list(line.get_ydata()) for line in panel.lines}
        assert series["Ridge-M1"] == [-1, -1]
        assert series["Ridge-M2"] == [-2, -2]
    for panel in saved["lag_correlation.png"]:
        values = panel.images[0].get_array()
        assert values.shape == (3, 7)
        assert values.flatten().tolist() == pytest.approx([1.0] * 21)
        assert len(panel.texts) == 21
