import random

import pytest

from splitmate.errors import InvariantError
from splitmate.settlement import Transfer, compute_settlements


def test_empty_and_all_zero():
    assert compute_settlements({}) == []
    assert compute_settlements({"a": 0, "b": 0}) == []


def test_two_person_debt():
    assert compute_settlements({"a": -500, "b": 500}) == [Transfer("a", "b", 500)]


def test_chain_collapses():
    # A owes B 10, B owes C 10  ->  net: A -10, B 0, C +10
    assert compute_settlements({"A": -10, "B": 0, "C": 10}) == [Transfer("A", "C", 10)]


def test_circular_debt_cancels():
    # A->B 10, B->C 10, C->A 10 nets to zero for everyone
    assert compute_settlements({"A": 0, "B": 0, "C": 0}) == []


def test_complex_properties():
    balances = {"a": -7000, "b": -3000, "c": 5000, "d": 2000, "e": 3000}
    _check(balances)


def test_deterministic_ties():
    got = compute_settlements({"x": -100, "y": -100, "p": 100, "q": 100})
    assert got == [Transfer("x", "p", 100), Transfer("y", "q", 100)]


def test_randomized_properties():
    rng = random.Random(7)
    for _ in range(200):
        n = rng.randint(2, 12)
        vals = [rng.randint(-5000, 5000) for _ in range(n - 1)]
        balances = {i: v for i, v in enumerate([*vals, -sum(vals)])}
        _check(balances)


def test_non_zero_sum_rejected():
    with pytest.raises(InvariantError):
        compute_settlements({"a": -100, "b": 99})


def _check(balances):
    transfers = compute_settlements(balances)
    after = dict(balances)
    for t in transfers:
        assert t.amount_paise > 0
        after[t.from_member] += t.amount_paise
        after[t.to_member] -= t.amount_paise
    assert all(v == 0 for v in after.values())
    non_zero = sum(1 for v in balances.values() if v)
    assert len(transfers) <= max(non_zero - 1, 0)
