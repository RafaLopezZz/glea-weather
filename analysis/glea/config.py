"""Constantes del protocolo de análisis."""

from datetime import date
from pathlib import Path

RUN_ID = "755bbf9d-e888-4825-b2f0-a8e39cb4b9b6"

# Los dos extremos de cada partición son inclusivos.
SPLIT_BOUNDS = {
    "train": (date(2010, 1, 1), date(2021, 12, 31)),
    "validation": (date(2022, 1, 1), date(2023, 12, 31)),
    "test": (date(2024, 1, 1), date(2025, 12, 31)),
}
LAGS = tuple(range(2, 9))
CALENDAR_START = date(2010, 1, 1)
CALENDAR_END = date(2025, 12, 31)
AUDIT_START = CALENDAR_START
AUDIT_END_EXCLUSIVE = date(2026, 1, 1)

RIDGE_GRID = {"alpha": (0.01, 0.1, 1, 10, 100, 1000)}
HGB_GRID = {
    "max_depth": (3, None),
    "learning_rate": (0.05, 0.1),
    "max_iter": (200, 500),
}
SEED = 42
B = 2000
EXTREME_TMIN_BELOW = 5.0
EXTREME_TMAX_ABOVE = 35.0
FIGURE_MODEL = "Ridge-M1"

ANALYSIS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ANALYSIS_ROOT.parent
REPORTS_DIR = ANALYSIS_ROOT / "reports"
FIGURES_DIR = ANALYSIS_ROOT / "figures"
MANIFEST_PATH = REPO_ROOT / "data" / "raw" / "7211B" / RUN_ID / "manifest.json"
DEFAULT_DB_NAME = "gleaweather"
