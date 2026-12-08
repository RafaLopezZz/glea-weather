from math import isnan

import pytest

from glea.parsing import to_float


@pytest.mark.parametrize(("value", "expected"), [("12,3", 12.3), (0, 0.0)])
def test_to_float_numeric(value, expected):
    assert to_float(value) == (expected, "numeric")


@pytest.mark.parametrize(
    ("value", "category"),
    [
        ("Acum", "Acum"),
        ("Ip", "Ip"),
        ("Varias", "Varias"),
        (None, "missing"),
        ("", "missing"),
        ("   ", "missing"),
        ("texto", "other"),
        ("NaN", "other"),
    ],
)
def test_to_float_missing_or_special(value, category):
    result, actual_category = to_float(value)
    assert isnan(result)
    assert actual_category == category
