"""Escritura de texto con fin de línea fijo, igual en cualquier sistema operativo.

Los ficheros de texto cuyo SHA-256 se registra en otro fichero se escriben
siempre en CRLF, el formato con el que se congelaron en Windows.
"""

from pathlib import Path

import pandas as pd


CRLF = "\r\n"


def write_crlf(path: Path, text: str, mode: str = "w") -> None:
    with path.open(mode, encoding="utf-8", newline=CRLF) as file:
        file.write(text)


def csv_crlf(frame: pd.DataFrame, path: Path, **options) -> None:
    frame.to_csv(path, lineterminator=CRLF, **options)


def to_crlf(content: bytes) -> bytes:
    return content.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def only_crlf(content: bytes) -> bool:
    """Indica si todos los saltos de línea son CRLF."""
    return content.count(b"\n") == content.count(b"\r\n")
