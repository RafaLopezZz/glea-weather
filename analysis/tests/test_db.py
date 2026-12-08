import logging
import traceback
from datetime import date
from unittest.mock import MagicMock

import pytest

from glea import db


def test_rejects_test_database_before_connecting(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setenv("GLEA_DB_NAME", "alternate_test")
    connect = MagicMock()
    monkeypatch.setattr(db.psycopg, "connect", connect)

    with pytest.raises(ValueError, match="_test"):
        db.load_records("example-run")
    connect.assert_not_called()


@pytest.fixture
def fake_connection(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        'SPRING_DATASOURCE_URL="jdbc:postgresql://db.invalid:5544/ignored_test"\n'
        "SPRING_DATASOURCE_USERNAME=file-user\n"
        "SPRING_DATASOURCE_PASSWORD=file-placeholder\n"
        "GLEA_DB_NAME=also_ignored_test\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(db, "ENV_FILE", env_file)
    monkeypatch.delenv("SPRING_DATASOURCE_URL", raising=False)
    monkeypatch.setenv("SPRING_DATASOURCE_USERNAME", "process-user")
    monkeypatch.delenv("SPRING_DATASOURCE_PASSWORD", raising=False)
    monkeypatch.delenv("GLEA_DB_NAME", raising=False)
    connect = MagicMock()
    monkeypatch.setattr(db.psycopg, "connect", connect)
    return connect


def test_loads_records_with_a_parameterized_read_only_query(fake_connection):
    conn = fake_connection.return_value.__enter__.return_value
    cursor = conn.cursor.return_value.__enter__.return_value
    row = (date(2020, 1, 1), {"prec": "12,3"}, "daily.json", 1)

    def execute(query, parameters):
        assert conn.read_only is True
        assert " ".join(query.split()) == (
            "SELECT w.record_date, w.payload, f.relative_path, w.position "
            "FROM weather_records w JOIN raw_files f ON f.id = w.raw_file_id "
            "JOIN acquisition_runs r ON r.run_id = f.run_id "
            "WHERE r.run_id = %s AND r.result = 'complete' "
            "AND r.persistence_status = 'complete' ORDER BY w.record_date"
        )
        assert parameters == ("example-run",)

    cursor.execute.side_effect = execute
    cursor.fetchall.return_value = [row]

    records = db.load_records("example-run")

    fake_connection.assert_called_once_with(
        host="db.invalid",
        port=5544,
        dbname="gleaweather",
        user="process-user",
        password="file-placeholder",
    )
    cursor.execute.assert_called_once()
    assert list(records.columns) == ["record_date", "payload", "relative_path", "position"]
    assert tuple(records.iloc[0]) == row


def test_reports_empty_query(fake_connection):
    conn = fake_connection.return_value.__enter__.return_value
    conn.cursor.return_value.__enter__.return_value.fetchall.return_value = []

    with pytest.raises(RuntimeError, match="No se encontraron registros"):
        db.load_records("example-run")


def test_hides_database_error_details(fake_connection, caplog, monkeypatch):
    detail = "process-user file-placeholder jdbc:postgresql://db.invalid:5544"
    logger = logging.getLogger("psycopg")
    monkeypatch.setattr(logging, "logThreads", False)

    def fail(**settings):
        logger.debug("connection failed: %s", detail)
        raise db.psycopg.OperationalError(detail)

    fake_connection.side_effect = fail
    with caplog.at_level(logging.DEBUG, logger="psycopg"):
        with pytest.raises(RuntimeError, match="PostgreSQL") as error:
            db.load_records("example-run")
        logger.debug("outside load_records")
    formatted = "".join(traceback.format_exception(error.value))
    for detail in ("process-user", "file-placeholder", "jdbc:postgresql://db.invalid"):
        assert detail not in formatted
        assert detail not in caplog.text
    assert "outside load_records" in caplog.text
