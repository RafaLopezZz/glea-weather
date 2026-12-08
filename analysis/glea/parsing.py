"""Conversión y clasificación de valores diarios de AEMET."""

from math import isfinite, nan


def to_float(value: object) -> tuple[float, str]:
    """Devuelve el valor numérico o NaN, junto con su categoría."""
    text = "" if value is None else str(value).strip()
    if not text:
        return nan, "missing"
    if text in {"Acum", "Ip", "Varias"}:
        return nan, text
    try:
        number = float(text.replace(",", "."))
    except ValueError:
        return nan, "other"
    return (number, "numeric") if isfinite(number) else (nan, "other")
