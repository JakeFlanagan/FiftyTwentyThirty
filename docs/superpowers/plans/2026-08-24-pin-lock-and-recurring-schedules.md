# PIN Lock and Recurring Schedules Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a per-profile 6-digit PIN lock, and replace "day of month" as the
only recurrence option with three schedule types (day of month, Nth/last
weekday of month, every-N-weeks) usable for both income payday and the
budget reset cycle, plus a "next date" shown on income rows and a dashboard
notice board of upcoming paydays.

**Architecture:** A new `backend/schedule.py` module is the single source of
truth for recurrence math (all three schedule types), used by both the
income routes and the settings/reset-cycle routes. `income_sources` and
`settings` gain the same five schedule columns; the old `pay_day`/
`reset_day` columns are renamed to `schedule_day` in place. PIN storage
(hash + enabled flag) lives on `settings` since it's already a 1-row-per-profile
table. The PIN is a client-side UI gate only — no backend auth is added, no
API routes are protected.

**Tech Stack:** Flask + sqlite3 (backend, unchanged), vanilla JS ES modules
(frontend, unchanged), pytest. No new dependencies — `werkzeug.security` for
PIN hashing ships with Flask already.

## Global Constraints

- PIN is exactly 6 digits, soft/client-side lock only — API routes stay open (per spec).
- `weekday` uses Python's `date.weekday()` convention: 0=Monday..6=Sunday, everywhere (backend and frontend).
- `week_ordinal` is 1-4 for 1st-4th, or -1 for "last" — one type (`weekday_ordinal`) covers both.
- Existing data must survive migration: `pay_day`/`reset_day` columns are renamed, not dropped; all existing rows get `schedule_type='monthday'`.
- CSV import/export is out of scope — untouched behavior, only its two raw SQL column references are updated for the rename.
- No new pip/npm dependencies.

---

### Task 1: Recurrence engine (`backend/schedule.py`)

**Files:**
- Create: `backend/schedule.py`
- Test: `tests/test_schedule.py`

**Interfaces:**
- Produces: `schedule_from_row(row) -> dict`, `normalize_schedule(sched: dict) -> dict`, `next_occurrence(schedule: dict, from_date: date, inclusive: bool = True) -> date`. All later tasks (income routes, settings routes, summary route) import these three names from `backend.schedule`.
- Schedule dict shape (all keys always present): `{"type": "monthday"|"weekday_ordinal"|"interval_weeks", "day": int|None, "weekday": int|None, "week_ordinal": int|None, "interval_weeks": int|None, "anchor_date": str|None}`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_schedule.py
from datetime import date
import pytest
from backend.schedule import next_occurrence, normalize_schedule, schedule_from_row


def test_monthday_before_day_returns_this_month():
    sched = {"type": "monthday", "day": 15}
    assert next_occurrence(sched, date(2026, 1, 1)) == date(2026, 1, 15)


def test_monthday_on_day_inclusive_returns_today():
    sched = {"type": "monthday", "day": 3}
    assert next_occurrence(sched, date(2026, 1, 3), inclusive=True) == date(2026, 1, 3)


def test_monthday_on_day_exclusive_rolls_to_next_month():
    sched = {"type": "monthday", "day": 3}
    assert next_occurrence(sched, date(2026, 1, 3), inclusive=False) == date(2026, 2, 3)


def test_monthday_clamps_past_month_end():
    sched = {"type": "monthday", "day": 31}
    # Feb 2026 has 28 days
    assert next_occurrence(sched, date(2026, 2, 1)) == date(2026, 2, 28)


def test_monthday_wraps_december_to_january():
    sched = {"type": "monthday", "day": 3}
    assert next_occurrence(sched, date(2026, 12, 3), inclusive=False) == date(2027, 1, 3)


def test_weekday_ordinal_second_friday():
    # 2nd Friday of Jan 2026 is Jan 9th
    sched = {"type": "weekday_ordinal", "weekday": 4, "week_ordinal": 2}
    assert next_occurrence(sched, date(2026, 1, 1)) == date(2026, 1, 9)


def test_weekday_ordinal_last_sunday():
    # Last Sunday of Jan 2026 is Jan 25th
    sched = {"type": "weekday_ordinal", "weekday": 6, "week_ordinal": -1}
    assert next_occurrence(sched, date(2026, 1, 1)) == date(2026, 1, 25)


def test_weekday_ordinal_rolls_to_next_month_when_passed():
    sched = {"type": "weekday_ordinal", "weekday": 4, "week_ordinal": 2}
    assert next_occurrence(sched, date(2026, 1, 10), inclusive=False) == date(2026, 2, 13)


def test_weekday_ordinal_inclusive_returns_today_on_match():
    sched = {"type": "weekday_ordinal", "weekday": 6, "week_ordinal": -1}
    assert next_occurrence(sched, date(2026, 1, 25), inclusive=True) == date(2026, 1, 25)


def test_interval_weeks_every_4_weeks_from_anchor():
    sched = {"type": "interval_weeks", "interval_weeks": 4, "anchor_date": "2026-01-06"}
    # 4 weeks after anchor
    assert next_occurrence(sched, date(2026, 1, 20)) == date(2026, 2, 3)


def test_interval_weeks_before_anchor_returns_anchor():
    sched = {"type": "interval_weeks", "interval_weeks": 4, "anchor_date": "2026-06-01"}
    assert next_occurrence(sched, date(2026, 1, 1)) == date(2026, 6, 1)


def test_interval_weeks_on_cycle_date_inclusive_vs_exclusive():
    sched = {"type": "interval_weeks", "interval_weeks": 4, "anchor_date": "2026-01-06"}
    assert next_occurrence(sched, date(2026, 2, 3), inclusive=True) == date(2026, 2, 3)
    assert next_occurrence(sched, date(2026, 2, 3), inclusive=False) == date(2026, 3, 3)


def test_normalize_schedule_fills_missing_keys_with_none():
    result = normalize_schedule({"type": "monthday", "day": 5})
    assert result == {
        "type": "monthday", "day": 5, "weekday": None,
        "week_ordinal": None, "interval_weeks": None, "anchor_date": None,
    }


def test_schedule_from_row_reads_all_columns():
    row = {
        "schedule_type": "interval_weeks", "schedule_day": None, "weekday": 1,
        "week_ordinal": None, "interval_weeks": 4, "anchor_date": "2026-01-06",
    }
    assert schedule_from_row(row) == {
        "type": "interval_weeks", "day": None, "weekday": 1,
        "week_ordinal": None, "interval_weeks": 4, "anchor_date": "2026-01-06",
    }
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_schedule.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'backend.schedule'`

- [ ] **Step 3: Write the implementation**

```python
# backend/schedule.py
import calendar
from datetime import date, timedelta


def _clamped(year, month, day):
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last))


def _next_month(year, month):
    month += 1
    if month > 12:
        return year + 1, 1
    return year, month


def _next_monthday(day, from_date, inclusive):
    candidate = _clamped(from_date.year, from_date.month, day)
    if candidate > from_date or (inclusive and candidate == from_date):
        return candidate
    year, month = _next_month(from_date.year, from_date.month)
    return _clamped(year, month, day)


def _weekday_ordinal_in_month(year, month, weekday, week_ordinal):
    last_day = calendar.monthrange(year, month)[1]
    if week_ordinal == -1:
        d = date(year, month, last_day)
        while d.weekday() != weekday:
            d -= timedelta(days=1)
        return d
    d = date(year, month, 1)
    while d.weekday() != weekday:
        d += timedelta(days=1)
    return d + timedelta(days=7 * (week_ordinal - 1))


def _next_weekday_ordinal(weekday, week_ordinal, from_date, inclusive):
    candidate = _weekday_ordinal_in_month(from_date.year, from_date.month, weekday, week_ordinal)
    if candidate > from_date or (inclusive and candidate == from_date):
        return candidate
    year, month = _next_month(from_date.year, from_date.month)
    return _weekday_ordinal_in_month(year, month, weekday, week_ordinal)


def _next_interval_weeks(anchor_date, interval_weeks, from_date, inclusive):
    days_per_cycle = interval_weeks * 7
    delta = (from_date - anchor_date).days
    if delta < 0:
        return anchor_date
    if delta == 0:
        return anchor_date if inclusive else anchor_date + timedelta(days=days_per_cycle)
    cycles = -(-delta // days_per_cycle)  # ceil division
    candidate = anchor_date + timedelta(days=cycles * days_per_cycle)
    if candidate == from_date and not inclusive:
        candidate += timedelta(days=days_per_cycle)
    return candidate


def next_occurrence(schedule, from_date, inclusive=True):
    stype = schedule["type"]
    if stype == "monthday":
        return _next_monthday(schedule["day"], from_date, inclusive)
    if stype == "weekday_ordinal":
        return _next_weekday_ordinal(schedule["weekday"], schedule["week_ordinal"], from_date, inclusive)
    if stype == "interval_weeks":
        anchor = schedule["anchor_date"]
        if isinstance(anchor, str):
            anchor = date.fromisoformat(anchor)
        return _next_interval_weeks(anchor, schedule["interval_weeks"], from_date, inclusive)
    raise ValueError(f"unknown schedule type: {stype}")


def normalize_schedule(sched):
    return {
        "type": sched["type"],
        "day": sched.get("day"),
        "weekday": sched.get("weekday"),
        "week_ordinal": sched.get("week_ordinal"),
        "interval_weeks": sched.get("interval_weeks"),
        "anchor_date": sched.get("anchor_date"),
    }


def schedule_from_row(row):
    return {
        "type": row["schedule_type"],
        "day": row["schedule_day"],
        "weekday": row["weekday"],
        "week_ordinal": row["week_ordinal"],
        "interval_weeks": row["interval_weeks"],
        "anchor_date": row["anchor_date"],
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_schedule.py -v`
Expected: PASS, 14 passed

- [ ] **Step 5: Commit**

```bash
git add backend/schedule.py tests/test_schedule.py
git commit -m "Add recurrence engine for monthday, weekday-ordinal, and interval-week schedules"
```

---

### Task 2: Simplify `calculations.days_remaining` and update its tests

**Files:**
- Modify: `backend/calculations.py:37-51`
- Test: `tests/test_calculations.py:60-80`

**Interfaces:**
- Consumes: nothing new.
- Produces: `days_remaining(today: date, target_date: date) -> int`, replacing the old `days_remaining(today, reset_day: int)`. Task 5 (summary route) calls this with a date computed via `schedule.next_occurrence(..., inclusive=False)`.

- [ ] **Step 1: Update the tests**

Replace the five `days_remaining`-related tests (lines 60-80) with:

```python
def test_days_remaining_counts_full_days_between_dates():
    assert days_remaining(date(2026, 1, 2), date(2026, 1, 3)) == 1


def test_days_remaining_zero_when_target_is_today():
    assert days_remaining(date(2026, 1, 3), date(2026, 1, 3)) == 0


def test_days_remaining_full_month_cycle():
    assert days_remaining(date(2026, 1, 3), date(2026, 2, 3)) == 31
```

(The month-end clamping and rollover behavior these used to check now lives
in `backend/schedule.py` and is covered by `tests/test_schedule.py`.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_calculations.py -v`
Expected: FAIL — `days_remaining(date(2026, 1, 2), date(2026, 1, 3))` currently does `today.day < reset_day` where `reset_day` is a `date`, raising `TypeError`.

- [ ] **Step 3: Replace the implementation**

Replace lines 37-51 of `backend/calculations.py` (the `_clamped_date` and `days_remaining` functions) with:

```python
def days_remaining(today, target_date):
    return (target_date - today).days
```

Remove the now-unused `import calendar` from the top of the file if `_clamped_date` was its only user (check remaining usages first).

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_calculations.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/calculations.py tests/test_calculations.py
git commit -m "Simplify days_remaining to a plain date difference"
```

---

### Task 3: Schema + migration for schedule columns and PIN fields

**Files:**
- Modify: `backend/schema.sql`
- Modify: `backend/db.py`
- Test: `tests/test_db.py`

**Interfaces:**
- Produces: `income_sources` and `settings` tables with columns `schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date`; `settings` additionally has `pin_hash, pin_enabled`. `init_db()` upgrades an old-shape DB (`pay_day`/`reset_day`, no new columns) in place.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_db.py — add this test
import sqlite3


def test_init_db_migrates_old_schema_in_place(tmp_path, monkeypatch):
    db_path = tmp_path / "old_budget.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE profiles (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
        CREATE TABLE income_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            amount REAL NOT NULL,
            pay_day INTEGER NOT NULL
        );
        CREATE TABLE settings (
            profile_id INTEGER PRIMARY KEY,
            reset_day INTEGER NOT NULL DEFAULT 3,
            theme TEXT NOT NULL DEFAULT 'light'
        );
        INSERT INTO profiles (id, name) VALUES (1, 'Existing');
        INSERT INTO income_sources (profile_id, name, amount, pay_day) VALUES (1, 'Salary', 2500.0, 3);
        INSERT INTO settings (profile_id, reset_day, theme) VALUES (1, 3, 'dark');
        """
    )
    conn.commit()
    conn.close()

    monkeypatch.setenv("DB_PATH", str(db_path))
    from backend.db import init_db, get_connection
    init_db()

    conn = get_connection()
    income_row = conn.execute("SELECT * FROM income_sources WHERE profile_id = 1").fetchone()
    settings_row = conn.execute("SELECT * FROM settings WHERE profile_id = 1").fetchone()
    conn.close()

    assert income_row["schedule_day"] == 3
    assert income_row["schedule_type"] == "monthday"
    assert settings_row["schedule_day"] == 3
    assert settings_row["theme"] == "dark"
    assert settings_row["pin_enabled"] == 0
    assert settings_row["pin_hash"] is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_db.py::test_init_db_migrates_old_schema_in_place -v`
Expected: FAIL — `init_db()` runs `schema.sql`'s `CREATE TABLE IF NOT EXISTS`, which is a no-op on the already-existing old-shape tables, so `schedule_day` etc. don't exist yet (`sqlite3.OperationalError: no such column`).

- [ ] **Step 3: Update schema.sql**

```sql
CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS income_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profiles(id),
    name TEXT NOT NULL,
    amount REAL NOT NULL,
    schedule_type TEXT NOT NULL DEFAULT 'monthday',
    schedule_day INTEGER,
    weekday INTEGER,
    week_ordinal INTEGER,
    interval_weeks INTEGER,
    anchor_date TEXT
);

CREATE TABLE IF NOT EXISTS line_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profiles(id),
    bucket TEXT NOT NULL CHECK (bucket IN ('needs','wants','savings')),
    name TEXT NOT NULL,
    amount REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'normal' CHECK (status IN ('normal','warning','urgent'))
);

CREATE TABLE IF NOT EXISTS pots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profiles(id),
    name TEXT NOT NULL,
    balance REAL NOT NULL DEFAULT 0,
    target REAL,
    is_general INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS settings (
    profile_id INTEGER PRIMARY KEY REFERENCES profiles(id),
    schedule_type TEXT NOT NULL DEFAULT 'monthday',
    schedule_day INTEGER NOT NULL DEFAULT 3,
    weekday INTEGER,
    week_ordinal INTEGER,
    interval_weeks INTEGER,
    anchor_date TEXT,
    theme TEXT NOT NULL DEFAULT 'light',
    pin_hash TEXT,
    pin_enabled INTEGER NOT NULL DEFAULT 0
);
```

- [ ] **Step 4: Add the migration step to db.py**

```python
# backend/db.py — full file
import os
import sqlite3
from pathlib import Path

SCHEMA_PATH = Path(__file__).parent / "schema.sql"

_NEW_SCHEDULE_COLUMNS = [
    ("schedule_type", "TEXT NOT NULL DEFAULT 'monthday'"),
    ("weekday", "INTEGER"),
    ("week_ordinal", "INTEGER"),
    ("interval_weeks", "INTEGER"),
    ("anchor_date", "TEXT"),
]


def _db_path():
    default = Path(__file__).resolve().parent.parent / "data" / "budget.db"
    return Path(os.environ.get("DB_PATH", default))


def get_connection():
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _column_names(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _migrate(conn):
    income_cols = _column_names(conn, "income_sources")
    if "pay_day" in income_cols and "schedule_day" not in income_cols:
        conn.execute("ALTER TABLE income_sources RENAME COLUMN pay_day TO schedule_day")
        income_cols.discard("pay_day")
        income_cols.add("schedule_day")
    for col, ddl in _NEW_SCHEDULE_COLUMNS:
        if col not in income_cols:
            conn.execute(f"ALTER TABLE income_sources ADD COLUMN {col} {ddl}")

    settings_cols = _column_names(conn, "settings")
    if "reset_day" in settings_cols and "schedule_day" not in settings_cols:
        conn.execute("ALTER TABLE settings RENAME COLUMN reset_day TO schedule_day")
        settings_cols.discard("reset_day")
        settings_cols.add("schedule_day")
    for col, ddl in _NEW_SCHEDULE_COLUMNS + [
        ("pin_hash", "TEXT"),
        ("pin_enabled", "INTEGER NOT NULL DEFAULT 0"),
    ]:
        if col not in settings_cols:
            conn.execute(f"ALTER TABLE settings ADD COLUMN {col} {ddl}")
    conn.commit()


def init_db():
    conn = get_connection()
    with open(SCHEMA_PATH) as f:
        conn.executescript(f.read())
    conn.commit()
    _migrate(conn)
    conn.close()
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python -m pytest tests/test_db.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/schema.sql backend/db.py tests/test_db.py
git commit -m "Migrate schema for recurring schedules and PIN storage"
```

---

### Task 4: Income routes use schedules

**Files:**
- Modify: `backend/routes/income.py`
- Modify: `backend/routes/profiles.py:29-38` (settings insert uses renamed column)
- Test: `tests/test_routes_income.py`
- Test: `tests/test_routes_profiles_settings.py:8-21` (`test_create_profile_adds_settings_and_general_pot`)

**Interfaces:**
- Consumes: `backend.schedule.normalize_schedule`, `backend.schedule.schedule_from_row`, `backend.schedule.next_occurrence`.
- Produces: income JSON shape `{"id", "name", "amount", "schedule": {...}, "next_date": "YYYY-MM-DD"}`, sorted soonest-`next_date`-first. Task 9 (notice board) and Task 7 (income.js) rely on this exact shape.

- [ ] **Step 1: Rewrite tests/test_routes_income.py**

```python
def _profile_id(client):
    return client.get("/api/profiles").get_json()[0]["id"]


def _monthday(day):
    return {"type": "monthday", "day": day}


def test_create_and_list_income(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/income",
        json={"name": "Salary", "amount": 2500.00, "schedule": _monthday(3)},
    )
    assert resp.status_code == 201
    created = resp.get_json()
    assert created["name"] == "Salary"
    assert created["schedule"]["type"] == "monthday"
    assert created["schedule"]["day"] == 3
    assert "next_date" in created
    assert "id" in created

    resp = client.get(f"/api/profiles/{pid}/income")
    rows = resp.get_json()
    assert len(rows) == 1
    assert rows[0]["amount"] == 2500.00
    assert rows[0]["schedule"]["type"] == "monthday"


def test_update_income(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/income",
        json={"name": "Salary", "amount": 2500.00, "schedule": _monthday(3)},
    ).get_json()

    resp = client.put(
        f"/api/profiles/{pid}/income/{created['id']}",
        json={"name": "Salary", "amount": 1500.00, "schedule": _monthday(3)},
    )
    assert resp.status_code == 200
    rows = client.get(f"/api/profiles/{pid}/income").get_json()
    assert rows[0]["amount"] == 1500.00


def test_update_income_can_change_schedule_type(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/income",
        json={"name": "Salary", "amount": 2500.00, "schedule": _monthday(3)},
    ).get_json()

    resp = client.put(
        f"/api/profiles/{pid}/income/{created['id']}",
        json={
            "name": "Salary", "amount": 2500.00,
            "schedule": {"type": "weekday_ordinal", "weekday": 1, "week_ordinal": -1},
        },
    )
    assert resp.status_code == 200
    rows = client.get(f"/api/profiles/{pid}/income").get_json()
    assert rows[0]["schedule"] == {
        "type": "weekday_ordinal", "day": None, "weekday": 1,
        "week_ordinal": -1, "interval_weeks": None, "anchor_date": None,
    }


def test_delete_income(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/income",
        json={"name": "Salary", "amount": 2500.00, "schedule": _monthday(3)},
    ).get_json()

    resp = client.delete(f"/api/profiles/{pid}/income/{created['id']}")
    assert resp.status_code == 204
    rows = client.get(f"/api/profiles/{pid}/income").get_json()
    assert rows == []


def test_income_scoped_to_profile(client):
    profiles = client.get("/api/profiles").get_json()
    pid_a, pid_b = profiles[0]["id"], profiles[1]["id"]
    client.post(f"/api/profiles/{pid_a}/income", json={"name": "Salary", "amount": 2500.00, "schedule": _monthday(3)})

    assert client.get(f"/api/profiles/{pid_a}/income").get_json() != []
    assert client.get(f"/api/profiles/{pid_b}/income").get_json() == []


def test_income_list_sorted_by_soonest_next_date(client):
    pid = _profile_id(client)
    client.post(f"/api/profiles/{pid}/income", json={"name": "Later", "amount": 100, "schedule": _monthday(28)})
    client.post(f"/api/profiles/{pid}/income", json={"name": "Sooner", "amount": 100, "schedule": _monthday(1)})
    rows = client.get(f"/api/profiles/{pid}/income").get_json()
    assert [r["next_date"] for r in rows] == sorted(r["next_date"] for r in rows)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_routes_income.py -v`
Expected: FAIL — `KeyError: 'pay_day'` inside the current route handlers.

- [ ] **Step 3: Rewrite backend/routes/income.py**

```python
from datetime import date

from flask import Blueprint, jsonify, request

from backend.db import get_connection
from backend import schedule as sched_mod

income_bp = Blueprint("income", __name__)

_COLUMNS = "id, name, amount, schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date"


def _serialize(row):
    sched = sched_mod.schedule_from_row(row)
    next_date = sched_mod.next_occurrence(sched, date.today(), inclusive=True)
    return {
        "id": row["id"], "name": row["name"], "amount": row["amount"],
        "schedule": sched, "next_date": next_date.isoformat(),
    }


@income_bp.route("/api/profiles/<int:profile_id>/income", methods=["GET"])
def list_income(profile_id):
    conn = get_connection()
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM income_sources WHERE profile_id = ? ORDER BY id", (profile_id,)
    ).fetchall()
    conn.close()
    result = [_serialize(row) for row in rows]
    result.sort(key=lambda r: r["next_date"])
    return jsonify(result)


@income_bp.route("/api/profiles/<int:profile_id>/income", methods=["POST"])
def create_income(profile_id):
    data = request.get_json()
    sched = sched_mod.normalize_schedule(data["schedule"])
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO income_sources (profile_id, name, amount, schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (profile_id, data["name"], data["amount"], sched["type"], sched["day"], sched["weekday"],
         sched["week_ordinal"], sched["interval_weeks"], sched["anchor_date"]),
    )
    conn.commit()
    new_id = cursor.lastrowid
    row = conn.execute(f"SELECT {_COLUMNS} FROM income_sources WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return jsonify(_serialize(row)), 201


@income_bp.route("/api/profiles/<int:profile_id>/income/<int:income_id>", methods=["PUT"])
def update_income(profile_id, income_id):
    data = request.get_json()
    sched = sched_mod.normalize_schedule(data["schedule"])
    conn = get_connection()
    conn.execute(
        "UPDATE income_sources SET name = ?, amount = ?, schedule_type = ?, schedule_day = ?, weekday = ?, "
        "week_ordinal = ?, interval_weeks = ?, anchor_date = ? WHERE id = ? AND profile_id = ?",
        (data["name"], data["amount"], sched["type"], sched["day"], sched["weekday"],
         sched["week_ordinal"], sched["interval_weeks"], sched["anchor_date"], income_id, profile_id),
    )
    conn.commit()
    row = conn.execute(f"SELECT {_COLUMNS} FROM income_sources WHERE id = ?", (income_id,)).fetchone()
    conn.close()
    return jsonify(_serialize(row))


@income_bp.route("/api/profiles/<int:profile_id>/income/<int:income_id>", methods=["DELETE"])
def delete_income(profile_id, income_id):
    conn = get_connection()
    conn.execute("DELETE FROM income_sources WHERE id = ? AND profile_id = ?", (income_id, profile_id))
    conn.commit()
    conn.close()
    return "", 204
```

- [ ] **Step 4: Fix the settings insert in profiles.py**

In `backend/routes/profiles.py`, change:

```python
    conn.execute(
        "INSERT INTO settings (profile_id, reset_day, theme) VALUES (?, 3, 'light')",
        (profile_id,),
    )
```

to:

```python
    conn.execute(
        "INSERT INTO settings (profile_id, schedule_day, theme) VALUES (?, 3, 'light')",
        (profile_id,),
    )
```

- [ ] **Step 5: Update test_create_profile_adds_settings_and_general_pot**

In `tests/test_routes_profiles_settings.py`, this assertion (currently
`assert settings == {"reset_day": 3, "theme": "light"}`) will be rewritten in
Task 5 alongside the rest of the settings route tests — leave it failing for
now, Task 5 fixes it.

- [ ] **Step 6: Run tests to verify they pass**

Run: `python -m pytest tests/test_routes_income.py -v`
Expected: PASS (settings tests still fail until Task 5 — that's expected)

- [ ] **Step 7: Commit**

```bash
git add backend/routes/income.py backend/routes/profiles.py tests/test_routes_income.py
git commit -m "Support recurring schedules and next-payday on income routes"
```

---

### Task 5: Settings routes use schedules, plus PIN endpoints

**Files:**
- Modify: `backend/routes/settings.py`
- Modify: `backend/routes/summary.py`
- Test: `tests/test_routes_profiles_settings.py`
- Test: Create `tests/test_routes_pin.py`
- Test: `tests/test_routes_summary.py`

**Interfaces:**
- Consumes: `backend.schedule.normalize_schedule`, `schedule_from_row`, `next_occurrence`; `werkzeug.security.generate_password_hash`, `check_password_hash`.
- Produces: settings GET/PUT response shape `{"schedule": {...}, "theme": str, "pin_enabled": bool, "next_date": "YYYY-MM-DD"}`. PIN routes: `POST/DELETE /api/profiles/<id>/pin`, `POST /api/profiles/<id>/pin/verify`, `POST /api/profiles/<id>/pin/reset`.

- [ ] **Step 1: Rewrite tests/test_routes_profiles_settings.py**

```python
def test_list_profiles_returns_fixture_profiles(client):
    resp = client.get("/api/profiles")
    assert resp.status_code == 200
    names = sorted(p["name"] for p in resp.get_json())
    assert names == ["Profile A", "Profile B"]


def test_list_profiles_includes_pin_enabled_flag(client):
    resp = client.get("/api/profiles")
    assert all(p["pin_enabled"] is False for p in resp.get_json())


def test_create_profile_adds_settings_and_general_pot(client):
    resp = client.post("/api/profiles", json={"name": "New Profile"})
    assert resp.status_code == 201
    profile_id = resp.get_json()["id"]

    names = [p["name"] for p in client.get("/api/profiles").get_json()]
    assert "New Profile" in names

    settings = client.get(f"/api/profiles/{profile_id}/settings").get_json()
    assert settings["schedule"] == {
        "type": "monthday", "day": 3, "weekday": None,
        "week_ordinal": None, "interval_weeks": None, "anchor_date": None,
    }
    assert settings["theme"] == "light"
    assert settings["pin_enabled"] is False
    assert "next_date" in settings

    pots = client.get(f"/api/profiles/{profile_id}/pots").get_json()
    assert [p["name"] for p in pots] == ["General"]


def test_create_profile_requires_name(client):
    resp = client.post("/api/profiles", json={"name": ""})
    assert resp.status_code == 400


def test_create_profile_rejects_duplicate_name(client):
    resp = client.post("/api/profiles", json={"name": "Profile A"})
    assert resp.status_code == 400


def test_delete_profile_removes_it(client):
    created = client.post("/api/profiles", json={"name": "Temp Profile"}).get_json()
    resp = client.delete(f"/api/profiles/{created['id']}")
    assert resp.status_code == 204

    names = [p["name"] for p in client.get("/api/profiles").get_json()]
    assert "Temp Profile" not in names


def test_get_settings_defaults(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.get(f"/api/profiles/{profile_id}/settings")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["schedule"]["type"] == "monthday"
    assert body["schedule"]["day"] == 3
    assert body["theme"] == "light"


def test_update_settings_monthday(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.put(
        f"/api/profiles/{profile_id}/settings",
        json={"schedule": {"type": "monthday", "day": 15}, "theme": "dark"},
    )
    assert resp.status_code == 200
    resp = client.get(f"/api/profiles/{profile_id}/settings")
    body = resp.get_json()
    assert body["schedule"]["day"] == 15
    assert body["theme"] == "dark"


def test_update_settings_weekday_ordinal(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.put(
        f"/api/profiles/{profile_id}/settings",
        json={
            "schedule": {"type": "weekday_ordinal", "weekday": 4, "week_ordinal": 2},
            "theme": "light",
        },
    )
    assert resp.status_code == 200
    body = client.get(f"/api/profiles/{profile_id}/settings").get_json()
    assert body["schedule"] == {
        "type": "weekday_ordinal", "day": None, "weekday": 4,
        "week_ordinal": 2, "interval_weeks": None, "anchor_date": None,
    }
```

```python
# tests/test_routes_pin.py — new file
def _profile_id(client):
    return client.get("/api/profiles").get_json()[0]["id"]


def test_set_pin_enables_it(client):
    pid = _profile_id(client)
    resp = client.post(f"/api/profiles/{pid}/pin", json={"pin": "123456"})
    assert resp.status_code == 200
    assert resp.get_json() == {"pin_enabled": True}
    assert client.get("/api/profiles").get_json()[0]["pin_enabled"] is True


def test_set_pin_rejects_non_six_digit(client):
    pid = _profile_id(client)
    resp = client.post(f"/api/profiles/{pid}/pin", json={"pin": "12"})
    assert resp.status_code == 400
    resp = client.post(f"/api/profiles/{pid}/pin", json={"pin": "abcdef"})
    assert resp.status_code == 400


def test_verify_pin_correct_and_incorrect(client):
    pid = _profile_id(client)
    client.post(f"/api/profiles/{pid}/pin", json={"pin": "123456"})
    assert client.post(f"/api/profiles/{pid}/pin/verify", json={"pin": "123456"}).get_json() == {"ok": True}
    assert client.post(f"/api/profiles/{pid}/pin/verify", json={"pin": "000000"}).get_json() == {"ok": False}


def test_verify_pin_when_not_set(client):
    pid = _profile_id(client)
    assert client.post(f"/api/profiles/{pid}/pin/verify", json={"pin": "123456"}).get_json() == {"ok": False}


def test_clear_pin_disables_it(client):
    pid = _profile_id(client)
    client.post(f"/api/profiles/{pid}/pin", json={"pin": "123456"})
    resp = client.delete(f"/api/profiles/{pid}/pin")
    assert resp.status_code == 204
    assert client.get("/api/profiles").get_json()[0]["pin_enabled"] is False
    assert client.post(f"/api/profiles/{pid}/pin/verify", json={"pin": "123456"}).get_json() == {"ok": False}


def test_reset_pin_requires_configured_key(client, monkeypatch):
    monkeypatch.delenv("PIN_RESET_KEY", raising=False)
    pid = _profile_id(client)
    client.post(f"/api/profiles/{pid}/pin", json={"pin": "123456"})
    resp = client.post(f"/api/profiles/{pid}/pin/reset", json={"reset_key": "anything"})
    assert resp.status_code == 400


def test_reset_pin_with_correct_and_incorrect_key(client, monkeypatch):
    monkeypatch.setenv("PIN_RESET_KEY", "super-secret")
    pid = _profile_id(client)
    client.post(f"/api/profiles/{pid}/pin", json={"pin": "123456"})

    resp = client.post(f"/api/profiles/{pid}/pin/reset", json={"reset_key": "wrong"})
    assert resp.status_code == 403
    assert client.get("/api/profiles").get_json()[0]["pin_enabled"] is True

    resp = client.post(f"/api/profiles/{pid}/pin/reset", json={"reset_key": "super-secret"})
    assert resp.status_code == 200
    assert client.get("/api/profiles").get_json()[0]["pin_enabled"] is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_routes_profiles_settings.py tests/test_routes_pin.py -v`
Expected: FAIL — old settings route returns `{"reset_day", "theme"}` shape; `/pin` routes don't exist (404).

- [ ] **Step 3: Rewrite backend/routes/settings.py**

```python
import os
import re
from datetime import date

from flask import Blueprint, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from backend.db import get_connection
from backend import schedule as sched_mod

settings_bp = Blueprint("settings", __name__)

_PIN_PATTERN = re.compile(r"\d{6}")
_COLUMNS = "schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date, theme, pin_enabled"


@settings_bp.route("/api/profiles/<int:profile_id>/settings", methods=["GET"])
def get_settings(profile_id):
    conn = get_connection()
    row = conn.execute(f"SELECT {_COLUMNS} FROM settings WHERE profile_id = ?", (profile_id,)).fetchone()
    conn.close()
    sched = sched_mod.schedule_from_row(row)
    next_date = sched_mod.next_occurrence(sched, date.today(), inclusive=True)
    return jsonify({
        "schedule": sched, "theme": row["theme"],
        "pin_enabled": bool(row["pin_enabled"]), "next_date": next_date.isoformat(),
    })


@settings_bp.route("/api/profiles/<int:profile_id>/settings", methods=["PUT"])
def update_settings(profile_id):
    data = request.get_json()
    sched = sched_mod.normalize_schedule(data["schedule"])
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET schedule_type = ?, schedule_day = ?, weekday = ?, week_ordinal = ?, "
        "interval_weeks = ?, anchor_date = ?, theme = ? WHERE profile_id = ?",
        (sched["type"], sched["day"], sched["weekday"], sched["week_ordinal"],
         sched["interval_weeks"], sched["anchor_date"], data["theme"], profile_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"schedule": sched, "theme": data["theme"]})


@settings_bp.route("/api/profiles/<int:profile_id>/pin", methods=["POST"])
def set_pin(profile_id):
    pin = (request.get_json() or {}).get("pin", "")
    if not _PIN_PATTERN.fullmatch(pin):
        return jsonify({"error": "pin must be exactly 6 digits"}), 400
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET pin_hash = ?, pin_enabled = 1 WHERE profile_id = ?",
        (generate_password_hash(pin), profile_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"pin_enabled": True})


@settings_bp.route("/api/profiles/<int:profile_id>/pin", methods=["DELETE"])
def clear_pin(profile_id):
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET pin_hash = NULL, pin_enabled = 0 WHERE profile_id = ?", (profile_id,)
    )
    conn.commit()
    conn.close()
    return "", 204


@settings_bp.route("/api/profiles/<int:profile_id>/pin/verify", methods=["POST"])
def verify_pin(profile_id):
    pin = (request.get_json() or {}).get("pin", "")
    conn = get_connection()
    row = conn.execute("SELECT pin_hash FROM settings WHERE profile_id = ?", (profile_id,)).fetchone()
    conn.close()
    ok = bool(row["pin_hash"]) and check_password_hash(row["pin_hash"], pin)
    return jsonify({"ok": ok})


@settings_bp.route("/api/profiles/<int:profile_id>/pin/reset", methods=["POST"])
def reset_pin(profile_id):
    reset_key = (request.get_json() or {}).get("reset_key", "")
    expected = os.environ.get("PIN_RESET_KEY")
    if not expected:
        return jsonify({"error": "PIN reset is not configured on this server"}), 400
    if reset_key != expected:
        return jsonify({"error": "incorrect reset key"}), 403
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET pin_hash = NULL, pin_enabled = 0 WHERE profile_id = ?", (profile_id,)
    )
    conn.commit()
    conn.close()
    return jsonify({"pin_enabled": False})
```

- [ ] **Step 4: Update profiles.py to expose pin_enabled in the list**

In `backend/routes/profiles.py`, change `list_profiles`:

```python
@profiles_bp.route("/api/profiles", methods=["GET"])
def list_profiles():
    conn = get_connection()
    rows = conn.execute(
        "SELECT p.id, p.name, COALESCE(s.pin_enabled, 0) AS pin_enabled "
        "FROM profiles p LEFT JOIN settings s ON s.profile_id = p.id ORDER BY p.id"
    ).fetchall()
    conn.close()
    return jsonify([{"id": r["id"], "name": r["name"], "pin_enabled": bool(r["pin_enabled"])} for r in rows])
```

- [ ] **Step 5: Update backend/routes/summary.py to use the schedule engine**

Replace the settings query and `days_remaining` call:

```python
    settings_row = conn.execute(
        "SELECT schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date "
        "FROM settings WHERE profile_id = ?", (profile_id,)
    ).fetchone()
    conn.close()

    income_sources = [dict(r) for r in income_rows]
    line_items = [dict(r) for r in item_rows]
    income = calc.total_income(income_sources)
    used_amount = calc.used(line_items)

    buckets = {}
    for bucket in BUCKETS:
        target = calc.bucket_target(income, bucket)
        actual = calc.bucket_actual(line_items, bucket)
        buckets[bucket] = {
            "target": round(target, 2),
            "actual": round(actual, 2),
            "pct": round(calc.bucket_actual_pct(actual, income), 4),
            "available": round(calc.available_to_spend(target, actual), 2),
        }

    reset_schedule = schedule_mod.schedule_from_row(settings_row)
    next_reset = schedule_mod.next_occurrence(reset_schedule, date.today(), inclusive=False)
    remaining = calc.days_remaining(date.today(), next_reset)
    wants_burn = calc.burn_rate(buckets["wants"]["available"], remaining)
```

Add `from backend import schedule as schedule_mod` to the imports at the top of `backend/routes/summary.py`.

- [ ] **Step 6: Update tests/test_routes_summary.py income payloads**

Both `client.post(f"/api/profiles/{pid}/income", json={"name": "UC", "amount": 1000, "pay_day": 3})` calls
become `json={"name": "UC", "amount": 1000, "schedule": {"type": "monthday", "day": 3}}`.

- [ ] **Step 7: Run tests to verify they pass**

Run: `python -m pytest tests/test_routes_profiles_settings.py tests/test_routes_pin.py tests/test_routes_summary.py -v`
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add backend/routes/settings.py backend/routes/profiles.py backend/routes/summary.py tests/test_routes_profiles_settings.py tests/test_routes_pin.py tests/test_routes_summary.py
git commit -m "Add schedule support and PIN endpoints to settings routes"
```

---

### Task 6: Fix CSV routes for the renamed column (no behavior change)

**Files:**
- Modify: `backend/routes/csv_io.py:37-38,65`
- Test: `tests/test_routes_csv.py`, `tests/test_csv.py` (run only, no changes expected)

**Interfaces:**
- Consumes: nothing new. `csv_format.py`'s internal `pay_day` dict key is untouched — only the two raw SQL statements referencing the old `pay_day` column name change.

- [ ] **Step 1: Run the existing CSV tests to confirm they currently fail**

Run: `python -m pytest tests/test_routes_csv.py tests/test_csv.py -v`
Expected: FAIL on the routes that hit `income_sources.pay_day`, since that column no longer exists (`sqlite3.OperationalError: no such column: pay_day`). `test_csv.py` (pure `csv_format.py` parsing, no DB) should still PASS.

- [ ] **Step 2: Fix backend/routes/csv_io.py**

In `commit_csv`, change:

```python
            conn.execute(
                "INSERT INTO income_sources (profile_id, name, amount, pay_day) VALUES (?, ?, ?, ?)",
                (profile_id, row["name"], row["amount"], row["pay_day"]),
            )
```

to:

```python
            conn.execute(
                "INSERT INTO income_sources (profile_id, name, amount, schedule_type, schedule_day) VALUES (?, ?, ?, 'monthday', ?)",
                (profile_id, row["name"], row["amount"], row["pay_day"]),
            )
```

In `export_csv`, change:

```python
    income_sources = [dict(r) for r in conn.execute(
        "SELECT name, amount, pay_day FROM income_sources WHERE profile_id = ?", (profile_id,)
    ).fetchall()]
```

to:

```python
    income_sources = [dict(r) for r in conn.execute(
        "SELECT name, amount, schedule_day AS pay_day FROM income_sources WHERE profile_id = ?", (profile_id,)
    ).fetchall()]
```

(The `AS pay_day` alias keeps `csv_format.export_profile` — which reads `src["pay_day"]` — unchanged. Non-monthday income sources will export whatever `schedule_day` holds, which is `NULL`; this matches the "CSV is out of scope" call in the spec and is fine since CSV predates recurring schedules.)

- [ ] **Step 3: Run tests to verify they pass**

Run: `python -m pytest tests/test_routes_csv.py tests/test_csv.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add backend/routes/csv_io.py
git commit -m "Update CSV routes for the schedule_day column rename"
```

---

### Task 7: Full backend test suite passes

**Files:** none (verification task)

- [ ] **Step 1: Run the entire backend test suite**

Run: `python -m pytest -v`
Expected: PASS, all tests green.

- [ ] **Step 2: If anything fails, fix it and re-run until green.** Do not proceed to frontend work with a red suite.

---

### Task 8: Shared frontend schedule module

**Files:**
- Create: `frontend/js/schedule.js`

**Interfaces:**
- Produces: `renderScheduleFields(container: HTMLElement, existing: object|null)`, `readScheduleFields(container: HTMLElement) -> object`, `describeSchedule(schedule: object) -> string`, `ordinal(n: number) -> string`. Tasks 9, 10, 11 import these.
- Consumes: nothing (pure DOM + data).

- [ ] **Step 1: Write frontend/js/schedule.js**

```js
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const ORDINAL_LABELS = { 1: "1st", 2: "2nd", 3: "3rd", 4: "4th", "-1": "Last" };

export function ordinal(n) {
  const v = n % 100;
  if (v >= 11 && v <= 13) return `${n}th`;
  switch (n % 10) {
    case 1: return `${n}st`;
    case 2: return `${n}nd`;
    case 3: return `${n}rd`;
    default: return `${n}th`;
  }
}

function jsDayToMondayFirst(jsDay) {
  return (jsDay + 6) % 7;
}

export function renderScheduleFields(container, existing) {
  const sched = existing || { type: "monthday", day: 1 };
  container.innerHTML = `
    <label>Repeats
      <select id="sched-type">
        <option value="monthday">Day of month</option>
        <option value="weekday_ordinal">Nth / last weekday of month</option>
        <option value="interval_weeks">Every N weeks</option>
      </select>
    </label>
    <div id="sched-fields"></div>
  `;
  const select = container.querySelector("#sched-type");
  select.value = sched.type;
  const fieldsDiv = container.querySelector("#sched-fields");

  function draw(type, values) {
    if (type === "monthday") {
      fieldsDiv.innerHTML = `
        <label>Day of month<input id="sched-day" type="number" min="1" max="31" value="${values.day ?? 1}"></label>
      `;
    } else if (type === "weekday_ordinal") {
      const weekOrdinal = values.week_ordinal ?? 1;
      const weekday = values.weekday ?? 0;
      fieldsDiv.innerHTML = `
        <label>Which<select id="sched-ordinal">
          ${[1, 2, 3, 4, -1].map((o) => `<option value="${o}" ${o === weekOrdinal ? "selected" : ""}>${ORDINAL_LABELS[o]}</option>`).join("")}
        </select></label>
        <label>Weekday<select id="sched-weekday">
          ${WEEKDAYS.map((w, i) => `<option value="${i}" ${i === weekday ? "selected" : ""}>${w}</option>`).join("")}
        </select></label>
      `;
    } else {
      fieldsDiv.innerHTML = `
        <label>Every<input id="sched-interval" type="number" min="1" value="${values.interval_weeks ?? 4}"> weeks</label>
        <label>Starting on<input id="sched-anchor" type="date" value="${values.anchor_date ?? ""}"></label>
      `;
    }
  }

  draw(sched.type, sched);
  select.addEventListener("change", () => draw(select.value, {}));
}

export function readScheduleFields(container) {
  const type = container.querySelector("#sched-type").value;
  if (type === "monthday") {
    return { type, day: parseInt(container.querySelector("#sched-day").value, 10) };
  }
  if (type === "weekday_ordinal") {
    return {
      type,
      week_ordinal: parseInt(container.querySelector("#sched-ordinal").value, 10),
      weekday: parseInt(container.querySelector("#sched-weekday").value, 10),
    };
  }
  return {
    type,
    interval_weeks: parseInt(container.querySelector("#sched-interval").value, 10),
    anchor_date: container.querySelector("#sched-anchor").value,
  };
}

export function describeSchedule(schedule) {
  if (schedule.type === "monthday") {
    return `${ordinal(schedule.day)} of every month`;
  }
  if (schedule.type === "weekday_ordinal") {
    const label = schedule.week_ordinal === -1 ? "Last" : ordinal(schedule.week_ordinal);
    return `${label} ${WEEKDAYS[schedule.weekday]} of every month`;
  }
  const weekday = schedule.weekday ?? jsDayToMondayFirst(new Date(`${schedule.anchor_date}T00:00:00`).getDay());
  return `Every ${WEEKDAYS[weekday]}, every ${schedule.interval_weeks} weeks`;
}
```

- [ ] **Step 2: Manual check (no automated JS test runner in this project)**

Not runnable standalone; verified in Tasks 9-11 when wired into the actual UI.

- [ ] **Step 3: Commit**

```bash
git add frontend/js/schedule.js
git commit -m "Add shared schedule picker/description module"
```

---

### Task 9: Income UI uses the schedule module and shows next payday

**Files:**
- Modify: `frontend/js/income.js`
- Modify: `frontend/js/api.js` (income functions already point at the right URLs — only need to confirm callers now send `schedule` instead of `pay_day`, no signature change needed)

**Interfaces:**
- Consumes: `schedule.js`'s `renderScheduleFields`, `readScheduleFields`, `describeSchedule`.

- [ ] **Step 1: Rewrite frontend/js/income.js**

```js
import * as api from "./api.js";
import { notifyChange, escapeHtml } from "./state.js";
import { openModal, closeModal } from "./modal.js";
import { renderScheduleFields, readScheduleFields, describeSchedule } from "./schedule.js";

function formatNextDate(isoDate) {
  return new Date(`${isoDate}T00:00:00`).toLocaleDateString("en-GB", {
    weekday: "short", day: "numeric", month: "short",
  });
}

export async function renderIncome(profileId) {
  const container = document.getElementById("income-card");
  const income = await api.getIncome(profileId);
  const total = income.reduce((sum, src) => sum + src.amount, 0);

  container.innerHTML = `
    <h2>Income</h2>
    <div class="income-total">£${total.toFixed(2)}</div>
    <div class="income-list" id="income-list"></div>
    <button class="add-button" id="add-income">+ Add income source</button>
  `;

  const list = container.querySelector("#income-list");
  income.forEach((src) => {
    const row = document.createElement("div");
    row.className = "income-row";
    row.innerHTML = `
      <span class="income-name">
        📅 ${escapeHtml(src.name)}
        <span class="income-schedule">${describeSchedule(src.schedule)}</span>
        <span class="income-next">Next: ${formatNextDate(src.next_date)}</span>
      </span>
      <span class="income-amount">£${src.amount.toFixed(2)}</span>
    `;
    row.addEventListener("click", () => openIncomeModal(profileId, src));
    list.appendChild(row);
  });

  container.querySelector("#add-income").addEventListener("click", () => openIncomeModal(profileId, null));
}

function openIncomeModal(profileId, existing) {
  openModal(
    `
      <h3>${existing ? "Edit" : "Add"} income source</h3>
      <label>Name<input id="income-name" value="${existing ? escapeHtml(existing.name) : ""}"></label>
      <label>Amount (£)<input id="income-amount" type="number" step="0.01" value="${existing ? existing.amount : ""}"></label>
      <div id="income-schedule-fields"></div>
      <div class="modal-actions">
        ${existing ? '<button class="danger-button" id="income-delete">Delete</button>' : ""}
        <button class="secondary-button" id="income-cancel">Cancel</button>
        <button class="primary-button" id="income-save">Save</button>
      </div>
    `,
    (body) => {
      renderScheduleFields(body.querySelector("#income-schedule-fields"), existing ? existing.schedule : null);

      body.querySelector("#income-cancel").addEventListener("click", closeModal);
      if (existing) {
        body.querySelector("#income-delete").addEventListener("click", async () => {
          await api.deleteIncome(profileId, existing.id);
          closeModal();
          notifyChange();
        });
      }
      body.querySelector("#income-save").addEventListener("click", async () => {
        const data = {
          name: body.querySelector("#income-name").value.trim(),
          amount: parseFloat(body.querySelector("#income-amount").value),
          schedule: readScheduleFields(body.querySelector("#income-schedule-fields")),
        };
        if (existing) {
          await api.updateIncome(profileId, existing.id, data);
        } else {
          await api.createIncome(profileId, data);
        }
        closeModal();
        notifyChange();
      });
    }
  );
}
```

- [ ] **Step 2: Add CSS for the new income row lines**

Append to `frontend/css/style.css`:

```css
.income-schedule, .income-next {
  display: block;
  font-size: 0.8em;
  color: var(--text-muted, #888);
}
```

(Check `frontend/css/style.css` for an existing muted-text variable name before adding a new one — reuse it if one already exists instead of inventing `--text-muted`.)

- [ ] **Step 3: Commit**

```bash
git add frontend/js/income.js frontend/css/style.css
git commit -m "Wire income UI to recurring schedules and next-payday display"
```

---

### Task 10: Settings UI uses the schedule module, adds PIN lock section

**Files:**
- Modify: `frontend/js/settings.js`
- Modify: `frontend/js/api.js`

**Interfaces:**
- Consumes: `schedule.js`'s `renderScheduleFields`, `readScheduleFields`.
- Produces: `api.setPin(profileId, pin)`, `api.clearPin(profileId)`, `api.verifyPin(profileId, pin)`, `api.resetPin(profileId, resetKey)` — consumed by Task 11.

- [ ] **Step 1: Add PIN functions to frontend/js/api.js**

Append:

```js
export function setPin(profileId, pin) {
  return request(`/api/profiles/${profileId}/pin`, { method: "POST", body: JSON.stringify({ pin }) });
}

export function clearPin(profileId) {
  return request(`/api/profiles/${profileId}/pin`, { method: "DELETE" });
}

export function verifyPin(profileId, pin) {
  return request(`/api/profiles/${profileId}/pin/verify`, { method: "POST", body: JSON.stringify({ pin }) });
}

export function resetPin(profileId, resetKey) {
  return request(`/api/profiles/${profileId}/pin/reset`, { method: "POST", body: JSON.stringify({ reset_key: resetKey }) });
}
```

- [ ] **Step 2: Rewrite frontend/js/settings.js**

```js
import * as api from "./api.js";
import { getProfile, escapeHtml } from "./state.js";
import { openModal, closeModal } from "./modal.js";
import { renderScheduleFields, readScheduleFields } from "./schedule.js";

function formatNextDate(isoDate) {
  return new Date(`${isoDate}T00:00:00`).toLocaleDateString("en-GB", {
    weekday: "short", day: "numeric", month: "short",
  });
}

export async function renderSettings(profileId, onProfileDeleted) {
  const container = document.getElementById("settings-card");
  const dangerZone = document.getElementById("danger-zone-card");
  const settings = await api.getSettings(profileId);

  container.innerHTML = `
    <h2>Settings</h2>
    <div id="reset-schedule-fields"></div>
    <p class="summary-sub">Next reset: ${formatNextDate(settings.next_date)}</p>
    <p class="summary-sub">Used to count down the wants spend-down shown on the dashboard.</p>
    <button class="primary-button" id="save-settings">Save</button>
    <div id="settings-feedback"></div>
    <p class="summary-sub">Theme follows the toggle in the header and is remembered on this device.</p>

    <h3>PIN lock</h3>
    <label class="pin-toggle-row">
      <input type="checkbox" id="pin-enabled-toggle" ${settings.pin_enabled ? "checked" : ""}>
      Require a 6-digit PIN to open this profile
    </label>
    <div id="pin-change-fields" class="${settings.pin_enabled ? "" : "hidden"}">
      <label>New PIN<input id="pin-new" type="password" inputmode="numeric" maxlength="6"></label>
      <label>Confirm PIN<input id="pin-confirm" type="password" inputmode="numeric" maxlength="6"></label>
      <button class="secondary-button" id="pin-save">Save PIN</button>
    </div>
    <div id="pin-feedback"></div>
  `;

  renderScheduleFields(container.querySelector("#reset-schedule-fields"), settings.schedule);

  const feedback = container.querySelector("#settings-feedback");
  container.querySelector("#save-settings").addEventListener("click", async () => {
    const schedule = readScheduleFields(container.querySelector("#reset-schedule-fields"));
    try {
      await api.updateSettings(profileId, { schedule, theme: settings.theme });
      feedback.innerHTML = '<div class="feedback-banner green">Saved.</div>';
    } catch (err) {
      feedback.innerHTML = '<div class="feedback-banner red">Could not save. Try again.</div>';
    }
  });

  const pinFields = container.querySelector("#pin-change-fields");
  const pinFeedback = container.querySelector("#pin-feedback");
  container.querySelector("#pin-enabled-toggle").addEventListener("change", async (e) => {
    if (e.target.checked) {
      pinFields.classList.remove("hidden");
    } else {
      await api.clearPin(profileId);
      pinFields.classList.add("hidden");
      pinFeedback.innerHTML = '<div class="feedback-banner green">PIN removed.</div>';
    }
  });

  container.querySelector("#pin-save").addEventListener("click", async () => {
    const pin = container.querySelector("#pin-new").value;
    const confirm = container.querySelector("#pin-confirm").value;
    if (!/^\d{6}$/.test(pin)) {
      pinFeedback.innerHTML = '<div class="feedback-banner red">PIN must be exactly 6 digits.</div>';
      return;
    }
    if (pin !== confirm) {
      pinFeedback.innerHTML = '<div class="feedback-banner red">PINs do not match.</div>';
      return;
    }
    await api.setPin(profileId, pin);
    pinFeedback.innerHTML = '<div class="feedback-banner green">PIN saved.</div>';
  });

  dangerZone.innerHTML = `
    <details>
      <summary>Danger zone</summary>
      <p class="summary-sub">Permanently deletes this profile and all of its data. Cannot be undone.</p>
      <button class="danger-button" id="delete-profile">Delete this profile</button>
    </details>
  `;

  dangerZone.querySelector("#delete-profile").addEventListener("click", () => {
    const profile = getProfile();
    const name = profile ? escapeHtml(profile.name) : "this profile";
    openModal(
      `
        <h3>Delete ${name}?</h3>
        <p class="summary-sub">This permanently deletes ${name} and all of its income, bills,
          wants, savings, and pots. This cannot be undone.</p>
        <div class="modal-actions">
          <button class="secondary-button" id="delete-cancel">Cancel</button>
          <button class="danger-button" id="delete-confirm">Delete profile</button>
        </div>
      `,
      (body) => {
        body.querySelector("#delete-cancel").addEventListener("click", closeModal);
        body.querySelector("#delete-confirm").addEventListener("click", async () => {
          await api.deleteProfile(profileId);
          closeModal();
          onProfileDeleted();
        });
      }
    );
  });
}
```

- [ ] **Step 3: Add CSS for the PIN section**

Append to `frontend/css/style.css`:

```css
.pin-toggle-row {
  display: flex;
  align-items: center;
  gap: 0.5em;
}

#pin-change-fields.hidden {
  display: none;
}
```

- [ ] **Step 4: Commit**

```bash
git add frontend/js/settings.js frontend/js/api.js frontend/css/style.css
git commit -m "Add PIN lock controls and schedule picker to Settings"
```

---

### Task 11: Profile picker PIN gate + PIN-at-creation

**Files:**
- Modify: `frontend/js/dashboard.js`
- Modify: `frontend/index.html` (lock icon needs no new markup — built inline in JS like other icons in this file's pattern, but check existing SVG icon style in `index.html` header buttons to match stroke width etc.)
- Modify: `frontend/css/style.css`

**Interfaces:**
- Consumes: `api.verifyPin`, `api.resetPin`, `api.setPin` from Task 10.

- [ ] **Step 1: Rewrite the profile-picker and add-profile sections of frontend/js/dashboard.js**

Replace `showProfilePicker` and `openAddProfileModal`:

```js
async function showProfilePicker() {
  const picker = document.getElementById("profile-picker");
  const choice = document.getElementById("profile-choice");
  const profiles = await api.getProfiles();
  choice.innerHTML = "";
  profiles.forEach((profile) => {
    const button = document.createElement("button");
    button.textContent = profile.pin_enabled ? `🔒 ${profile.name}` : profile.name;
    button.addEventListener("click", () => {
      if (profile.pin_enabled) {
        openPinEntryModal(profile);
      } else {
        enterProfile(profile);
      }
    });
    choice.appendChild(button);
  });
  const addButton = document.createElement("button");
  addButton.className = "profile-add-button";
  addButton.setAttribute("aria-label", "Add profile");
  addButton.textContent = "+";
  addButton.addEventListener("click", openAddProfileModal);
  choice.appendChild(addButton);
  picker.classList.remove("hidden");
}

function enterProfile(profile) {
  setProfile(profile.id, profile.name);
  document.getElementById("profile-picker").classList.add("hidden");
  startDashboard(profile.id, profile.name);
}

function openPinEntryModal(profile) {
  openModal(
    `
      <h3>Enter PIN for ${profile.name}</h3>
      <label>6-digit PIN<input id="pin-entry" type="password" inputmode="numeric" maxlength="6" autofocus></label>
      <div id="pin-entry-feedback"></div>
      <div class="modal-actions">
        <button class="secondary-button" id="pin-entry-cancel">Cancel</button>
        <button class="primary-button" id="pin-entry-submit">Unlock</button>
      </div>
      <p class="summary-sub"><a href="#" id="pin-forgot-link">Forgot PIN?</a></p>
    `,
    (body) => {
      const feedback = body.querySelector("#pin-entry-feedback");
      body.querySelector("#pin-entry-cancel").addEventListener("click", closeModal);
      body.querySelector("#pin-entry-submit").addEventListener("click", async () => {
        const pin = body.querySelector("#pin-entry").value;
        const result = await api.verifyPin(profile.id, pin);
        if (result.ok) {
          closeModal();
          enterProfile(profile);
        } else {
          feedback.innerHTML = '<div class="feedback-banner red">Incorrect PIN.</div>';
        }
      });
      body.querySelector("#pin-forgot-link").addEventListener("click", (e) => {
        e.preventDefault();
        openPinResetModal(profile);
      });
    }
  );
}

function openPinResetModal(profile) {
  openModal(
    `
      <h3>Reset PIN for ${profile.name}</h3>
      <p class="summary-sub">Enter the admin reset key configured for this server.</p>
      <label>Reset key<input id="pin-reset-key" type="password"></label>
      <div id="pin-reset-feedback"></div>
      <div class="modal-actions">
        <button class="secondary-button" id="pin-reset-cancel">Cancel</button>
        <button class="primary-button" id="pin-reset-submit">Reset PIN</button>
      </div>
    `,
    (body) => {
      const feedback = body.querySelector("#pin-reset-feedback");
      body.querySelector("#pin-reset-cancel").addEventListener("click", closeModal);
      body.querySelector("#pin-reset-submit").addEventListener("click", async () => {
        const resetKey = body.querySelector("#pin-reset-key").value;
        try {
          await api.resetPin(profile.id, resetKey);
          closeModal();
          enterProfile(profile);
        } catch (err) {
          feedback.innerHTML = `<div class="feedback-banner red">${err.message}</div>`;
        }
      });
    }
  );
}

function openAddProfileModal() {
  openModal(
    `
      <h3>Add profile</h3>
      <label>Name<input id="new-profile-name"></label>
      <label class="pin-toggle-row"><input type="checkbox" id="new-profile-pin-toggle"> Set a 6-digit PIN</label>
      <div id="new-profile-pin-fields" class="hidden">
        <label>PIN<input id="new-profile-pin" type="password" inputmode="numeric" maxlength="6"></label>
        <label>Confirm PIN<input id="new-profile-pin-confirm" type="password" inputmode="numeric" maxlength="6"></label>
      </div>
      <div id="new-profile-feedback"></div>
      <div class="modal-actions">
        <button class="secondary-button" id="new-profile-cancel">Cancel</button>
        <button class="primary-button" id="new-profile-save">Save</button>
      </div>
    `,
    (body) => {
      const pinFields = body.querySelector("#new-profile-pin-fields");
      const feedback = body.querySelector("#new-profile-feedback");
      body.querySelector("#new-profile-pin-toggle").addEventListener("change", (e) => {
        pinFields.classList.toggle("hidden", !e.target.checked);
      });
      body.querySelector("#new-profile-cancel").addEventListener("click", closeModal);
      body.querySelector("#new-profile-save").addEventListener("click", async () => {
        const name = body.querySelector("#new-profile-name").value.trim();
        if (!name) return;
        const wantsPin = body.querySelector("#new-profile-pin-toggle").checked;
        let pin = null;
        if (wantsPin) {
          pin = body.querySelector("#new-profile-pin").value;
          const confirm = body.querySelector("#new-profile-pin-confirm").value;
          if (!/^\d{6}$/.test(pin)) {
            feedback.innerHTML = '<div class="feedback-banner red">PIN must be exactly 6 digits.</div>';
            return;
          }
          if (pin !== confirm) {
            feedback.innerHTML = '<div class="feedback-banner red">PINs do not match.</div>';
            return;
          }
        }
        const created = await api.createProfile(name);
        if (wantsPin) {
          await api.setPin(created.id, pin);
        }
        closeModal();
        showProfilePicker();
      });
    }
  );
}
```

`enterProfile` replaces the inline body that used to be directly in the
profile-choice button's click handler — `returnToPicker`'s call to
`showProfilePicker()` and the `DOMContentLoaded` handler's `startDashboard`
call for a saved profile are unaffected, but note: **a saved profile
restored from `localStorage` on page reload must also be PIN-gated** per the
design (every entry re-prompts). Update the bottom of the file:

```js
document.addEventListener("DOMContentLoaded", async () => {
  initTheme();
  wireNav();
  onChange(refreshDashboard);

  const saved = getProfile();
  if (saved) {
    const profiles = await api.getProfiles();
    const match = profiles.find((p) => p.id === saved.id);
    if (match && match.pin_enabled) {
      clearProfile();
      await showProfilePicker();
      openPinEntryModal(match);
    } else if (match) {
      startDashboard(saved.id, saved.name);
    } else {
      clearProfile();
      await showProfilePicker();
    }
  } else {
    await showProfilePicker();
  }
});
```

- [ ] **Step 2: Add CSS for the hidden PIN fields on the add-profile modal**

Reuse the `.hidden` class already used elsewhere in this project (check
`frontend/css/style.css` for its definition — it's already used on
`#budget-view` etc. in `index.html`, so no new CSS should be needed here).

- [ ] **Step 3: Commit**

```bash
git add frontend/js/dashboard.js
git commit -m "Add PIN entry, PIN reset, and PIN-at-creation to the profile picker"
```

---

### Task 12: Dashboard notice board

**Files:**
- Create: `frontend/js/notice-board.js`
- Modify: `frontend/index.html`
- Modify: `frontend/js/dashboard.js`
- Modify: `frontend/css/style.css`

**Interfaces:**
- Consumes: `api.getIncome(profileId)` (already returns `next_date`, sorted soonest-first, from Task 4).

- [ ] **Step 1: Add the card to frontend/index.html**

In the `dashboard-view` `<main>` block, add a new section before `burn-calc-card`:

```html
  <main id="dashboard-view">
    <section class="card summary-strip" id="summary-strip"></section>
    <section class="card" id="notice-board-card"></section>
    <section class="card" id="burn-calc-card"></section>
  </main>
```

- [ ] **Step 2: Write frontend/js/notice-board.js**

```js
import * as api from "./api.js";
import { escapeHtml } from "./state.js";

function formatNextDate(isoDate) {
  return new Date(`${isoDate}T00:00:00`).toLocaleDateString("en-GB", {
    weekday: "short", day: "numeric", month: "short",
  });
}

export async function renderNoticeBoard(profileId) {
  const container = document.getElementById("notice-board-card");
  const income = await api.getIncome(profileId);

  if (income.length === 0) {
    container.innerHTML = `<h2>Upcoming</h2><p class="placeholder-message">Add an income source to see upcoming paydays.</p>`;
    return;
  }

  container.innerHTML = `
    <h2>Upcoming</h2>
    <div class="notice-board-list">
      ${income.map((src) => `
        <div class="notice-board-row">
          <span>${escapeHtml(src.name)}</span>
          <span>${formatNextDate(src.next_date)}</span>
        </div>
      `).join("")}
    </div>
  `;
}
```

- [ ] **Step 3: Wire it into frontend/js/dashboard.js**

Add the import:

```js
import { renderNoticeBoard } from "./notice-board.js";
```

Update `refreshDashboard`:

```js
async function refreshDashboard() {
  if (!currentProfileId) return;
  await Promise.all([
    renderIncome(currentProfileId),
    renderBuckets(currentProfileId),
    renderPots(currentProfileId),
    renderNoticeBoard(currentProfileId),
  ]);
}
```

- [ ] **Step 4: Add CSS for the notice board list**

Append to `frontend/css/style.css`:

```css
.notice-board-list {
  display: flex;
  flex-direction: column;
  gap: 0.5em;
}

.notice-board-row {
  display: flex;
  justify-content: space-between;
}
```

- [ ] **Step 5: Commit**

```bash
git add frontend/index.html frontend/js/notice-board.js frontend/js/dashboard.js frontend/css/style.css
git commit -m "Add upcoming-paydays notice board to the dashboard"
```

---

### Task 13: Config docs for PIN_RESET_KEY, full suite re-run, manual smoke test

**Files:**
- Modify: `docker-compose.override.yml.example`
- Modify: `README.md`

- [ ] **Step 1: Document PIN_RESET_KEY**

Check the existing format of `docker-compose.override.yml.example` and add
an `environment:` entry (or extend the existing one) with:

```yaml
      PIN_RESET_KEY: change-this-to-your-own-secret
```

Add a corresponding line to `README.md`'s configuration/env-var section
(match its existing structure) explaining: required for the "Forgot PIN?"
recovery flow; if unset, that flow returns an error and PINs can only be
cleared by direct DB edit.

- [ ] **Step 2: Run the full backend suite one more time**

Run: `python -m pytest -v`
Expected: PASS, all tests green.

- [ ] **Step 3: Start the app and smoke test manually in a browser**

Run: `docker compose up --build` (or however this project's `run` pattern
starts it — check for a project-specific run skill/script first).

Manually verify:
- Create a new profile with a PIN, confirm mismatch/short-PIN validation.
- Log out (switch profile), confirm the PIN prompt appears, wrong PIN
  rejected, correct PIN enters.
- "Forgot PIN?" flow with `PIN_RESET_KEY` set in the environment.
- Add an income source with each of the three schedule types, confirm the
  row shows the right description and "Next: ..." date.
- Change the reset-cycle schedule in Settings, confirm "Next reset: ..."
  updates.
- Confirm the dashboard "Upcoming" card lists all income sources soonest
  first.
- CSV export/import still round-trips a monthday income source correctly.

- [ ] **Step 4: Commit**

```bash
git add docker-compose.override.yml.example README.md
git commit -m "Document PIN_RESET_KEY configuration"
```
