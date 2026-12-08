"""Lectura en modo de solo lectura de los registros de una adquisición."""

import logging
import os
from threading import get_ident
from urllib.parse import urlsplit

import pandas as pd
import psycopg

from .config import DEFAULT_DB_NAME, REPO_ROOT

ENV_FILE = REPO_ROOT / "weather" / ".env"
DATASOURCE_KEYS = (
    "SPRING_DATASOURCE_URL",
    "SPRING_DATASOURCE_USERNAME",
    "SPRING_DATASOURCE_PASSWORD",
)
RECORDS_QUERY = """\
SELECT w.record_date, w.payload, f.relative_path, w.position
FROM weather_records w
JOIN raw_files f ON f.id = w.raw_file_id
JOIN acquisition_runs r ON r.run_id = f.run_id
WHERE r.run_id = %s AND r.result = 'complete' AND r.persistence_status = 'complete'
ORDER BY w.record_date
"""


def _datasource_settings() -> tuple[str, str, str]:
    settings = {key: os.environ[key] for key in DATASOURCE_KEYS if key in os.environ}
    missing = set(DATASOURCE_KEYS) - settings.keys()
    if missing:
        try:
            with ENV_FILE.open(encoding="utf-8-sig") as file:
                for line in file:
                    key, separator, value = line.partition("=")
                    key = key.strip()
                    if separator and key in missing:
                        value = value.strip()
                        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                            value = value[1:-1]
                        settings[key] = value
        except (OSError, UnicodeError):
            raise RuntimeError("No se pudo leer la configuración de PostgreSQL.") from None
    if not all(settings.get(key) for key in DATASOURCE_KEYS):
        raise RuntimeError("Falta configuración de PostgreSQL.")
    url, user, password = (settings[key] for key in DATASOURCE_KEYS)
    return url, user, password


def _endpoint(url: str) -> tuple[str, int]:
    try:
        endpoint = urlsplit(url.removeprefix("jdbc:"))
        host, port = endpoint.hostname, endpoint.port
        if endpoint.scheme == "postgresql" and host and port != 0:
            return host, port if port is not None else 5432
    except ValueError:
        pass
    raise ValueError("El host o puerto de PostgreSQL no es válido.")


def load_records(run_id: str) -> pd.DataFrame:
    """Carga las filas de un run completo sin exponer los datos de conexión."""
    db_name = os.environ.get("GLEA_DB_NAME", DEFAULT_DB_NAME)
    if db_name.endswith("_test"):
        raise ValueError("No se permite conectar a una base de datos que termine en _test.")
    if not db_name.strip():
        raise ValueError("GLEA_DB_NAME no puede estar vacío.")

    url, user, password = _datasource_settings()
    host, port = _endpoint(url)
    logger = logging.getLogger("psycopg")
    thread_id = get_ident()

    def keep_other_threads(_record: logging.LogRecord) -> bool:
        return get_ident() != thread_id

    # El controlador puede registrar el mensaje original de conexión, con el usuario.
    logger.addFilter(keep_other_threads)
    try:
        with psycopg.connect(host=host, port=port, dbname=db_name, user=user, password=password) as conn:
            conn.read_only = True
            with conn.cursor() as cursor:
                cursor.execute(RECORDS_QUERY, (run_id,))
                rows = cursor.fetchall()
    except (psycopg.Error, ValueError):
        raise RuntimeError("No se pudo consultar PostgreSQL en modo de solo lectura.") from None
    finally:
        logger.removeFilter(keep_other_threads)
    if not rows:
        raise RuntimeError("No se encontraron registros para el run solicitado.")
    return pd.DataFrame.from_records(rows, columns=("record_date", "payload", "relative_path", "position"))
