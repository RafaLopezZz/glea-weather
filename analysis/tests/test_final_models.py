import csv
import json
from datetime import date, timedelta
from hashlib import sha256

import numpy as np
import pytest

from glea import config, dataset, evaluate, final_models, textio


@pytest.fixture(scope="module")
def frozen_reports(tmp_path_factory):
    reports = tmp_path_factory.mktemp("frozen-reports")
    selected = {
        target: {
            "ridge": {"M1": {"params": {"alpha": 1}}, "M2": {"params": {"alpha": 10}}},
            "hgb": {"M1": {"params": {"max_iter": 2}}, "M2": {"params": {"max_iter": 3}}},
        }
        for target in ("tmin", "tmax")
    }
    (reports / "selected.json").write_text(json.dumps(selected), encoding="utf-8")
    fields = ["record_date", "split", *dataset.M2_FEATURES, "target"]
    for offset, target in enumerate(selected):
        with (reports / f"dataset_{target}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            for index in range(84):
                split, start_year = (
                    ("train", 2010) if index < 60 else
                    ("validation", 2022) if index < 80 else ("test", 2024)
                )
                writer.writerow({
                    "record_date": date(start_year, 1, 1) + timedelta(days=index),
                    "split": split,
                    **{name: index + column for column, name in enumerate(dataset.M2_FEATURES)},
                    "target": index / 4 + offset,
                })
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(config, "REPORTS_DIR", reports)
        evaluate.freeze()
        evaluate.evaluate()
    return {path.name: path.read_bytes() for path in reports.iterdir()}


@pytest.fixture
def reports(tmp_path, monkeypatch, frozen_reports):
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setattr(config, "ANALYSIS_ROOT", tmp_path)
    monkeypatch.setattr(config, "REPORTS_DIR", reports)
    for name, content in frozen_reports.items():
        (reports / name).write_bytes(content)
    return reports


def test_reproduces_test_by_target_and_date_and_keeps_frozen_inputs(reports, tmp_path):
    selected = reports / "selected.json"
    selected.write_text("{}", encoding="utf-8")
    predictions = reports / "test_predictions.csv"
    header, *rows = predictions.read_text(encoding="utf-8").splitlines()
    # CRLF on every platform, as the real file: the test checks below that it stays unchanged and CRLF.
    textio.write_crlf(predictions, "\n".join([header, *reversed(rows)]) + "\n")
    before = {path.name: sha256(path.read_bytes()).hexdigest() for path in reports.iterdir()}

    final_models.main()

    output = tmp_path / "models"
    manifest = json.loads((output / "models_manifest.json").read_text(encoding="utf-8"))
    assert manifest["created_at_utc"].endswith("+00:00")
    assert manifest["training_run_id"] == config.RUN_ID
    assert set(manifest["versions"]) == {"python", "numpy", "pandas", "scikit-learn", "joblib"}
    assert manifest["protocol_sha256"] == before["protocol_frozen.json"]
    assert manifest["dataset_sha256"] == {
        target: before[f"dataset_{target}.csv"] for target in ("tmin", "tmax")
    }
    assert len(manifest["models"]) == 8
    for path in (output / "models_manifest.json", reports / "protocol_frozen.json", reports / "test_predictions.csv"):
        assert textio.only_crlf(path.read_bytes()), path.name
    assert {path.name: sha256(path.read_bytes()).hexdigest() for path in reports.iterdir()} == before

    loaded = final_models.load_final_models()
    assert len(loaded) == 8
    with predictions.open(encoding="utf-8", newline="") as file:
        expected = {(row["target"], row["record_date"]): row for row in csv.DictReader(file)}
    for (target, family, configuration), model in loaded.items():
        name = f"{target}-{family}-{configuration}"
        entry = manifest["models"][name]
        assert entry["sha256"] == sha256((output / f"{name}.joblib").read_bytes()).hexdigest()
        assert entry["input_columns"] == list(model.feature_names_in_)
        assert entry["max_abs_diff"] <= 1e-9
        assert entry["params"] == json.loads((reports / "protocol_frozen.json").read_text())[
            "selected"
        ][target][family][configuration]["params"]
        frame = evaluate._load_test(target)
        label = f"{evaluate._FAMILIES[family]}-{configuration}"
        np.testing.assert_allclose(
            model.predict(frame[entry["input_columns"]]),
            [float(expected[target, day][label]) for day in frame["record_date"]],
            rtol=0, atol=1e-9,
        )


@pytest.mark.parametrize("value", ["9999", "NaN"])
def test_changed_prediction_prevents_publication(reports, tmp_path, value):
    predictions = reports / "test_predictions.csv"
    with predictions.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    rows[-1]["HGB-M2"] = value
    with predictions.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ValueError, match="tmax-hgb-M2.*test_predictions.csv"):
        final_models.main()

    assert list(tmp_path.iterdir()) == [reports]


def test_missing_prediction_date_prevents_publication(reports, tmp_path):
    predictions = reports / "test_predictions.csv"
    lines = predictions.read_text(encoding="utf-8").splitlines()
    predictions.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="fechas de tmax.*test_predictions.csv"):
        final_models.main()

    assert list(tmp_path.iterdir()) == [reports]


def test_failed_serialization_does_not_publish_partial_models(reports, tmp_path, monkeypatch):
    dump = final_models.joblib.dump

    def fail_on_second_model(model, path):
        if path.name == "tmin-ridge-M2.joblib":
            raise OSError("fallo simulado al guardar")
        return dump(model, path)

    monkeypatch.setattr(final_models.joblib, "dump", fail_on_second_model)
    with pytest.raises(OSError, match="fallo simulado"):
        final_models.main()

    assert list(tmp_path.iterdir()) == [reports]


def test_checks_dataset_hashes_before_refit(reports, tmp_path, monkeypatch):
    (reports / "dataset_tmax.csv").write_text("alterado", encoding="utf-8")
    monkeypatch.setattr(final_models.models, "refit", lambda *_: pytest.fail("Reajuste prematuro"))

    with pytest.raises(ValueError, match="SHA-256.*dataset_tmax.csv"):
        final_models.main()

    assert list(tmp_path.iterdir()) == [reports]


def test_reuses_models_without_writing_or_refitting(reports, tmp_path, monkeypatch, capsys):
    final_models.main()
    capsys.readouterr()
    output = tmp_path / "models"
    before = {path.name: (path.stat().st_mtime_ns, path.read_bytes()) for path in output.iterdir()}
    monkeypatch.setattr(final_models.models, "refit", lambda *_: pytest.fail("Reajuste innecesario"))

    final_models.main()

    assert "reutilizan" in capsys.readouterr().out
    assert {path.name: (path.stat().st_mtime_ns, path.read_bytes()) for path in output.iterdir()} == before


def test_altered_model_is_neither_loaded_nor_overwritten(reports, tmp_path, monkeypatch):
    final_models.main()
    output = tmp_path / "models"
    altered = output / "tmax-hgb-M2.joblib"
    altered.write_bytes(b"alterado")
    before = {path.name: path.read_bytes() for path in output.iterdir()}
    monkeypatch.setattr(final_models.joblib, "load", lambda *_: pytest.fail("Carga prematura"))
    monkeypatch.setattr(final_models.models, "refit", lambda *_: pytest.fail("Reajuste inesperado"))

    for entrypoint in (final_models.main, final_models.load_final_models):
        with pytest.raises(ValueError, match="SHA-256.*tmax-hgb-M2.joblib"):
            entrypoint()

    assert {path.name: path.read_bytes() for path in output.iterdir()} == before
