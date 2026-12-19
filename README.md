<div align="center">

# 💸 SplitMate

### Split bills, not friendships.

**The expense & split-bill tracker for hostel roommates and flatmates.**
Exact money math · smart settle-up · works offline · zero dependencies.

![Python](https://img.shields.io/badge/python-3.11%2B-4f46e5?style=for-the-badge&logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/runtime%20deps-0-22c55e?style=for-the-badge)
![Tests](https://img.shields.io/badge/tests-82%20passing-16a34a?style=for-the-badge)
![SQLite](https://img.shields.io/badge/storage-SQLite-0ea5e9?style=for-the-badge&logo=sqlite&logoColor=white)
![Money](https://img.shields.io/badge/money-no%20floats-f59e0b?style=for-the-badge)

[✨ Features](#-features) · [🚀 Get started](#-get-started) · [📖 Commands](#-command-reference) · [🎬 Demo](#-walkthrough) · [🧠 How it works](#-how-it-works) · [🧪 Tests](#-tests)

</div>

---

## 🤔 Why SplitMate?

Four flatmates, one Wi-Fi bill, a pile of groceries, and a "who paid for what?" argument every month. SplitMate keeps the ledger honest:

- 🧮 **Every paisa adds up.** Amounts are parsed with `Decimal` and stored as integers. A ₹1,842.50 bill split four ways becomes `460.63, 460.63, 460.62, 460.62`, never a rounding leak.
- 🤝 **Fewest payments possible.** Instead of everyone paying everyone, you get a short settle-up plan (at most *n − 1* transfers).
- 📴 **No accounts, no cloud.** Open one HTML file, or use the CLI. Your data stays on your machine.

## ✨ Features

| | Feature | Details |
|---|---|---|
| ⚖️ | **Three split modes** | Equal, unequal (exact amounts) and percentage (largest remainder / Hamilton method) |
| 💳 | **Partial repayments** | Log UPI, cash, bank or other payments; balances update instantly |
| 🎯 | **Smart settle-up** | Greedy heap matching: `O(n log n)`, at most `n − 1` transfers |
| 📅 | **Monthly summary** | Total spend, by payer, by category, paid vs share, repayments |
| 📤 | **CSV export** | Clean decimal strings, opens straight in Excel / Google Sheets |
| 🛡️ | **Database-level integrity** | Foreign keys, `CHECK` constraints, atomic expense + splits inserts |
| 🌐 | **Three front ends** | Double-click web page, command line, or local Python web server |
| 🧪 | **82 tests** | Money, splits, settlement (incl. randomized checks), DB, CLI, web API |

## 🚀 Get started

Pick whichever fits you. They all follow the same rules.

### 1️⃣ The easiest way: open one HTML file 🖱️

No Python, no install, no internet.

1. Double-click **`splitmate.html`** 🎉
2. Add your flatmates, then add expenses and repayments.

> 💾 Data is saved in your browser only (separate from the CLI database). Use **Download backup** / **Restore backup** now and then. Remove a member with the **×** next to their name (only possible once they have no expenses or payments; delete those in History first).

### 2️⃣ The command line ⌨️

```bash
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt                        # pytest only
pip install -e .                                       # installs the `splitmate` command

splitmate add-member Aarav --contact aarav@upi
splitmate settle
```

No install? Run `PYTHONPATH=src python -m splitmate settle` from the project folder. `schema.sql` is read from the repo root, so use an editable install or run from a checkout.

The database defaults to `./splitmate.db`; override with `--db PATH` or the `SPLITMATE_DB` environment variable.

### 3️⃣ The local web server 🌍

```bash
splitmate serve --open        # http://localhost:8000
```

Same UI, but backed by the real SQLite database (shared with the CLI). It listens on `127.0.0.1` only, rejects non-localhost `Host` headers and non-JSON POSTs. Global flags go before the subcommand: `splitmate --db hostel.db --currency '$' serve`.

## 📖 Command reference

Global flags go **before** the subcommand: `splitmate --db hostel.db --currency '$' settle`.

| Command | What it does | Key options |
|---|---|---|
| `add-member NAME` | Add a flatmate (unique, case-insensitive) | `--contact TEXT` |
| `add-expense` | Record a shared expense atomically | `--payer`, `--amount`, `--description`, `--split {equal,unequal,percent}`, `--participants A,B` (equal only, required), `--shares A=100,B=200` (unequal: amounts, percent: percentages; required), `--date YYYY-MM-DD` (default today), `--category` (default `general`) |
| `record-payment` | Record a partial or full repayment | `--from`, `--to`, `--amount`, `--method {upi,cash,bank,other}` (default `upi`), `--note`, `--date` |
| `settle` | Balances + the minimal payment plan | |
| `summary` | Monthly totals and breakdowns | `--month YYYY-MM` (default current month) |
| `export` | Write a UTF-8 CSV | `--output PATH`, `--type {expenses,splits,settlements,balances}` (default `expenses`), `--month YYYY-MM` (not for `balances`) |
| `serve` | Run the local web UI | `--port N` (default 8000), `--open` |

🔒 **Strict by design:** `equal` needs `--participants` and rejects `--shares`; `unequal` / `percent` need `--shares` and reject `--participants`. Amounts allow at most 2 decimal places (never silently rounded). Expected errors print `error: ...` to stderr and exit with code `1`.

## 🎬 Walkthrough

Four flatmates, one December, **real output** (dates fixed with `--date` so it's reproducible):

```console
$ splitmate add-member Aarav
Added member Aarav

$ splitmate add-member Diya
Added member Diya

$ splitmate add-member Kabir
Added member Kabir

$ splitmate add-member Meera
Added member Meera

$ splitmate add-member Aarav
error: Member 'Aarav' already exists

$ splitmate add-expense --payer Aarav --amount 1842.50 --description Groceries --split equal --participants Aarav,Diya,Kabir,Meera --date 2026-12-02 --category food
Added expense: Groceries (equal split)

$ splitmate add-expense --payer Diya --amount 999 --description Wi-Fi --split equal --participants Aarav,Diya,Kabir,Meera --date 2026-12-05 --category internet
Added expense: Wi-Fi (equal split)

$ splitmate add-expense --payer Kabir --amount 2310.40 --description Electricity --split unequal --shares Aarav=480.40,Diya=520,Kabir=910,Meera=400 --date 2026-12-10 --category utilities
Added expense: Electricity (unequal split)

$ splitmate add-expense --payer Meera --amount 649 --description Netflix + Hotstar --split percent --shares Aarav=40,Diya=30,Meera=30 --date 2026-12-12 --category entertainment
Added expense: Netflix + Hotstar (percent split)

$ splitmate record-payment --from Meera --to Diya --amount 500 --method upi --note Wi-Fi and groceries --date 2026-12-14
Recorded payment: Meera -> Diya, 500 via upi

$ splitmate settle
Member   Balance  Status
------  --------  ---------
Aarav    ₹392.12  gets back
Diya    -₹926.08  owes
Kabir    ₹690.03  gets back
Meera   -₹156.07  owes

Suggested payments:
  Diya pays Kabir ₹690.03
  Diya pays Aarav ₹236.05
  Meera pays Aarav ₹156.07

$ splitmate summary --month 2026-12
Summary for 2026-12
  Total spend : ₹5,800.90
  Expenses    : 4
  Repayments  : ₹500.00

Spend by payer
Payer      Total
-----  ---------
Kabir  ₹2,310.40
Aarav  ₹1,842.50
Diya     ₹999.00
Meera    ₹649.00

Spend by category
Category           Total
-------------  ---------
utilities      ₹2,310.40
food           ₹1,842.50
internet         ₹999.00
entertainment    ₹649.00

Paid vs share
Member       Paid      Share       Net
------  ---------  ---------  --------
Aarav   ₹1,842.50  ₹1,450.38   ₹392.12
Diya      ₹999.00  ₹1,425.08  -₹426.08
Kabir   ₹2,310.40  ₹1,620.37   ₹690.03
Meera     ₹649.00  ₹1,305.07  -₹656.07

$ splitmate export --output expenses_dec.csv --month 2026-12
Exported 4 expenses row(s) to expenses_dec.csv

$ splitmate export --output balances.csv --type balances
Exported 4 balances row(s) to balances.csv

$ cat expenses_dec.csv
id,date,description,payer,category,split_type,total
1,2026-12-02,Groceries,Aarav,food,equal,1842.50
2,2026-12-05,Wi-Fi,Diya,internet,equal,999.00
3,2026-12-10,Electricity,Kabir,utilities,unequal,2310.40
4,2026-12-12,Netflix + Hotstar,Meera,entertainment,percent,649.00
```

💡 Notice the groceries split: `1842.50 / 4 = 460.625`, so the leftover paise go to the lowest member ids and the shares always add up to the total.

## 🏗️ Architecture

```mermaid
flowchart LR
    WEB["web.py + web_ui.py<br/>JSON API, single page"] --> SVC
    CLI["cli.py<br/>argparse, tables, exit codes"] --> SVC["service.py<br/>use cases, transactions,<br/>summary, CSV export"]
    SVC --> SPL["splits.py<br/>pure split calculators"]
    SVC --> SET["settlement.py<br/>pure greedy algorithm"]
    SVC --> MON["money.py<br/>Decimal parsing / formatting"]
    SVC --> DB["db.py<br/>connection + queries"]
    DB --> SQL[("SQLite<br/>schema.sql")]
```

```mermaid
erDiagram
    members ||--o{ expenses : "pays"
    members ||--o{ expense_splits : "owes share"
    expenses ||--|{ expense_splits : "divided into"
    members ||--o{ settlements : "from"
    members ||--o{ settlements : "to"
    members {
        int id PK
        text name UK "NOCASE"
        text contact
        text created_at
    }
    expenses {
        int id PK
        text description
        int payer_id FK
        int total_paise
        text split_type "equal|unequal|percent"
        text category
        text expense_date
        text created_at
    }
    expense_splits {
        int id PK
        int expense_id FK
        int member_id FK
        int share_paise
    }
    settlements {
        int id PK
        int from_member_id FK
        int to_member_id FK
        int amount_paise
        text method "upi|cash|bank|other"
        text note
        text paid_at
        text created_at
    }
```

## 🧠 How it works

#### Balance sign convention

```text
net_balance[m] =
    sum(expenses.total_paise where payer_id == m)
  - sum(expense_splits.share_paise where member_id == m)
  + sum(settlements.amount_paise where from_member_id == m)
  - sum(settlements.amount_paise where to_member_id == m)
```

`> 0` creditor (the group owes them), `< 0` debtor, `== 0` settled. The sum over all members is always `0`; `compute_settlements` raises `InvariantError` otherwise.

#### Settlement algorithm

Two `heapq` max-heaps (entries `(-amount, key)`, so ties break deterministically by key) hold debtors and creditors. Repeatedly pop the largest of each, transfer `min(debt, credit)`, and push any remainder back.

- Time `O(n log n)`, space `O(n)`.
- Each step clears at least one member and the last clears two, so there are at most `n - 1` transfers.
- It minimizes transfers in typical roommate scenarios, but it is a heuristic: the strict global minimum depends on partitioning members into the maximum number of zero-sum subgroups, which is a subset-sum style problem and **NP-hard** in general.

#### Decimal safety

- Inputs are parsed from `str | int | Decimal` only; `float`, `bool`, `NaN`, `Infinity`, non-numeric text, zero/negative totals and more than 2 decimal places are rejected rather than rounded.
- Amounts become integer paise at the boundary; splitting, storage, aggregation and CSV output all use integers (`33.34` is rendered from `3334` with `divmod`).
- Percentage splits use exact `Decimal` quotas (`total_paise * pct / 100`, percentages limited to 4 decimals), floor each, then hand out the remaining paise by largest fractional remainder, ties to the lowest member id (Hamilton method).
- `sum(shares) == total_paise` is checked in `splits.py` and again inside the database transaction, which rolls back on mismatch.

## 🧪 Tests

```bash
pytest -v
```

82 tests, each on a fresh temporary SQLite file. They cover money parsing, all three split calculators, the settlement algorithm (with randomized property checks), database constraints and rollback, monthly summaries, CSV export, the web API and an end-to-end CLI scenario.

## 🗂️ Project layout

```text
splitmate/
├── splitmate.html          # standalone offline web page (double-click)
├── schema.sql              # normalized SQLite schema
├── pyproject.toml  requirements.txt  .gitignore
├── src/splitmate/
│   ├── money.py            # Decimal parsing, paise <-> text
│   ├── splits.py           # pure split calculators
│   ├── settlement.py       # greedy min-transfer algorithm
│   ├── db.py               # connection + repository queries
│   ├── service.py          # use cases, transactions, export
│   ├── cli.py              # argparse front end
│   └── web.py, web_ui.py   # local web server + page
└── tests/                  # pytest suite
```

---

<div align="center">

Made for flatmates who'd rather share a pizza than a spreadsheet. 🍕

</div>