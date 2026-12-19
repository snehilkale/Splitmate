"""SQLite connection, schema bootstrap and repository queries."""
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .errors import DuplicateError

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema.sql"
Bounds = tuple[str, str]  # [start, end) ISO dates


@dataclass(frozen=True)
class Member:
    id: int
    name: str
    contact: str | None


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))


def month_bounds(month: str) -> Bounds:
    """'2026-03' -> ('2026-03-01', '2026-04-01')."""
    y, m = int(month[:4]), int(month[5:7])
    end = date(y + (m == 12), m % 12 + 1, 1)
    return date(y, m, 1).isoformat(), end.isoformat()


def _range(column: str, bounds: Bounds | None) -> tuple[str, tuple[str, ...]]:
    if bounds is None:
        return "", ()
    return f" WHERE {column} >= ? AND {column} < ?", bounds


class Repository:
    """Thin SQL layer. Callers own transactions (`with conn:`)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    # -- members
    def add_member(self, name: str, contact: str | None) -> int:
        try:
            cur = self.conn.execute(
                "INSERT INTO members(name, contact) VALUES (?, ?)", (name, contact)
            )
        except sqlite3.IntegrityError:
            raise DuplicateError(f"Member {name!r} already exists") from None
        return int(cur.lastrowid or 0)

    def member_id(self, name: str) -> int | None:
        row = self.conn.execute("SELECT id FROM members WHERE name = ?", (name.strip(),)).fetchone()
        return None if row is None else int(row["id"])

    def members(self) -> list[Member]:
        rows = self.conn.execute("SELECT id, name, contact FROM members ORDER BY id")
        return [Member(r["id"], r["name"], r["contact"]) for r in rows]

    # -- writes
    def insert_expense(self, payer_id: int, total_paise: int, description: str,
                       split_type: str, category: str, expense_date: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO expenses(description, payer_id, total_paise, split_type, category, expense_date)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (description, payer_id, total_paise, split_type, category, expense_date),
        )
        return int(cur.lastrowid or 0)

    def insert_split(self, expense_id: int, member_id: int, share_paise: int) -> None:
        self.conn.execute(
            "INSERT INTO expense_splits(expense_id, member_id, share_paise) VALUES (?, ?, ?)",
            (expense_id, member_id, share_paise),
        )

    def split_total(self, expense_id: int) -> int:
        row = self.conn.execute(
            "SELECT COALESCE(SUM(share_paise), 0) AS t FROM expense_splits WHERE expense_id = ?",
            (expense_id,),
        ).fetchone()
        return int(row["t"])

    def insert_settlement(self, from_id: int, to_id: int, amount_paise: int,
                          method: str, note: str | None, paid_at: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO settlements(from_member_id, to_member_id, amount_paise, method, note, paid_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (from_id, to_id, amount_paise, method, note, paid_at),
        )
        return int(cur.lastrowid or 0)

    # -- aggregates
    def balances(self) -> dict[int, int]:
        """Net balance per member id; see settlement.py for the sign convention."""
        rows = self.conn.execute(
            """
            SELECT m.id,
                   COALESCE((SELECT SUM(total_paise)  FROM expenses      WHERE payer_id = m.id), 0)
                 - COALESCE((SELECT SUM(share_paise)  FROM expense_splits WHERE member_id = m.id), 0)
                 + COALESCE((SELECT SUM(amount_paise) FROM settlements    WHERE from_member_id = m.id), 0)
                 - COALESCE((SELECT SUM(amount_paise) FROM settlements    WHERE to_member_id = m.id), 0)
                   AS balance
            FROM members m ORDER BY m.id
            """
        )
        return {int(r["id"]): int(r["balance"]) for r in rows}

    def spend_totals(self, bounds: Bounds) -> tuple[int, int]:
        where, p = _range("expense_date", bounds)
        r = self.conn.execute(
            f"SELECT COALESCE(SUM(total_paise), 0) AS t, COUNT(*) AS n FROM expenses{where}", p
        ).fetchone()
        return int(r["t"]), int(r["n"])

    def spend_by_payer(self, bounds: Bounds) -> list[tuple[str, int]]:
        r = self.conn.execute(
            "SELECT m.name AS k, SUM(e.total_paise) AS t FROM expenses e JOIN members m ON m.id = e.payer_id"
            " WHERE e.expense_date >= ? AND e.expense_date < ? GROUP BY m.id ORDER BY t DESC, m.name",
            bounds,
        )
        return [(x["k"], int(x["t"])) for x in r]

    def spend_by_category(self, bounds: Bounds) -> list[tuple[str, int]]:
        r = self.conn.execute(
            "SELECT category AS k, SUM(total_paise) AS t FROM expenses"
            " WHERE expense_date >= ? AND expense_date < ? GROUP BY category ORDER BY t DESC, category",
            bounds,
        )
        return [(x["k"], int(x["t"])) for x in r]

    def paid_vs_share(self, bounds: Bounds) -> list[tuple[str, int, int]]:
        r = self.conn.execute(
            """
            SELECT m.name,
                   COALESCE((SELECT SUM(total_paise) FROM expenses
                             WHERE payer_id = m.id AND expense_date >= ? AND expense_date < ?), 0) AS paid,
                   COALESCE((SELECT SUM(s.share_paise) FROM expense_splits s
                             JOIN expenses e ON e.id = s.expense_id
                             WHERE s.member_id = m.id AND e.expense_date >= ? AND e.expense_date < ?), 0) AS share
            FROM members m ORDER BY m.name COLLATE NOCASE
            """,
            bounds + bounds,
        )
        return [(x["name"], int(x["paid"]), int(x["share"])) for x in r]

    def repayments_total(self, bounds: Bounds) -> int:
        r = self.conn.execute(
            "SELECT COALESCE(SUM(amount_paise), 0) AS t FROM settlements WHERE paid_at >= ? AND paid_at < ?",
            bounds,
        ).fetchone()
        return int(r["t"])

    # -- export rows
    def expense_rows(self, bounds: Bounds | None) -> list[sqlite3.Row]:
        where, p = _range("e.expense_date", bounds)
        return self.conn.execute(
            "SELECT e.id, e.expense_date, e.description, m.name AS payer, e.category, e.split_type, e.total_paise"
            f" FROM expenses e JOIN members m ON m.id = e.payer_id{where} ORDER BY e.expense_date, e.id", p
        ).fetchall()

    def split_rows(self, bounds: Bounds | None) -> list[sqlite3.Row]:
        where, p = _range("e.expense_date", bounds)
        return self.conn.execute(
            "SELECT e.id AS expense_id, e.expense_date, e.description, m.name AS member, s.share_paise"
            " FROM expense_splits s JOIN expenses e ON e.id = s.expense_id JOIN members m ON m.id = s.member_id"
            f"{where} ORDER BY e.expense_date, e.id, m.id", p
        ).fetchall()

    def settlement_rows(self, bounds: Bounds | None) -> list[sqlite3.Row]:
        where, p = _range("s.paid_at", bounds)
        return self.conn.execute(
            "SELECT s.id, s.paid_at, f.name AS from_member, t.name AS to_member, s.amount_paise, s.method, s.note"
            " FROM settlements s JOIN members f ON f.id = s.from_member_id JOIN members t ON t.id = s.to_member_id"
            f"{where} ORDER BY s.paid_at, s.id", p
        ).fetchall()
