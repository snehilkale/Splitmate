"""Greedy debt settlement.

Balance convention: balance > 0 means the group owes the member (creditor);
balance < 0 means the member owes the group (debtor). Balances must sum to 0.

Repeatedly matching the largest debtor with the largest creditor runs in
O(n log n) time / O(n) space and needs at most n - 1 transfers (each step clears
at least one member, the last clears two). It minimizes transfers in typical
roommate scenarios, but the strict global minimum (maximizing the number of
zero-sum subgroups) is NP-hard, so greedy is not optimal for every input.
"""
import heapq
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Generic, TypeVar

from .errors import InvariantError

T = TypeVar("T")


@dataclass(frozen=True)
class Transfer(Generic[T]):
    from_member: T
    to_member: T
    amount_paise: int


def compute_settlements(balances: Mapping[T, int]) -> list[Transfer[T]]:
    if sum(balances.values()) != 0:
        raise InvariantError("balances do not sum to zero")
    # Heaps hold (-amount, key): largest amount first, ties by smallest key.
    debtors = [(b, k) for k, b in balances.items() if b < 0]
    creditors = [(-b, k) for k, b in balances.items() if b > 0]
    heapq.heapify(debtors)
    heapq.heapify(creditors)
    transfers: list[Transfer[T]] = []
    while debtors and creditors:
        neg_debt, debtor = heapq.heappop(debtors)
        neg_credit, creditor = heapq.heappop(creditors)
        debt, credit = -neg_debt, -neg_credit
        amount = min(debt, credit)
        transfers.append(Transfer(debtor, creditor, amount))
        if debt > amount:
            heapq.heappush(debtors, (-(debt - amount), debtor))
        if credit > amount:
            heapq.heappush(creditors, (-(credit - amount), creditor))
    return transfers
