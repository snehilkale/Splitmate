import csv
import sqlite3

import pytest

from splitmate.errors import DuplicateError, InvariantError, NotFoundError, ValidationError


def _expense(svc, payer, amount, split="equal", participants=None, shares=None, date="2026-01-10",
             category="general", description="item"):
    return svc.add_expense(payer=payer, amount=amount, description=description, split_type=split,
                           participants=participants, shares=shares, expense_date=date, category=category)


def _balances(svc):
    return {m.name: b for m, b in svc.balances()}


def test_duplicate_member_case_insensitive(svc):
    svc.add_member("Aarav")
    with pytest.raises(DuplicateError):
        svc.add_member("aarav")
    with pytest.raises(ValidationError):
        svc.add_member("   ")


def test_foreign_keys_enforced(svc):
    with pytest.raises(sqlite3.IntegrityError):
        svc.conn.execute("INSERT INTO expenses(description, payer_id, total_paise, split_type, expense_date)"
                         " VALUES ('x', 999, 100, 'equal', '2026-01-01')")


def test_restrict_delete_member_with_expense(svc, make_members):
    make_members("A", "B")
    _expense(svc, "A", "100", participants=["A", "B"])
    with pytest.raises(sqlite3.IntegrityError):
        svc.conn.execute("DELETE FROM members WHERE name = 'A'")


@pytest.mark.parametrize("sql", [
    "INSERT INTO expenses(description, payer_id, total_paise, split_type, expense_date) VALUES ('x', 1, 0, 'equal', '2026-01-01')",
    "INSERT INTO expenses(description, payer_id, total_paise, split_type, expense_date) VALUES ('  ', 1, 5, 'equal', '2026-01-01')",
    "INSERT INTO expenses(description, payer_id, total_paise, split_type, expense_date) VALUES ('x', 1, 5, 'weird', '2026-01-01')",
    "INSERT INTO settlements(from_member_id, to_member_id, amount_paise, paid_at) VALUES (1, 1, 5, '2026-01-01')",
    "INSERT INTO settlements(from_member_id, to_member_id, amount_paise, paid_at) VALUES (1, 2, 0, '2026-01-01')",
    "INSERT INTO settlements(from_member_id, to_member_id, amount_paise, method, paid_at) VALUES (1, 2, 5, 'bitcoin', '2026-01-01')",
])
def test_check_constraints(svc, make_members, sql):
    make_members("A", "B")
    with pytest.raises(sqlite3.IntegrityError):
        svc.conn.execute(sql)


def test_negative_share_and_duplicate_split_rejected_by_db(svc, make_members):
    ids = make_members("A", "B")
    eid = svc.repo.insert_expense(ids["A"], 100, "x", "equal", "general", "2026-01-01")
    with pytest.raises(sqlite3.IntegrityError):
        svc.repo.insert_split(eid, ids["A"], -1)
    svc.repo.insert_split(eid, ids["A"], 50)
    with pytest.raises(sqlite3.IntegrityError):
        svc.repo.insert_split(eid, ids["A"], 50)


def test_atomic_rollback_when_db_shares_mismatch(svc, make_members):
    ids = make_members("A", "B")
    with pytest.raises(InvariantError):
        svc.insert_expense_with_splits(payer_id=ids["A"], total_paise=1000, description="x",
                                       split_type="unequal", shares={ids["A"]: 400, ids["B"]: 500},
                                       expense_date="2026-01-01", category="general")
    assert svc.conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 0
    assert svc.conn.execute("SELECT COUNT(*) FROM expense_splits").fetchone()[0] == 0


def test_rollback_when_split_fails_midway(svc, make_members):
    ids = make_members("A")
    with pytest.raises(ValidationError):
        svc.insert_expense_with_splits(payer_id=ids["A"], total_paise=100, description="x",
                                       split_type="unequal", shares={ids["A"]: 50, 999: 50},
                                       expense_date="2026-01-01", category="general")
    assert svc.conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 0


def test_validation_failures_store_nothing(svc, make_members):
    make_members("A", "B")
    with pytest.raises(ValidationError):
        _expense(svc, "A", "100", "unequal", shares=[("A", "60"), ("B", "30")])
    with pytest.raises(ValidationError):
        _expense(svc, "A", "100", "equal", participants=["A"], shares=[("A", "100")])
    with pytest.raises(ValidationError):
        _expense(svc, "A", "100", "percent", participants=["A"], shares=[("A", "100")])
    with pytest.raises(ValidationError):
        _expense(svc, "A", "100", "equal")
    with pytest.raises(NotFoundError):
        _expense(svc, "A", "100", participants=["A", "Ghost"])
    with pytest.raises(ValidationError):
        _expense(svc, "A", "10.001", participants=["A"])
    with pytest.raises(ValidationError):
        _expense(svc, "A", "10", participants=["A"], date="2026-02-30")
    assert svc.conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 0


def test_balances_sum_to_zero_and_amounts(svc, make_members):
    make_members("A", "B", "C")
    _expense(svc, "A", "100", participants=["A", "B", "C"])
    assert _balances(svc) == {"A": 6666, "B": -3333, "C": -3333}
    assert sum(_balances(svc).values()) == 0


def test_partial_upi_and_cash_repayments(svc, make_members):
    make_members("A", "B")
    _expense(svc, "A", "100", participants=["A", "B"])
    assert _balances(svc) == {"A": 5000, "B": -5000}
    svc.record_payment(from_name="B", to_name="A", amount="20", method="upi", paid_at="2026-01-11")
    assert _balances(svc) == {"A": 3000, "B": -3000}
    svc.record_payment(from_name="b", to_name="a", amount="30", method="cash", paid_at="2026-01-12")
    assert _balances(svc) == {"A": 0, "B": 0}
    assert svc.settlement_plan() == []


def test_record_payment_validation(svc, make_members):
    make_members("A", "B")
    for kwargs in [dict(from_name="A", to_name="A", amount="5"), dict(from_name="A", to_name="B", amount="0"),
                   dict(from_name="A", to_name="B", amount="-5"), dict(from_name="A", to_name="B", amount="5", method="x"),
                   dict(from_name="A", to_name="Z", amount="5")]:
        with pytest.raises((ValidationError, NotFoundError)):
            svc.record_payment(**kwargs)


def test_monthly_summary_filters_months(svc, make_members):
    make_members("A", "B")
    _expense(svc, "A", "100", participants=["A", "B"], date="2026-01-31", category="food")
    _expense(svc, "B", "50", "unequal", shares=[("A", "10"), ("B", "40")], date="2026-02-01", category="wifi")
    _expense(svc, "A", "30", participants=["A", "B"], date="2026-02-28", category="food")
    svc.record_payment(from_name="B", to_name="A", amount="25", paid_at="2026-02-15")
    jan, feb = svc.summary("2026-01"), svc.summary("2026-02")
    assert (jan.total_paise, jan.expense_count, jan.repayments_paise) == (10000, 1, 0)
    assert (feb.total_paise, feb.expense_count, feb.repayments_paise) == (8000, 2, 2500)
    assert feb.by_category == [("wifi", 5000), ("food", 3000)]
    assert dict(feb.by_payer) == {"A": 3000, "B": 5000}
    assert feb.paid_vs_share == [("A", 3000, 2500), ("B", 5000, 5500)]
    assert svc.summary("2025-12").total_paise == 0
    with pytest.raises(ValidationError):
        svc.summary("2026-13")


def _read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.reader(fh))


def test_csv_export(svc, make_members, tmp_path):
    make_members("A", "B", "C")
    _expense(svc, "A", "100", participants=["A", "B", "C"], date="2026-01-05", description="Groceries")
    _expense(svc, "B", "40.5", participants=["A", "B"], date="2026-02-05", description="Wi-Fi, fiber")
    svc.record_payment(from_name="B", to_name="A", amount="10", paid_at="2026-02-06", note="gpay")

    out = tmp_path / "e.csv"
    assert svc.export(out) == 2
    rows = _read(out)
    assert rows[0] == ["id", "date", "description", "payer", "category", "split_type", "total"]
    assert rows[1] == ["1", "2026-01-05", "Groceries", "A", "general", "equal", "100.00"]
    assert rows[2][2] == "Wi-Fi, fiber" and rows[2][-1] == "40.50"

    assert svc.export(out, "expenses", "2026-02") == 1
    assert _read(out)[1][2] == "Wi-Fi, fiber"

    assert svc.export(out, "splits", "2026-01") == 3
    assert _read(out)[1:] == [["1", "2026-01-05", "Groceries", "A", "33.34"],
                              ["1", "2026-01-05", "Groceries", "B", "33.33"],
                              ["1", "2026-01-05", "Groceries", "C", "33.33"]]

    assert svc.export(out, "settlements", "2026-02") == 1
    assert _read(out)[1] == ["1", "2026-02-06", "B", "A", "10.00", "upi", "gpay"]
    assert svc.export(out, "settlements", "2026-01") == 0

    assert svc.export(out, "balances") == 3
    assert _read(out)[0] == ["member", "balance"]
    with pytest.raises(ValidationError):
        svc.export(out, "balances", "2026-01")
