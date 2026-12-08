"""Ejecuta el análisis o comprueba su reproducibilidad sin repetir el test."""

import json
from datetime import datetime, timezone
from hashlib import file_digest
from pathlib import Path
from re import fullmatch
from shutil import copyfile
from tempfile import TemporaryDirectory

from glea import audit, config, dataset, export_viewer, final_models, horizons, plots, post_metrics, story


_DATASETS = {target: f"dataset_{target}.csv" for target in ("tmin", "tmax")}
_REFRESHABLE = ("audit.md", "audit.json", "dataset_summary.json")


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def main() -> int:
    """Registra inicio y resultado de cada paso sin volcar errores internos."""
    reports = config.REPORTS_DIR
    reports.mkdir(parents=True, exist_ok=True)
    protocol = reports / "protocol_frozen.json"

    with (reports / "run_log.txt").open("w", encoding="utf-8") as log_file:
        def log(message: str) -> None:
            log_file.write(f"{datetime.now(timezone.utc).isoformat()} {message}\n")
            log_file.flush()

        def step(name, action, *args):
            log(f"{name}: inicio")
            try:
                result = action(*args)
            except Exception:
                log(f"{name}: error")
                raise
            log(f"{name}: correcto")
            return result

        def compare(output_dir: Path) -> bool:
            expected = json.loads(protocol.read_text(encoding="utf-8"))["dataset_sha256"]
            if not all(fullmatch("[0-9a-f]{64}", expected[target]) for target in _DATASETS):
                raise ValueError("El protocolo no contiene hashes SHA-256 válidos.")
            actual = {target: _sha256(output_dir / name) for target, name in _DATASETS.items()}
            for target, name in _DATASETS.items():
                log(f"{name} SHA-256 congelado={expected[target]} regenerado={actual[target]}")
            matches = all(actual[target] == expected[target] for target in _DATASETS)
            log(f"reproducible: {'sí' if matches else 'no'}")
            return matches

        def refresh(output_dir: Path) -> None:
            for name in _REFRESHABLE:
                copyfile(output_dir / name, reports / name)

        try:
            if protocol.exists():
                with TemporaryDirectory(prefix="glea-") as directory:
                    output_dir = Path(directory)
                    step("audit", audit.run_audit, output_dir)
                    step("dataset", dataset.main, output_dir)
                    if not step("comparación de hashes", compare, output_dir):
                        log("error: el dataset regenerado no coincide con el protocolo")
                        return 1
                    step("copia de informes", refresh, output_dir)
                for name in ("selección", "freeze", "test"):
                    log(f"{name}: omitido (protocolo ya congelado)")
            else:
                if any(reports.glob("test_*")) or any(
                    (reports / name).exists() for name in (*_DATASETS.values(), "validation.csv", "selected.json")
                ):
                    log("error: hay salidas protegidas sin protocolo congelado; no se sobrescriben")
                    return 1
                from glea import evaluate, models

                step("audit", audit.run_audit)
                step("dataset", dataset.main)
                step("selección", models.main)
                step("freeze", evaluate.freeze)
                step("test", evaluate.evaluate)
            step("plots", plots.main)
            if protocol.exists():
                step("post_metrics", post_metrics.main)
                step("export_viewer", export_viewer.main)
                step("posthoc_horizons", horizons.main)
                step("manifiestos de modelos", final_models.verify_manifests)
                # Las figuras narrativas son regenerables: sus hashes solo se registran en index.json.
                step("figuras narrativas", story.main)
        except Exception as error:
            # Los mensajes de bibliotecas externas pueden incluir datos de conexión.
            log(f"error: {type(error).__name__}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
