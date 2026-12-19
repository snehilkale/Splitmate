from decimal import Decimal

import pytest

from splitmate.errors import ValidationError
from splitmate.money import (format_money, format_plain, parse_amount, parse_percent, to_decimal)


@pytest.mark.parametrize("value,paise", [
    ("100", 10000), ("33.33", 3333), (Decimal("250.5"), 25050), (5, 500),
    ("10.00", 1000), ("1.230", 123), (" 7.5 ", 750), ("0.01", 1),
])
def test_parse_valid(value, paise):
    assert parse_amount(value) == paise


@pytest.mark.parametrize("value", [
    1.5, 100.0, True, None, "NaN", "Infinity", "-Infinity", Decimal("NaN"), "abc", "", "1_000",
    "-5", "0", "0.00", -1, 0, "1.005", "0.001", Decimal("1.234"), "1e20",
])
def test_parse_rejects(value):
    with pytest.raises(ValidationError):
        parse_amount(value)


def test_allow_zero_but_not_negative():
    assert parse_amount("0", allow_zero=True) == 0
    with pytest.raises(ValidationError):
        parse_amount("-0.01", allow_zero=True)


def test_parse_percent():
    assert parse_percent("33.3333") == Decimal("33.3333")
    for bad in ("-1", "100.01", "1.00001", 12.5, "NaN"):
        with pytest.raises(ValidationError):
            parse_percent(bad)


def test_formatting():
    assert format_plain(3334) == "33.34"
    assert format_plain(5) == "0.05"
    assert format_plain(0) == "0.00"
    assert format_plain(-250) == "-2.50"
    assert to_decimal(100) == Decimal("1.00")
    assert format_money(123456) == "₹1,234.56"
    assert format_money(-250, "$") == "-$2.50"
