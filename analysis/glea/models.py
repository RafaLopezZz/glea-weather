"""Selección en validación y reajuste sin utilizar la partición de test."""

import csv
import json
from itertools import product

import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from . import config, dataset


_FEATURES = {"M1": dataset.M1_FEATURES, "M2": dataset.M2_FEATURES}
_COLUMNS = [
    "target", "family", "configuration", "params", "mae", "rmse",
    "n_train", "n_validation", "selected",
]


def load_dataset(target: str) -> pd.DataFrame:
    """Carga solo entrenamiento y validación, antes de convertir fechas y valores."""
    with (config.REPORTS_DIR / f"dataset_{target}.csv").open(
        newline="", encoding="utf-8"
    ) as file:
        reader = csv.DictReader(file)
        frame = pd.DataFrame(
            (row for row in reader if row["split"] in ("train", "validation")),
            columns=reader.fieldnames,
        )
    frame["record_date"] = pd.to_datetime(frame["record_date"])
    frame = frame.set_index("record_date")
    numeric = [*dataset.M2_FEATURES, "target"]
    frame[numeric] = frame[numeric].apply(pd.to_numeric)
    return frame


def _fit(family: str, features: list[str], params: dict, train: pd.DataFrame) -> Pipeline:
    if family == "ridge":
        model = Pipeline([("scaler", StandardScaler()), ("model", Ridge(**params))])
    elif family == "hgb":
        model = Pipeline([("model", HistGradientBoostingRegressor(
            random_state=config.SEED, **params
        ))])
    else:
        raise ValueError(f"Familia de modelos desconocida: {family}")
    return model.fit(train[features], train["target"])


def _validation_row(
    target: str, family: str, configuration: str, params: dict,
    n_train: int, actual: pd.Series, predicted,
) -> dict:
    return {
        "target": target,
        "family": family,
        "configuration": configuration,
        "params": json.dumps(params, sort_keys=True),
        "mae": mean_absolute_error(actual, predicted),
        "rmse": root_mean_squared_error(actual, predicted),
        "n_train": n_train,
        "n_validation": len(actual),
        "selected": False,
    }


def _select(
    target: str, family: str, configuration: str,
    train: pd.DataFrame, validation: pd.DataFrame, features: list[str] | None = None,
) -> tuple[Pipeline, list[dict]]:
    if features is None:
        features = _FEATURES[configuration]
    grid = {"ridge": config.RIDGE_GRID, "hgb": config.HGB_GRID}[family]
    rows = []
    best_index = 0
    for values in product(*grid.values()):
        params = dict(zip(grid, values))
        model = _fit(family, features, params, train)
        rows.append(_validation_row(
            target, family, configuration, params, len(train),
            validation["target"], model.predict(validation[features]),
        ))
        # La comparación estricta conserva el primer candidato en caso de empate.
        if len(rows) == 1 or rows[-1]["mae"] < rows[best_index]["mae"]:
            best_index = len(rows) - 1
            best_model = model
    rows[best_index]["selected"] = True
    return best_model, rows


def refit(target: str, family: str, configuration: str, params: dict) -> Pipeline:
    """Reajusta el modelo con entrenamiento y validación para la evaluación posterior."""
    return _fit(family, _FEATURES[configuration], params, load_dataset(target))


def main() -> None:
    """Exporta las métricas de todos los candidatos y los hiperparámetros elegidos."""
    rows = []
    selected = {}
    for target in ("tmin", "tmax"):
        frame = load_dataset(target)
        train = frame.loc[frame["split"] == "train"]
        validation = frame.loc[frame["split"] == "validation"]
        rows.append(_validation_row(
            target, "m0", "M0", {}, len(train), validation["target"], validation[f"{target}_lag2"],
        ))
        selected[target] = {}
        for family in ("ridge", "hgb"):
            selected[target][family] = {}
            for configuration in _FEATURES:
                _, candidates = _select(target, family, configuration, train, validation)
                rows.extend(candidates)
                winner = next(row for row in candidates if row["selected"])
                selected[target][family][configuration] = {
                    "params": json.loads(winner["params"]),
                    "mae": winner["mae"],
                    "rmse": winner["rmse"],
                }

    pd.DataFrame(rows, columns=_COLUMNS).to_csv(config.REPORTS_DIR / "validation.csv", index=False)
    (config.REPORTS_DIR / "selected.json").write_text(
        json.dumps(selected, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
