import json
from hashlib import sha256

import pytest

import run_all
from glea import audit, config, dataset, evaluate, export_viewer, final_models, horizons, models, plots, post_metrics, story


@pytest.mark.parametrize("matches", [True, False])
def test_frozen_protocol(tmp_path, monkeypatch, matches):
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setattr(config, "REPORTS_DIR", reports)
    csv_names = ["dataset_tmin.csv", "dataset_tmax.csv"]
    protected = ["test_results.csv", "test_results.md", "test_predictions.csv",
                 "validation.csv", "selected.json", *csv_names]
    for name in protected:
        (reports / name).write_bytes(name.encode())
    protocol = {"dataset_sha256": {
        target: sha256((reports / f"dataset_{target}.csv").read_bytes()).hexdigest()
        for target in ("tmin", "tmax")
    }}
    (reports / "protocol_frozen.json").write_text(json.dumps(protocol), encoding="utf-8")
    refresh = ("audit.md", "audit.json", "dataset_summary.json")
    for name in refresh:
        (reports / name).write_bytes(b"anterior")

    def snapshot(names):
        return {name: ((reports / name).read_bytes(), (reports / name).stat().st_mtime_ns)
                for name in names}

    protected_before = snapshot([*protected, "protocol_frozen.json"])
    refresh_before = snapshot(refresh)
    temporary_paths = []
    figure_steps = []

    def fake_audit(output_dir):
        temporary_paths.append(output_dir)
        for name in refresh[:2]:
            (output_dir / name).write_bytes(b"nuevo")

    def fake_dataset(output_dir):
        temporary_paths.append(output_dir)
        (output_dir / refresh[2]).write_bytes(b"nuevo")
        for name in csv_names:
            data = name.encode() if matches or name == csv_names[1] else b"distinto"
            (output_dir / name).write_bytes(data)

    def forbidden():
        pytest.fail("No se debe seleccionar, congelar ni volver a evaluar el test")

    monkeypatch.setattr(audit, "run_audit", fake_audit)
    monkeypatch.setattr(dataset, "main", fake_dataset)
    monkeypatch.setattr(models, "main", forbidden)
    monkeypatch.setattr(evaluate, "freeze", forbidden)
    monkeypatch.setattr(evaluate, "evaluate", forbidden)
    monkeypatch.setattr(plots, "main", lambda: figure_steps.append("plots"))
    monkeypatch.setattr(post_metrics, "main", lambda: figure_steps.append("post_metrics"))
    monkeypatch.setattr(export_viewer, "main", lambda: figure_steps.append("export_viewer"))
    monkeypatch.setattr(horizons, "main", lambda: figure_steps.append("posthoc_horizons"))
    monkeypatch.setattr(final_models, "verify_manifests", lambda: figure_steps.append("manifests"))
    monkeypatch.setattr(story, "main", lambda: figure_steps.append("story"))

    assert run_all.main() == (0 if matches else 1)
    assert len(temporary_paths) == 2
    assert temporary_paths[0] == temporary_paths[1] != reports
    assert not temporary_paths[0].exists()
    assert snapshot(protected_before) == protected_before
    log = (reports / "run_log.txt").read_text(encoding="utf-8")
    for target, digest in protocol["dataset_sha256"].items():
        assert target in log and digest in log
    if matches:
        assert "reproducible: sí" in log
        assert figure_steps == ["plots", "post_metrics", "export_viewer", "posthoc_horizons", "manifests", "story"]
        assert log.index("plots: correcto") < log.index("post_metrics: inicio")
        assert log.index("post_metrics: correcto") < log.index("export_viewer: inicio")
        assert log.index("export_viewer: correcto") < log.index("posthoc_horizons: inicio")
        assert log.index("posthoc_horizons: correcto") < log.index("manifiestos de modelos: inicio")
        assert log.index("manifiestos de modelos: correcto") < log.index("figuras narrativas: inicio")
        assert "figuras narrativas: correcto" in log
        assert all((reports / name).read_bytes() == b"nuevo" for name in refresh)
        assert all(f"{step}: omitido" in log for step in ("selección", "freeze", "test"))
    else:
        assert "reproducible: no" in log
        assert sha256(b"distinto").hexdigest() in log
        assert not figure_steps
        assert snapshot(refresh) == refresh_before
    assert {path.name for path in reports.iterdir()} == {
        *protected_before, *refresh, "run_log.txt",
    }


@pytest.mark.parametrize("creates_protocol", [False, True])
def test_unfrozen_protocol_orders_steps(tmp_path, monkeypatch, creates_protocol):
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)
    steps = [
        (audit, "run_audit"), (dataset, "main"), (models, "main"),
        (evaluate, "freeze"), (evaluate, "evaluate"), (plots, "main"),
    ]
    called = []

    def fake_freeze():
        called.append((evaluate, "freeze"))
        if creates_protocol:
            (tmp_path / "protocol_frozen.json").write_text("{}", encoding="utf-8")

    for module, name in steps:
        monkeypatch.setattr(module, name, lambda step=(module, name): called.append(step))
    monkeypatch.setattr(evaluate, "freeze", fake_freeze)
    monkeypatch.setattr(post_metrics, "main", lambda: called.append((post_metrics, "main")))
    monkeypatch.setattr(export_viewer, "main", lambda: called.append((export_viewer, "main")))
    monkeypatch.setattr(horizons, "main", lambda: called.append((horizons, "main")))
    monkeypatch.setattr(final_models, "verify_manifests", lambda: called.append((final_models, "verify")))
    monkeypatch.setattr(story, "main", lambda: called.append((story, "main")))
    assert run_all.main() == 0
    assert called == steps + (
        [(post_metrics, "main"), (export_viewer, "main"), (horizons, "main"), (final_models, "verify"),
         (story, "main")]
        if creates_protocol else []
    )


def test_missing_protocol_does_not_overwrite_existing_test(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)
    test_results = tmp_path / "test_results.csv"
    test_results.write_bytes(b"resultado anterior")

    def forbidden(*args):
        pytest.fail("No se debe iniciar el análisis si el resultado ya existe")

    monkeypatch.setattr(audit, "run_audit", forbidden)
    assert run_all.main() == 1
    assert test_results.read_bytes() == b"resultado anterior"


def test_step_error_does_not_log_external_message(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)

    def failed_audit():
        raise RuntimeError("detalle confidencial simulado")

    monkeypatch.setattr(audit, "run_audit", failed_audit)
    assert run_all.main() == 1
    log = (tmp_path / "run_log.txt").read_text(encoding="utf-8")
    assert "audit: error" in log
    assert "RuntimeError" in log
    assert "detalle confidencial simulado" not in log
