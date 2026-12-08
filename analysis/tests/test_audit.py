import json
from datetime import date

import pandas as pd
import pytest

from glea import audit, config


def records(dates, payloads):
    return pd.DataFrame({"record_date": dates, "payload": payloads})


def compute(rows):
    return audit.calculate_audit(
        rows, {"chunks_planned": 1, "chunks_obtained": 1}, len(rows)
    )


def test_categories_use_all_records_and_keep_special_dates():
    day = date(2010, 1, 1)
    rows = records(
        [day] * 6 + [None],
        [{"prec": value} for value in ("1,5", "3", "Acum", "Ip", "Varias", "texto")] + [{}],
    )

    result = compute(rows)
    variables = result["variables"]
    rain = variables["prec"]
    assert set(variables) == {"tmin", "tmax", "tmed", "prec", "hrMedia"}
    for category, count in zip(
        ("numeric", "missing", "Acum", "Ip", "Varias", "other"), (2, 1, 1, 1, 1, 1)
    ):
        assert rain["categories"][category] == {
            "n": count, "N": 7, "percent": pytest.approx(count / 7 * 100)
        }
    assert (rain["min"], rain["max"]) == (1.5, 3.0)
    assert rain["special_dates"] == {
        "missing": [None],
        **{category: [day.isoformat()] for category in ("Acum", "Ip", "Varias", "other")},
    }
    assert variables["hrMedia"]["min"] is None
    assert variables["hrMedia"]["max"] is None
    assert "`prec`: valores ausentes (1); códigos u otros textos no numéricos (4)." in result["limitations"]


def test_calendar_keeps_missing_duplicate_and_null_dates(monkeypatch):
    monkeypatch.setattr(config, "AUDIT_END_EXCLUSIVE", date(2010, 1, 4))
    rows = records(
        pd.to_datetime(["2010-01-03", "2010-01-01", "2010-01-01", None]),
        [{}, {}, {}, {}],
    )
    calendar = compute(rows)["calendar"]
    assert calendar["observed_start"] == "2010-01-01"
    assert calendar["observed_end"] == "2010-01-03"
    assert calendar["expected_days"] == 3
    assert calendar["missing_dates"] == ["2010-01-02"]
    assert calendar["duplicate_dates"] == ["2010-01-01"]
    assert calendar["null_record_dates"] == 1


def test_physical_checks_use_strict_limits_and_only_numeric_values():
    rows = records(
        [date(2010, 1, day) for day in range(1, 5)],
        [
            {"tmin": "2", "tmax": "1", "prec": "-0,1"},
            {"tmin": "-15,1", "tmax": "50,1", "prec": "Ip"},
            {"tmin": "-15", "tmax": "50", "prec": "0"},
            {"tmin": "3", "tmax": "3"},
        ],
    )
    physical = compute(rows)["physical_checks"]
    assert physical["tmin_gt_tmax_dates"] == ["2010-01-01"]
    assert physical["out_of_range"] == {
        "tmin": [{"date": "2010-01-02", "value": -15.1}],
        "tmax": [{"date": "2010-01-02", "value": 50.1}],
        "prec": [{"date": "2010-01-01", "value": -0.1}],
    }


@pytest.mark.parametrize("db_rows,match", [(3, True), (2, False)])
def test_run_audit_recounts_originals_and_writes_both_reports(tmp_path, monkeypatch, db_rows, match):
    raw_root = tmp_path / "data" / "raw"
    run_dir = raw_root / "7211B" / config.RUN_ID
    run_dir.mkdir(parents=True)
    files = []
    for name, count in (("first.json", 1), ("second.json", 2)):
        original = run_dir / name
        original.write_bytes(json.dumps([{"text": "Húmedo €"}] * count, ensure_ascii=False).encode("iso-8859-15"))
        files.append({
            "relative_path": original.relative_to(raw_root).as_posix(),
            "content_type": "text/plain;charset=ISO-8859-15",
        })
    manifest_path = run_dir / "manifest.json"
    marker = "METADATO_SINTETICO_NO_PUBLICABLE"
    manifest_path.write_text(json.dumps({
        "run_id": config.RUN_ID, "chunks_planned": 3, "chunks_obtained": 2,
        "files": files, "extra_metadata": marker,
    }), encoding="utf-8")
    reports = tmp_path / "reports"
    monkeypatch.setattr(config, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(config, "MANIFEST_PATH", manifest_path)
    monkeypatch.setattr(config, "REPORTS_DIR", reports)
    monkeypatch.setattr(config, "AUDIT_END_EXCLUSIVE", date(2010, 1, 3))

    def load_records(run_id):
        assert run_id == config.RUN_ID
        return records([date(2010, 1, 1)] * db_rows, [{"prec": marker}] * db_rows)

    monkeypatch.setattr(audit.db, "load_records", load_records)

    result = audit.run_audit()
    assert result["source"] == {
        "run_id": config.RUN_ID,
        "db_records": db_rows,
        "original_records": 3,
        "counts_match": match,
        "chunks_planned": 3,
        "chunks_obtained": 2,
    }
    json_report = (reports / "audit.json").read_text(encoding="utf-8")
    markdown = (reports / "audit.md").read_text(encoding="utf-8")
    assert json.loads(json_report) == result
    assert marker not in json_report
    assert marker not in markdown
    assert f"{db_rows} / {db_rows} (100.00 %)" in markdown
    assert "2010-01-02" in markdown
    assert any("difiere" in text for text in result["limitations"]) == (not match)
    for limitation in result["limitations"]:
        assert limitation in markdown


def test_original_path_must_stay_inside_raw(tmp_path):
    raw_root = tmp_path / "raw"
    raw_root.mkdir()
    (tmp_path / "external.json").write_bytes(b"[]")
    with pytest.raises(ValueError):
        audit.count_original_records(
            {"files": [{"relative_path": "../external.json"}]}, raw_root
        )
