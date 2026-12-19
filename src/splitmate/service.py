"""Use cases: validation, transactions, summaries and CSV export."""
import csv
import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import TracebackType

from .db import Member, Repository, connect, init_schema, month_bounds
from .errors import InvariantError, NotFoundError, ValidationError
from .money import MoneyInput, format_plain, parse_amount, parse_percent
from .settlement import Transfer, compute_settlements
from .splits import split_equal, split_percent, split_unequal

SPLIT_TYPES = ("equal", "unequal", "percent")
METHODS = ("upi", "cash", "bank", "other")
EXPORT_TYPES = ("expenses", "splits", "settlements", "balances")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def parse_date(value: str | None, what: str = "date") -> str:
    if value is None:
        return date.today().isoformat()
    if not _DATE_RE.match(value):
        raise ValidationError(f"{what} must be YYYY-MM-DD")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValidationError(f"{what} is not a real calendar date: {value}") from None


def parse_month(value: str | None) -> str:
    if value is None:
        return date.today().strftime("%Y-%m")
    if not _MONTH_RE.match(value):
        raise ValidationError("month must be YYYY-MM")
    return value


@dataclass(frozen=True)
class MonthlySummary:
    month: str
    total_paise: int
    expense_count: int
    by_payer: list[tuple[str, int]]
    by_category: list[tuple[str, int]]
    paid_vs_share: list[tuple[str, int, int]]
    repayments_paise: int


class SplitMate:
    def __init__(self, db_path: str | Path) -> None:
        self.conn = connect(db_path)
        init_schema(self.conn)
        self.repo = Repository(self.conn)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "SplitMate":
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 tb: TracebackType | None) -> None:
        self.close()

    # -- members
    def add_member(self, name: str, contact: str | None = None) -> Member:
        name = name.strip()
        if not name:
            raise ValidationError("member name must not be blank")
        contact = (contact or "").strip() or None
        with self.conn:
            member_id = self.repo.add_member(name, contact)
        return Member(member_id, name, contact)

    def members(self) -> list[Member]:
        return self.repo.members()

    def _member_id(self, name: str) -> int:
        member_id = self.repo.member_id(name)
        if member_id is None:
            raise NotFoundError(f"Unknown member: {name!r}")
        return member_id

    # -- expenses
    def insert_expense_with_splits(self, *, payer_id: int, total_paise: int, description: str,
                                   split_type: str, shares: dict[int, int],
                                   expense_date: str, category: str) -> int:
        """Atomically insert an expense and its splits; rolls back unless shares sum to the total."""
        try:
            with self.conn:
                expense_id = self.repo.insert_expense(
                    payer_id, total_paise, description, split_type, category, expense_date)
                for member_id, share in shares.items():
                    self.repo.insert_split(expense_id, member_id, share)
                if self.repo.split_total(expense_id) != total_paise:
                    raise InvariantError("stored shares do not add up to the expense total")
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"database rejected the expense: {exc}") from exc
        return expense_id

    def add_expense(self, *, payer: str, amount: MoneyInput, description: str, split_type: str,
                    participants: Sequence[str] | None = None,
                    shares: Sequence[tuple[str, str]] | None = None,
                    expense_date: str | None = None, category: str = "general") -> int:
        if split_type not in SPLIT_TYPES:
            raise ValidationError(f"split must be one of: {', '.join(SPLIT_TYPES)}")
        total = parse_amount(amount)
        description = description.strip()
        if not description:
            raise ValidationError("description must not be blank")
        when = parse_date(expense_date)
        payer_id = self._member_id(payer)

        if split_type == "equal":
            if shares:
                raise ValidationError("--shares is not valid with --split equal")
            if not participants:
                raise ValidationError("--participants is required with --split equal")
            result = split_equal(total, [self._member_id(n) for n in participants])
        else:
            if participants:
                raise ValidationError(f"--participants is not valid with --split {split_type}; use --shares")
            if not shares:
                raise ValidationError(f"--shares is required with --split {split_type}")
            if split_type == "unequal":
                result = split_unequal(total, [
                    (self._member_id(n), parse_amount(v, f"share for {n}", allow_zero=True))
                    for n, v in shares])
            else:
                result = split_percent(total, [
                    (self._member_id(n), parse_percent(v, f"percentage for {n}")) for n, v in shares])

        return self.insert_expense_with_splits(
            payer_id=payer_id, total_paise=total, description=description, split_type=split_type,
            shares=result, expense_date=when, category=category.strip() or "general")

    # -- repayments
    def record_payment(self, *, from_name: str, to_name: str, amount: MoneyInput,
                       method: str = "upi", note: str | None = None, paid_at: str | None = None) -> int:
        if method not in METHODS:
            raise ValidationError(f"method must be one of: {', '.join(METHODS)}")
        paise = parse_amount(amount)
        when = parse_date(paid_at)
        from_id, to_id = self._member_id(from_name), self._member_id(to_name)
        if from_id == to_id:
            raise ValidationError("cannot record a payment from a member to themselves")
        try:
            with self.conn:
                return self.repo.insert_settlement(from_id, to_id, paise, method, (note or "").strip() or None, when)
        except sqlite3.IntegrityError as exc:
            raise ValidationError(f"database rejected the payment: {exc}") from exc

    # -- reports
    def balances(self) -> list[tuple[Member, int]]:
        by_id = self.repo.balances()
        return [(m, by_id[m.id]) for m in self.repo.members()]

    def settlement_plan(self) -> list[Transfer[str]]:
        return compute_settlements({m.name: b for m, b in self.balances()})

    def summary(self, month: str | None = None) -> MonthlySummary:
        month = parse_month(month)
        bounds = month_bounds(month)
        total, count = self.repo.spend_totals(bounds)
        return MonthlySummary(
            month, total, count, self.repo.spend_by_payer(bounds), self.repo.spend_by_category(bounds),
            self.repo.paid_vs_share(bounds), self.repo.repayments_total(bounds))

    def export(self, output: str | Path, kind: str = "expenses", month: str | None = None) -> int:
        """Write a UTF-8 CSV and return the number of data rows."""
        if kind not in EXPORT_TYPES:
            raise ValidationError(f"type must be one of: {', '.join(EXPORT_TYPES)}")
        if kind == "balances" and month:
            raise ValidationError("--month is not supported for balances")
        bounds = month_bounds(parse_month(month)) if month else None
        r, p = self.repo, format_plain
        if kind == "expenses":
            header = ["id", "date", "description", "payer", "category", "split_type", "total"]
            rows = [[x["id"], x["expense_date"], x["description"], x["payer"], x["category"],
                     x["split_type"], p(x["total_paise"])] for x in r.expense_rows(bounds)]
        elif kind == "splits":
            header = ["expense_id", "date", "description", "member", "share"]
            rows = [[x["expense_id"], x["expense_date"], x["description"], x["member"],
                     p(x["share_paise"])] for x in r.split_rows(bounds)]
        elif kind == "settlements":
            header = ["id", "date", "from", "to", "amount", "method", "note"]
            rows = [[x["id"], x["paid_at"], x["from_member"], x["to_member"], p(x["amount_paise"]),
                     x["method"], x["note"] or ""] for x in r.settlement_rows(bounds)]
        else:
            header = ["member", "balance"]
            rows = [[m.name, p(b)] for m, b in self.balances()]
        try:
            path = Path(output)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(header)
                writer.writerows(rows)
        except OSError as exc:
            raise ValidationError(f"cannot write {output}: {exc.strerror or exc}") from exc
        return len(rows)
