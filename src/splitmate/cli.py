"""argparse front end. Expected errors go to stderr with exit code 1."""
import argparse
import os
import sqlite3
import sys
from collections.abc import Sequence

from .errors import SplitMateError, ValidationError
from .money import format_money
from .service import EXPORT_TYPES, METHODS, SPLIT_TYPES, SplitMate


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]], right: Sequence[int] = ()) -> str:
    widths = [max(len(str(c)) for c in col) for col in zip(headers, *rows)]

    def line(cells: Sequence[str]) -> str:
        return "  ".join(
            str(c).rjust(w) if i in right else str(c).ljust(w)
            for i, (c, w) in enumerate(zip(cells, widths))
        ).rstrip()

    return "\n".join([line(headers), "  ".join("-" * w for w in widths), *map(line, rows)])


def _names(text: str) -> list[str]:
    names = [n.strip() for n in text.split(",")]
    if not all(names):
        raise ValidationError("empty name in comma-separated list")
    return names


def _shares(text: str) -> list[tuple[str, str]]:
    pairs = []
    for item in text.split(","):
        name, sep, value = item.rpartition("=")
        if not sep or not name.strip() or not value.strip():
            raise ValidationError(f"invalid share {item.strip()!r}; expected NAME=VALUE")
        pairs.append((name.strip(), value.strip()))
    return pairs


def _cmd_add_member(app: SplitMate, a: argparse.Namespace) -> None:
    member = app.add_member(a.name, a.contact)
    print(f"Added member {member.name}")


def _cmd_add_expense(app: SplitMate, a: argparse.Namespace) -> None:
    app.add_expense(
        payer=a.payer, amount=a.amount, description=a.description, split_type=a.split,
        participants=_names(a.participants) if a.participants is not None else None,
        shares=_shares(a.shares) if a.shares is not None else None,
        expense_date=a.date, category=a.category)
    print(f"Added expense: {a.description.strip()} ({a.split} split)")


def _cmd_record_payment(app: SplitMate, a: argparse.Namespace) -> None:
    app.record_payment(from_name=a.from_name, to_name=a.to_name, amount=a.amount,
                       method=a.method, note=a.note, paid_at=a.date)
    print(f"Recorded payment: {a.from_name} -> {a.to_name}, {a.amount} via {a.method}")


def _cmd_settle(app: SplitMate, a: argparse.Namespace) -> None:
    cur = a.currency
    rows = [[m.name, format_money(b, cur),
             "gets back" if b > 0 else "owes" if b < 0 else "settled"] for m, b in app.balances()]
    if not rows:
        print("No members yet.")
        return
    print(_table(["Member", "Balance", "Status"], rows, right=[1]))
    plan = app.settlement_plan()
    print()
    if not plan:
        print("All settled up! No payments needed.")
        return
    print("Suggested payments:")
    for t in plan:
        print(f"  {t.from_member} pays {t.to_member} {format_money(t.amount_paise, cur)}")


def _cmd_summary(app: SplitMate, a: argparse.Namespace) -> None:
    s, cur = app.summary(a.month), a.currency
    print(f"Summary for {s.month}")
    print(f"  Total spend : {format_money(s.total_paise, cur)}")
    print(f"  Expenses    : {s.expense_count}")
    print(f"  Repayments  : {format_money(s.repayments_paise, cur)}")

    def section(title: str, headers: list[str], rows: list[list[str]]) -> None:
        print(f"\n{title}")
        print(_table(headers, rows, right=range(1, len(headers))) if rows else "  (none)")

    section("Spend by payer", ["Payer", "Total"], [[n, format_money(t, cur)] for n, t in s.by_payer])
    section("Spend by category", ["Category", "Total"], [[n, format_money(t, cur)] for n, t in s.by_category])
    section("Paid vs share", ["Member", "Paid", "Share", "Net"],
            [[n, format_money(p, cur), format_money(sh, cur), format_money(p - sh, cur)]
             for n, p, sh in s.paid_vs_share])


def _cmd_export(app: SplitMate, a: argparse.Namespace) -> None:
    count = app.export(a.output, a.type, a.month)
    print(f"Exported {count} {a.type} row(s) to {a.output}")


def _cmd_serve(app: SplitMate, a: argparse.Namespace) -> None:
    from .web import serve

    app.close()
    serve(a.db, a.port, a.currency, a.open)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="splitmate", description="Expense & split-bill tracker for flatmates.")
    p.add_argument("--db", default=os.environ.get("SPLITMATE_DB", "splitmate.db"),
                   help="SQLite file (default: $SPLITMATE_DB or splitmate.db)")
    p.add_argument("--currency", default="₹", help="currency symbol for display (default: ₹)")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    s = sub.add_parser("add-member", help="add a flatmate")
    s.add_argument("name")
    s.add_argument("--contact", help="UPI ID or phone")
    s.set_defaults(handler=_cmd_add_member)

    s = sub.add_parser("add-expense", help="record a shared expense")
    s.add_argument("--payer", required=True)
    s.add_argument("--amount", required=True)
    s.add_argument("--description", required=True)
    s.add_argument("--split", required=True, choices=SPLIT_TYPES)
    s.add_argument("--participants", help="equal only: comma-separated names (required)")
    s.add_argument("--shares", help="unequal/percent only: NAME=VALUE,... (amounts or percentages)")
    s.add_argument("--date", help="YYYY-MM-DD (default: today)")
    s.add_argument("--category", default="general")
    s.set_defaults(handler=_cmd_add_expense)

    s = sub.add_parser("record-payment", help="record a partial or full repayment")
    s.add_argument("--from", dest="from_name", required=True)
    s.add_argument("--to", dest="to_name", required=True)
    s.add_argument("--amount", required=True)
    s.add_argument("--method", choices=METHODS, default="upi")
    s.add_argument("--note")
    s.add_argument("--date", help="YYYY-MM-DD (default: today)")
    s.set_defaults(handler=_cmd_record_payment)

    s = sub.add_parser("settle", help="show balances and the minimal repayment plan")
    s.set_defaults(handler=_cmd_settle)

    s = sub.add_parser("summary", help="monthly spending summary")
    s.add_argument("--month", help="YYYY-MM (default: current month)")
    s.set_defaults(handler=_cmd_summary)

    s = sub.add_parser("export", help="export data to CSV")
    s.add_argument("--output", required=True)
    s.add_argument("--type", choices=EXPORT_TYPES, default="expenses")
    s.add_argument("--month", help="YYYY-MM (expenses, splits, settlements)")
    s.set_defaults(handler=_cmd_export)

    s = sub.add_parser("serve", help="run the local web UI")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--open", action="store_true", help="open the browser automatically")
    s.set_defaults(handler=_cmd_serve)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        with SplitMate(args.db) as app:
            args.handler(app, args)
    except SplitMateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except sqlite3.Error as exc:
        print(f"error: database problem: {exc}", file=sys.stderr)
        return 1
    return 0


def entry_point() -> None:
    sys.exit(main())
