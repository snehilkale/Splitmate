"""Decimal-only money handling. Amounts are stored as integer paise (1 unit = 100)."""
from decimal import Decimal, InvalidOperation

from .errors import ValidationError

MoneyInput = str | int | Decimal
MAX_AMOUNT = Decimal("1000000000000")  # 1e12 units keeps paise well inside SQLite's int64


def _to_decimal(value: object, what: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValidationError(f"{what} must be a string, int or Decimal (floats are not accepted)")
    if isinstance(value, str):
        value = value.strip()
        if "_" in value:
            raise ValidationError(f"{what} is not a valid number: {value!r}")
    try:
        d = Decimal(value)
    except InvalidOperation:
        raise ValidationError(f"{what} is not a valid number: {value!r}") from None
    if not d.is_finite():
        raise ValidationError(f"{what} must be a finite number")
    return d


def parse_amount(value: MoneyInput, what: str = "amount", *, allow_zero: bool = False) -> int:
    """Parse a money value into paise. Rejects >2 decimal places instead of rounding."""
    d = _to_decimal(value, what)
    if d < 0 or (d == 0 and not allow_zero):
        raise ValidationError(f"{what} must be {'non-negative' if allow_zero else 'positive'}")
    if d > MAX_AMOUNT:
        raise ValidationError(f"{what} is too large")
    if d.normalize().as_tuple().exponent < -2:  # type: ignore[operator]
        raise ValidationError(f"{what} must have at most 2 decimal places")
    return int(d.scaleb(2))


def parse_percent(value: MoneyInput, what: str = "percentage") -> Decimal:
    """Parse a percentage in [0, 100] with at most 4 decimals (keeps Hamilton quotas exact)."""
    d = _to_decimal(value, what)
    if d < 0 or d > 100:
        raise ValidationError(f"{what} must be between 0 and 100")
    if d.normalize().as_tuple().exponent < -4:  # type: ignore[operator]
        raise ValidationError(f"{what} must have at most 4 decimal places")
    return d


def format_plain(paise: int) -> str:
    """Plain decimal string for CSV, e.g. 3334 -> '33.34'."""
    q, r = divmod(abs(paise), 100)
    return f"{'-' if paise < 0 else ''}{q}.{r:02d}"


def to_decimal(paise: int) -> Decimal:
    return Decimal(format_plain(paise))


def format_money(paise: int, symbol: str = "₹") -> str:
    q, r = divmod(abs(paise), 100)
    return f"{'-' if paise < 0 else ''}{symbol}{q:,}.{r:02d}"
