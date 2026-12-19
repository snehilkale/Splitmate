"""Pure split calculators. Each returns {member_id: share_paise}, sorted by member_id,
with sum(shares) == total_paise."""
from collections.abc import Iterable, Mapping
from decimal import ROUND_FLOOR, Decimal

from .errors import InvariantError, ValidationError

Pairs = Mapping[int, object] | Iterable[tuple[int, object]]


def _check_total(total_paise: int) -> None:
    if isinstance(total_paise, bool) or not isinstance(total_paise, int) or total_paise <= 0:
        raise ValidationError("total must be a positive integer number of paise")


def _pairs(items: Pairs, what: str) -> list[tuple[int, object]]:
    pairs = list(items.items()) if isinstance(items, Mapping) else list(items)
    if not pairs:
        raise ValidationError(f"{what} must not be empty")
    if len({m for m, _ in pairs}) != len(pairs):
        raise ValidationError(f"duplicate member in {what}")
    return pairs


def split_equal(total_paise: int, member_ids: Iterable[int]) -> dict[int, int]:
    """Equal split; leftover paise go one each to the lowest member ids."""
    _check_total(total_paise)
    ids = list(member_ids)
    if not ids:
        raise ValidationError("participants must not be empty")
    if len(set(ids)) != len(ids):
        raise ValidationError("duplicate participant")
    q, r = divmod(total_paise, len(ids))
    return {m: q + (1 if i < r else 0) for i, m in enumerate(sorted(ids))}


def split_unequal(total_paise: int, shares: Pairs) -> dict[int, int]:
    """Explicit shares in paise; zero shares are allowed, negatives are not."""
    _check_total(total_paise)
    pairs = _pairs(shares, "shares")
    for m, s in pairs:
        if isinstance(s, bool) or not isinstance(s, int):
            raise ValidationError(f"share for member {m} must be an integer number of paise")
        if s < 0:
            raise ValidationError(f"share for member {m} must not be negative")
    if sum(s for _, s in pairs) != total_paise:  # type: ignore[misc]
        raise ValidationError("shares must add up to the expense total")
    return {m: s for m, s in sorted(pairs)}  # type: ignore[misc]


def split_percent(total_paise: int, percents: Pairs) -> dict[int, int]:
    """Percentage split using the largest remainder (Hamilton) method."""
    _check_total(total_paise)
    pairs = _pairs(percents, "percentages")
    for m, p in pairs:
        if not isinstance(p, Decimal) or not p.is_finite():
            raise ValidationError(f"percentage for member {m} must be a finite Decimal")
        if p < 0:
            raise ValidationError(f"percentage for member {m} must not be negative")
    if sum(p for _, p in pairs) != Decimal("100"):  # type: ignore[misc]
        raise ValidationError("percentages must add up to exactly 100")
    quotas = {m: (total_paise * p).scaleb(-2) for m, p in pairs}  # type: ignore[operator]
    shares = {m: int(q.to_integral_value(ROUND_FLOOR)) for m, q in quotas.items()}
    leftover = total_paise - sum(shares.values())
    # Largest fractional remainder first; ties broken by ascending member_id.
    for m in sorted(quotas, key=lambda m: (-(quotas[m] - shares[m]), m))[:leftover]:
        shares[m] += 1
    if sum(shares.values()) != total_paise:
        raise InvariantError("percentage split lost paise")
    return dict(sorted(shares.items()))
