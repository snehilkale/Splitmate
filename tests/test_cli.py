import csv

from splitmate.cli import main


def run(db, *args):
    return main(["--db", str(db), *args])


def test_hostel_scenario(db_path, tmp_path, capsys):
    for name in ("Aarav", "Diya", "Kabir", "Meera"):
        assert run(db_path, "add-member", name, "--contact", f"{name.lower()}@upi") == 0
    assert run(db_path, "add-expense", "--payer", "Aarav", "--amount", "1200", "--description", "Groceries",
               "--split", "equal", "--participants", "Aarav,Diya,Kabir,Meera",
               "--date", "2026-12-02", "--category", "food") == 0
    assert run(db_path, "add-expense", "--payer", "Diya", "--amount", "1000", "--description", "Electricity",
               "--split", "unequal", "--shares", "Aarav=250,Diya=250,Kabir=300,Meera=200",
               "--date", "2026-12-05", "--category", "utilities") == 0
    assert run(db_path, "add-expense", "--payer", "Kabir", "--amount", "500", "--description", "Movie night",
               "--split", "percent", "--shares", "Aarav=40,Kabir=60", "--date", "2026-12-07") == 0
    assert run(db_path, "record-payment", "--from", "Meera", "--to", "Aarav", "--amount", "100",
               "--method", "upi", "--date", "2026-12-08") == 0
    capsys.readouterr()

    assert run(db_path, "settle") == 0
    out = capsys.readouterr().out
    assert "Member" in out and "₹350.00" in out and "-₹400.00" in out
    assert "Kabir pays Diya ₹400.00" in out

    assert run(db_path, "summary", "--month", "2026-12") == 0
    out = capsys.readouterr().out
    assert "Total spend : ₹2,700.00" in out and "Expenses    : 3" in out
    assert "Repayments  : ₹100.00" in out and "utilities" in out

    csv_path = tmp_path / "out" / "expenses.csv"
    assert run(db_path, "export", "--output", str(csv_path), "--month", "2026-12") == 0
    with open(csv_path, encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    assert rows[0][0] == "id" and len(rows) == 4


def test_all_settled(db_path, capsys):
    run(db_path, "add-member", "A")
    assert run(db_path, "settle") == 0
    assert "All settled up! No payments needed." in capsys.readouterr().out


def test_errors_exit_1(db_path, capsys):
    run(db_path, "add-member", "A")
    run(db_path, "add-member", "B")
    capsys.readouterr()
    bad = [
        ["add-member", "a"],
        ["add-member", "  "],
        ["add-expense", "--payer", "Ghost", "--amount", "10", "--description", "x", "--split", "equal", "--participants", "A"],
        ["add-expense", "--payer", "A", "--amount", "10.123", "--description", "x", "--split", "equal", "--participants", "A"],
        ["add-expense", "--payer", "A", "--amount", "10", "--description", "x", "--split", "equal"],
        ["add-expense", "--payer", "A", "--amount", "10", "--description", "x", "--split", "equal", "--participants", "A", "--shares", "A=10"],
        ["add-expense", "--payer", "A", "--amount", "10", "--description", "x", "--split", "unequal", "--participants", "A"],
        ["add-expense", "--payer", "A", "--amount", "10", "--description", "x", "--split", "unequal", "--shares", "A=4,B=4"],
        ["add-expense", "--payer", "A", "--amount", "10", "--description", "x", "--split", "percent", "--shares", "A=50,B=49"],
        ["add-expense", "--payer", "A", "--amount", "10", "--description", "x", "--split", "unequal", "--shares", "A4"],
        ["record-payment", "--from", "A", "--to", "A", "--amount", "5"],
        ["record-payment", "--from", "A", "--to", "B", "--amount", "-5"],
        ["record-payment", "--from", "A", "--to", "Nobody", "--amount", "5"],
        ["summary", "--month", "2026-13"],
        ["export", "--output", "x.csv", "--type", "balances", "--month", "2026-01"],
    ]
    for argv in bad:
        assert run(db_path, *argv) == 1, argv
        captured = capsys.readouterr()
        assert captured.err.startswith("error: ") and "Traceback" not in captured.err
        assert captured.out == ""
