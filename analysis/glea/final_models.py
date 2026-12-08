"""Reproduce las predicciones congeladas y guarda los modelos finales sin acceder a la BD."""

import csv
import json
import platform
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
from sklearn.pipeline import Pipeline

from . import config, evaluate, models, post_metrics


_MANIFEST = "models_manifest.json"
_TOLERANCE = 1e-9
_MODEL_KEYS = tuple(product(evaluate._TARGETS, evaluate._FAMILIES, models._FEATURES))


def _verified_models(directory: Path, manifest: dict) -> dict[tuple[str, str, str], bytes]:
    entries = manifest["models"]
    if set(entries) != {"-".join(key) for key in _MODEL_KEYS}:
        raise ValueError(f"{_MANIFEST} no contiene los ocho modelos esperados.")

    verified = {}
    for key in _MODEL_KEYS:
        name = "-".join(key)
        path = directory / f"{name}.joblib"
        content = path.read_bytes()
        if sha256(content).hexdigest() != entries[name]["sha256"]:
            raise ValueError(f"El SHA-256 de {path.name} no coincide con {_MANIFEST}.")
        verified[key] = content
    return verified


def load_final_models() -> dict[tuple[str, str, str], Pipeline]:
    """Carga los modelos locales verificados, por (objetivo, familia, configuración)."""
    directory = config.ANALYSIS_ROOT / "models"
    manifest = json.loads((directory / _MANIFEST).read_text(encoding="utf-8"))
    verified = _verified_models(directory, manifest)
    # Deserializa exactamente los bytes verificados, sin volver a abrir los ficheros.
    return {key: joblib.load(BytesIO(content)) for key, content in verified.items()}


def _prediction_rows(path: Path) -> dict[str, dict[str, dict[str, str]]]:
    expected = {target: {} for target in evaluate._TARGETS}
    with path.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            target, day = row["target"], row["record_date"]
            if target not in expected or day in expected[target]:
                raise ValueError(f"Objetivo inesperado o fecha repetida en {path.name}: {target}/{day}.")
            expected[target][day] = row
    return expected


def main() -> None:
    """Comprueba el protocolo, reproduce el test y publica el conjunto completo."""
    reports = config.REPORTS_DIR
    predictions_path = reports / "test_predictions.csv"
    hashes = post_metrics._check_inputs(predictions_path)
    protocol_path = reports / "protocol_frozen.json"
    provenance = {
        "training_run_id": config.RUN_ID,
        "protocol_sha256": post_metrics._sha256(protocol_path),
        "dataset_sha256": hashes["dataset_sha256"],
    }

    output = config.ANALYSIS_ROOT / "models"
    if output.exists():
        manifest = json.loads((output / _MANIFEST).read_text(encoding="utf-8"))
        if any(manifest.get(key) != value for key, value in provenance.items()):
            raise ValueError(f"{_MANIFEST} no corresponde al protocolo congelado.")
        _verified_models(output, manifest)
        print("Se reutilizan los ocho modelos finales verificados.")
        return

    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    expected = _prediction_rows(predictions_path)
    frames = {target: evaluate._load_test(target) for target in evaluate._TARGETS}
    for target, frame in frames.items():
        dates = frame["record_date"]
        if not dates.is_unique or set(dates) != set(expected[target]):
            raise ValueError(f"Las fechas de {target} no coinciden con {predictions_path.name}.")

    fitted, entries = {}, {}
    for target, family, configuration in _MODEL_KEYS:
        name = f"{target}-{family}-{configuration}"
        frame = frames[target]
        columns = models._FEATURES[configuration]
        params = protocol["selected"][target][family][configuration]["params"]
        model = models.refit(target, family, configuration, params)
        label = f"{evaluate._FAMILIES[family]}-{configuration}"
        reference = [float(expected[target][day][label]) for day in frame["record_date"]]
        differences = np.abs(model.predict(frame[columns]) - reference)
        maximum = float(differences.max())
        if not np.isfinite(maximum) or maximum > _TOLERANCE:
            raise ValueError(f"{name} no reproduce {predictions_path.name}: diferencia máxima {maximum}.")
        fitted[name] = model
        entries[name] = {"params": params, "input_columns": columns, "max_abs_diff": maximum}

    manifest = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        **provenance,
        "versions": {
            "python": platform.python_version(),
            **{name: version(name) for name in ("numpy", "pandas", "scikit-learn", "joblib")},
        },
        "models": entries,
    }
    with TemporaryDirectory(prefix=".models-", dir=output.parent) as temp:
        staged = Path(temp)
        for name, model in fitted.items():
            path = staged / f"{name}.joblib"
            joblib.dump(model, path)
            entries[name]["sha256"] = post_metrics._sha256(path)
        (staged / _MANIFEST).write_text(
            json.dumps(manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        if output.exists():
            raise FileExistsError("Ya existe el directorio models; no se sobrescribirá.")
        staged.rename(output)

    print("Ocho modelos finales publicados en models/. Diferencia máxima por modelo (°C):")
    for name, entry in entries.items():
        print(f"{name}: {entry['max_abs_diff']:.16g}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error
