"""Política de fin de línea: CRLF en los ficheros de texto con hash registrado y LF en los registros.

En el CI (Linux), estas pruebas solo pasan si el checkout aplica .gitattributes.
"""

import json
import os
from hashlib import sha256

import pandas as pd
import pytest

from glea import config, dataset, textio


ANALYSIS = config.ANALYSIS_ROOT
REPORTS = ANALYSIS / "reports"
MODELS = ANALYSIS / "models"
CRLF_FILES = (
    "reports/dataset_tmin.csv", "reports/dataset_tmax.csv", "reports/protocol_frozen.json",
    "reports/test_predictions.csv", "models/models_manifest.json", "models/models_manifest_posthoc.json",
    *(f"reports/posthoc-horizons/{name}" for name in (
        "horizons.csv", "horizons.md", "horizons.json", "selection.csv", "predictions.csv", "lead_contrasts.csv",
    )),
    *(f"reports/figures/story/F{n}.svg" for n in range(1, 8)),
)


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def registered_hashes() -> list[tuple[str, str, str]]:
    """(fichero, hash registrado, dónde se registra) para cada SHA-256 registrado."""
    rows = []
    protocol = _json(REPORTS / "protocol_frozen.json")
    for target, digest in protocol["dataset_sha256"].items():
        rows.append((f"reports/dataset_{target}.csv", digest, "protocol_frozen.json"))
    for manifest_name in ("models_manifest.json", "models_manifest_posthoc.json"):
        manifest = _json(MODELS / manifest_name)
        rows.append(("reports/protocol_frozen.json", manifest["protocol_sha256"], manifest_name))
        for target, digest in manifest.get("dataset_sha256", {}).items():
            rows.append((f"reports/dataset_{target}.csv", digest, manifest_name))
        if "horizons_sha256" in manifest:
            rows.append(("reports/posthoc-horizons/horizons.csv", manifest["horizons_sha256"], manifest_name))
        for name, entry in manifest["models"].items():
            rows.append((f"models/{name}.joblib", entry["sha256"], manifest_name))
    post = _json(REPORTS / "post_metrics.json")
    rows.append(("reports/test_predictions.csv", post["test_predictions_sha256"], "post_metrics.json"))
    for target, digest in post["dataset_sha256"].items():
        rows.append((f"reports/dataset_{target}.csv", digest, "post_metrics.json"))
    with (REPORTS / "estimates" / "estimates.jsonl").open(encoding="utf-8") as file:
        for number, line in enumerate(file, start=1):
            entry = json.loads(line)
            # Las emisiones anteriores a 1.2.0 no registran el fichero: usaron el manifiesto original.
            rows.append((entry.get("models_manifest_file", "models/models_manifest.json"),
                         entry["models_manifest_sha256"], f"estimates.jsonl:{number}"))
    for figure in _json(REPORTS / "figures" / "story" / "index.json")["figures"]:
        for kind, name in figure["files"].items():
            rows.append((f"reports/figures/story/{name}", figure["sha256"][kind], "index.json"))
    return rows


@pytest.mark.parametrize("path, digest, source", registered_hashes())
def test_registered_hash_matches_the_checked_out_file(path, digest, source):
    assert sha256((ANALYSIS / path).read_bytes()).hexdigest() == digest, f"{path} (registrado en {source})"


@pytest.mark.parametrize("path", CRLF_FILES)
def test_hashed_text_files_use_crlf(path):
    assert textio.only_crlf((ANALYSIS / path).read_bytes()), path


@pytest.mark.skipif(not os.environ.get("CI"), reason="El checkout local anterior a .gitattributes usa CRLF.")
def test_append_only_logs_use_lf():
    for path in (REPORTS / "estimates").glob("*.jsonl"):
        assert b"\r" not in path.read_bytes(), path.name


def test_crlf_helpers_ignore_the_platform_line_separator(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "linesep", "\n")
    textio.write_crlf(tmp_path / "a.json", "{\n}\n")
    textio.csv_crlf(pd.DataFrame({"x": [1, 2]}), tmp_path / "a.csv", index=False)

    assert (tmp_path / "a.json").read_bytes() == b"{\r\n}\r\n"
    assert (tmp_path / "a.csv").read_bytes() == b"x\r\n1\r\n2\r\n"
    assert textio.to_crlf(b"a\nb\r\nc\n") == b"a\r\nb\r\nc\r\n"


def test_dataset_main_writes_crlf_on_a_lf_platform(tmp_path, monkeypatch):
    dates = pd.date_range("2010-01-01", "2010-01-12")
    records = pd.DataFrame({
        "record_date": [day.date() for day in dates],
        "payload": [{variable: "1,0" for variable in ("tmin", "tmax", "prec")} for _ in dates],
    })
    monkeypatch.setattr(os, "linesep", "\n")
    monkeypatch.setattr(config, "CALENDAR_END", dates[-1].date())
    monkeypatch.setattr(dataset.db, "load_records", lambda run_id: records)

    dataset.main(tmp_path)
    for target in ("tmin", "tmax"):
        content = (tmp_path / f"dataset_{target}.csv").read_bytes()
        assert b"\r\n" in content and textio.only_crlf(content)
