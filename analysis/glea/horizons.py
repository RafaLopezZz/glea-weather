"""Análisis posterior por desfase k = D − L con modelos directos: python -m glea.horizons.

Para cada k se construye un dataset propio, cuyas entradas son L, L−1, …, L−6
con L = D − k, y se entrena un modelo que estima D directamente. No es
recursivo: nunca usa como entrada la estimación de un día intermedio.
"""

import json
import platform
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from . import config, dataset, db, evaluate, final_models, models, post_metrics, textio


HEADER = (
    "Análisis posterior al congelado; no modifica el protocolo ni los resultados "
    "del test principal"
)
LEADS = (2, 3, 4, 5)
_FROZEN_LEAD = 2
_TARGETS = ("tmin", "tmax")
_MODELS = ("M0", "Ridge-M1", "HGB-M1")
_COLUMNS = ("k", "variable", "model", "n", "mae", "rmse", "skill", "delta_mae", "ci_lower", "ci_upper")
_TOLERANCE = 1e-9
_CONTRAST_COLUMNS = (
    "target", "contrast", "description", "unit", "first_k", "last_k", "n", "estimate", "ci_lower", "ci_upper",
)
_OUTPUT = "posthoc-horizons"


def lead_frames(records: pd.DataFrame, lead_days: int) -> dict[str, pd.DataFrame]:
    """Fechas comunes por objetivo con la misma regla de ausentes que el protocolo."""
    return {
        target: dataset.complete_rows(
            dataset.build_from_records(records, target, lead_days=lead_days), lead_days
        )
        for target in _TARGETS
    }


def _dataset_sha256(frame: pd.DataFrame) -> str:
    # Mismo formato que dataset.main, para poder compararlo con el protocolo.
    with TemporaryDirectory(prefix="glea-") as directory:
        path = Path(directory) / "dataset.csv"
        textio.csv_crlf(frame, path)
        return post_metrics._sha256(path)


def evaluate_lead(frames: dict[str, pd.DataFrame], lead_days: int) -> dict:
    """Selecciona en validación, reajusta con entrenamiento y validación y evalúa el test."""
    features = dataset.m1_features(lead_days)
    persistence = {target: f"{target}_lag{lead_days}" for target in frames}
    metrics, selection, predictions, selected, fitted = [], [], [], {}, {}
    for target, frame in frames.items():
        train = frame.loc[frame["split"] == "train"]
        validation = frame.loc[frame["split"] == "validation"]
        test = frame.loc[frame["split"] == "test"]
        if test.empty:
            raise ValueError(f"No hay fechas de test para {target} con k = {lead_days}.")
        selection.append({"k": lead_days, **models._validation_row(
            target, "m0", "M0", {}, len(train), validation["target"], validation[persistence[target]],
        )})
        rows = pd.DataFrame({
            "k": lead_days, "target": target, "record_date": test.index.strftime("%Y-%m-%d"),
            "observed": test["target"].to_numpy(), "M0": test[persistence[target]].to_numpy(),
        })
        selected[target] = {}
        for family, label in evaluate._FAMILIES.items():
            _, candidates = models._select(target, family, "M1", train, validation, features)
            selection.extend({"k": lead_days, **row} for row in candidates)
            params = json.loads(next(row for row in candidates if row["selected"])["params"])
            model = models._fit(family, features, params, frame.loc[frame["split"] != "test"])
            selected[target][family] = params
            fitted[target, family] = model
            rows[f"{label}-M1"] = model.predict(test[features])

        observed = rows["observed"]
        errors = {model: (observed - rows[model]).abs().to_numpy() for model in _MODELS}
        baseline = mean_absolute_error(observed, rows["M0"])
        for model in _MODELS:
            mae = mean_absolute_error(observed, rows[model])
            delta = low = high = None
            if model != "M0":
                # ΔMAE = MAE(M1) − MAE(M0) con los errores emparejados por fecha.
                delta, low, high = evaluate.paired_bootstrap(errors["M0"], errors[model])
            metrics.append({
                "k": lead_days, "variable": target, "model": model, "n": len(rows),
                "mae": mae, "rmse": root_mean_squared_error(observed, rows[model]),
                "skill": 1 - mae / baseline, "delta_mae": delta, "ci_lower": low, "ci_upper": high,
            })
        predictions.append(rows)
    return {
        "metrics": metrics, "selection": selection, "predictions": pd.concat(predictions),
        "selected": selected, "fitted": fitted,
    }


def lead_contrasts(lead_predictions: pd.DataFrame, first: int = LEADS[0], last: int = LEADS[-1]) -> list[dict]:
    """Contrastes entre dos desfases con bootstrap pareado por fecha (mismos índices para k y modelos).

    Usa las fechas comunes a ambos desfases; en el test congelado son todas.
    """
    rows = []
    for target in _TARGETS:
        selected = {
            lead_days: lead_predictions.loc[
                (lead_predictions["k"] == lead_days) & (lead_predictions["target"] == target)
            ]
            for lead_days in (first, last)
        }
        common = set(selected[first]["record_date"]) & set(selected[last]["record_date"])
        if not common:
            raise ValueError(f"No hay fechas comunes de {target} entre k = {first} y k = {last}.")
        frames = {
            lead_days: rows_k.loc[rows_k["record_date"].isin(common)].sort_values("record_date").reset_index(drop=True)
            for lead_days, rows_k in selected.items()
        }
        errors = {
            (lead_days, model): (frame[model] - frame["observed"]).abs().to_numpy()
            for lead_days, frame in frames.items() for model in ("M0", "Ridge-M1")
        }
        indices = np.random.default_rng(config.SEED).integers(len(frames[first]), size=(config.B, len(frames[first])))
        point = {key: values.mean() for key, values in errors.items()}
        samples = {key: values[indices].mean(axis=1) for key, values in errors.items()}

        def skill_change(mae):
            return (1 - mae[last, "Ridge-M1"] / mae[last, "M0"]) - (1 - mae[first, "Ridge-M1"] / mae[first, "M0"])

        def gap_change(mae):
            return (mae[last, "M0"] - mae[first, "M0"]) - (mae[last, "Ridge-M1"] - mae[first, "Ridge-M1"])

        for contrast, description, statistic, unit in (
            ("skill_change", f"skill(k={last}) − skill(k={first})", skill_change, "proporción"),
            ("persistence_gap_change",
             f"[MAE_M0({last}) − MAE_M0({first})] − [MAE_Ridge({last}) − MAE_Ridge({first})]", gap_change, "°C"),
        ):
            low, high = np.percentile(statistic(samples), [2.5, 97.5])
            rows.append({
                "target": target, "contrast": contrast, "description": description, "unit": unit,
                "first_k": first, "last_k": last, "n": len(frames[first]),
                "estimate": float(statistic(point)), "ci_lower": float(low), "ci_upper": float(high),
            })
    return rows


def _check_frozen_dataset(frames: dict[str, pd.DataFrame], reports: Path) -> None:
    protocol = json.loads((reports / "protocol_frozen.json").read_text(encoding="utf-8"))
    for target, frame in frames.items():
        if _dataset_sha256(frame) != protocol["dataset_sha256"][target]:
            raise ValueError(f"Con k = 2, el dataset de {target} no coincide con el protocolo congelado.")


def _check_frozen_metrics(result: dict, reports: Path) -> None:
    """Con k = 2, exige los hiperparámetros y las métricas del test congelado."""
    protocol = json.loads((reports / "protocol_frozen.json").read_text(encoding="utf-8"))
    for target, families in result["selected"].items():
        for family, params in families.items():
            if params != protocol["selected"][target][family]["M1"]["params"]:
                raise ValueError(f"Con k = 2, la selección de {target}/{family} no coincide con el protocolo.")
    frozen = pd.read_csv(reports / "test_results.csv").dropna(subset=["model"])
    frozen = frozen.set_index(["target", "model"])
    for row in result["metrics"]:
        reference = frozen.loc[(row["variable"], row["model"])]
        for metric in ("n", "mae", "rmse"):
            if abs(row[metric] - reference[metric]) > _TOLERANCE:
                raise ValueError(
                    f"Con k = 2, {metric} de {row['variable']}/{row['model']} no reproduce el test congelado."
                )


def _number(value: float | None) -> str:
    return "—" if value is None else f"{value:.4f}"


def _render_markdown(results: dict[int, dict]) -> str:
    lines = [
        HEADER, "", "# Desfase entre los últimos datos y la fecha estimada", "",
        "k = D − L en días naturales, donde L es la última fecha con datos de entrada y D la "
        "fecha estimada. El experimento congelado corresponde a k = 2.", "",
        "- Hay un modelo directo por k: sus entradas son L, L−1, …, L−6 y estima D sin pasar "
        "por los días intermedios. No es recursivo.",
        "- M0(k) es el valor observado en D − k. Solo se evalúan M0 y M1, con Ridge y HGB.",
        "- Regla de ausentes del protocolo: una fecha requiere el objetivo y los retardos de "
        "tmin, tmax y precipitación, aunque M1 no use la precipitación. Para cada k y variable, "
        "todos los modelos se evalúan sobre las mismas fechas.",
        "- Particiones por fecha objetivo: entrenamiento 2010–2021, validación 2022–2023 y "
        "test 2024–2025. Selección en validación con la rejilla congelada; reajuste con "
        "entrenamiento y validación, y una única evaluación en test por k.",
        f"- Con k = 2 se reproducen el dataset, los hiperparámetros y las métricas del test "
        f"congelado (tolerancia {_TOLERANCE:g}).", "",
        "MAE y RMSE en °C. Habilidad = 1 − MAE / MAE(M0). ΔMAE = MAE(M1) − MAE(M0), con "
        f"IC del 95 % por bootstrap pareado por fecha ({config.B} remuestreos, semilla {config.SEED}).", "",
        "| k | Variable | Modelo | N | MAE | RMSE | Habilidad | ΔMAE | IC 95 % |",
        "| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for result in results.values():
        for row in result["metrics"]:
            interval = (
                "—" if row["ci_lower"] is None
                else f"[{_number(row['ci_lower'])}, {_number(row['ci_upper'])}]"
            )
            lines.append(
                f"| {row['k']} | {row['variable']} | {row['model']} | {row['n']} | "
                f"{_number(row['mae'])} | {_number(row['rmse'])} | {_number(row['skill'])} | "
                f"{_number(row['delta_mae'])} | {interval} |"
            )
    lines += [
        "", "## Hiperparámetros seleccionados en validación", "",
        "| k | Variable | Familia | Hiperparámetros |", "| ---: | --- | --- | --- |",
    ]
    for lead_days, result in results.items():
        for target, families in result["selected"].items():
            for family, params in families.items():
                lines.append(
                    f"| {lead_days} | {target} | {evaluate._FAMILIES[family]} | "
                    f"`{json.dumps(params, sort_keys=True)}` |"
                )
    return "\n".join(lines) + "\n"


def _write_reports(directory: Path, frames: dict[int, dict], results: dict[int, dict], reports: Path) -> None:
    def write_csv(name: str, rows, columns) -> None:
        textio.csv_crlf(pd.DataFrame(rows, columns=columns), directory / name, index=False)

    write_csv("horizons.csv", [row for result in results.values() for row in result["metrics"]], _COLUMNS)
    write_csv(
        "selection.csv", [row for result in results.values() for row in result["selection"]],
        ["k", *models._COLUMNS],
    )
    predictions = pd.concat(result["predictions"] for result in results.values())
    textio.csv_crlf(predictions, directory / "predictions.csv", index=False)
    write_csv("lead_contrasts.csv", lead_contrasts(predictions), _CONTRAST_COLUMNS)
    textio.write_crlf(directory / "horizons.md", _render_markdown(results))
    summary = {
        "header": HEADER,
        "training_run_id": config.RUN_ID,
        "protocol_sha256": post_metrics._sha256(reports / "protocol_frozen.json"),
        "lead_days": list(results),
        "bootstrap": {"B": config.B, "seed": config.SEED},
        "frozen_check": {"lead_days": _FROZEN_LEAD, "tolerance": _TOLERANCE},
        "dataset_sha256": {
            str(lead_days): {target: _dataset_sha256(frame) for target, frame in by_target.items()}
            for lead_days, by_target in frames.items()
        },
        "selected": {str(lead_days): result["selected"] for lead_days, result in results.items()},
    }
    textio.write_crlf(
        directory / "horizons.json", json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    )


def _publish(staged: Path, output: Path) -> bool:
    """Publica la primera vez; después solo comprueba que el resultado se reproduce."""
    if not output.exists():
        staged.rename(output)
        return True
    for path in staged.iterdir():
        existing = output / path.name
        if not existing.is_file() or existing.read_bytes() != path.read_bytes():
            raise ValueError(f"{_OUTPUT}/{path.name} no coincide con el resultado regenerado; no se sobrescribe.")
    return False


def _max_abs_diff(model, frame: pd.DataFrame, dates: list[str], reference: np.ndarray, lead_days: int) -> float:
    test = frame.loc[frame["split"] == "test"]
    if test.index.strftime("%Y-%m-%d").tolist() != dates:
        raise ValueError(f"Las fechas de test con k = {lead_days} no coinciden con predictions.csv.")
    maximum = float(np.max(np.abs(model.predict(test[dataset.m1_features(lead_days)]) - reference)))
    if not np.isfinite(maximum) or maximum > _TOLERANCE:
        raise ValueError(f"Un modelo con k = {lead_days} no reproduce predictions.csv: diferencia {maximum}.")
    return maximum


def _publish_models(frames: dict[int, dict], results: dict[int, dict], output: Path) -> bool:
    """Publica los modelos finales de k = 3, 4 y 5 en su propio manifiesto."""
    directory = config.ANALYSIS_ROOT / "models"
    original = json.loads((directory / final_models._MANIFEST).read_text(encoding="utf-8"))
    final_models._verified_models(directory, original)
    manifest_path = directory / final_models._POSTHOC_MANIFEST
    predictions = pd.read_csv(output / "predictions.csv")
    horizons_sha256 = post_metrics._sha256(output / "horizons.csv")

    def check(content: bytes, target: str, family: str, lead_days: int) -> float:
        rows = predictions.loc[(predictions["k"] == lead_days) & (predictions["target"] == target)]
        return _max_abs_diff(
            joblib.load(BytesIO(content)), frames[lead_days][target],
            rows["record_date"].tolist(), rows[f"{evaluate._FAMILIES[family]}-M1"].to_numpy(), lead_days,
        )

    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        verified = final_models._verified_lead_models(directory, manifest)
        if manifest["horizons_sha256"] != horizons_sha256:
            raise ValueError(f"{final_models._POSTHOC_MANIFEST} no corresponde a {_OUTPUT}/horizons.csv.")
        for key, content in verified.items():
            check(content, *key)
        final_models.verify_manifests()
        return False
    keys = final_models._LEAD_KEYS
    if any((directory / f"{final_models.lead_model_name(*key)}.joblib").exists() for key in keys):
        raise FileExistsError("Ya existe un modelo por desfase sin manifiesto; no se sobrescribirá.")

    entries = {}
    for target, family, lead_days in keys:
        name = final_models.lead_model_name(target, family, lead_days)
        path = directory / f"{name}.joblib"
        joblib.dump(results[lead_days]["fitted"][target, family], path)
        content = path.read_bytes()
        entries[name] = {
            "lead_days": lead_days,
            "params": results[lead_days]["selected"][target][family],
            "input_columns": dataset.m1_features(lead_days),
            "max_abs_diff": check(content, target, family, lead_days),
            "sha256": sha256(content).hexdigest(),
        }
    manifest = {
        "header": HEADER,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "training_run_id": config.RUN_ID,
        "protocol_sha256": post_metrics._sha256(config.REPORTS_DIR / "protocol_frozen.json"),
        "horizons_sha256": horizons_sha256,
        "versions": {
            "python": platform.python_version(),
            **{name: version(name) for name in ("numpy", "pandas", "scikit-learn", "joblib")},
        },
        "models": entries,
    }
    textio.write_crlf(
        manifest_path, json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n", mode="x"
    )
    final_models.verify_manifests()
    return True


def main() -> None:
    """Evalúa k = 2, 3, 4 y 5, comprueba k = 2 y publica informes y modelos finales."""
    reports = config.REPORTS_DIR
    records = db.load_records(config.RUN_ID)
    frames = {lead_days: lead_frames(records, lead_days) for lead_days in LEADS}
    _check_frozen_dataset(frames[_FROZEN_LEAD], reports)
    results = {lead_days: evaluate_lead(frames[lead_days], lead_days) for lead_days in LEADS}
    _check_frozen_metrics(results[_FROZEN_LEAD], reports)

    output = reports / _OUTPUT
    with TemporaryDirectory(prefix=".posthoc-", dir=reports) as directory:
        staged = Path(directory) / _OUTPUT
        staged.mkdir()
        _write_reports(staged, frames, results, reports)
        published = _publish(staged, output)
    added = _publish_models(frames, results, output)
    print(f"Informes en {_OUTPUT}/: {'publicados' if published else 'reproducidos sin cambios'}.")
    status = f"publicados en {final_models._POSTHOC_MANIFEST}" if added else "verificados sin cambios"
    print(f"Modelos por desfase: {status}.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(str(error)) from error
