import sqlite3

from backend.db import get_connection, init_db


def test_init_db_creates_empty_schema(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    init_db()
    conn = get_connection()

    rows = conn.execute("SELECT name, kind FROM profiles").fetchall()
    assert [(r["name"], r["kind"]) for r in rows] == [("Household", "household")]

    conn.close()


def test_init_db_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    init_db()
    init_db()
    conn = get_connection()
    count = conn.execute("SELECT COUNT(*) AS n FROM profiles").fetchone()["n"]
    assert count == 1
    conn.close()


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
        CREATE TABLE line_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id INTEGER NOT NULL,
            bucket TEXT NOT NULL,
            name TEXT NOT NULL,
            amount REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'normal'
        );
        INSERT INTO profiles (id, name) VALUES (1, 'Existing');
        INSERT INTO income_sources (profile_id, name, amount, pay_day) VALUES (1, 'Salary', 2500.0, 3);
        INSERT INTO settings (profile_id, reset_day, theme) VALUES (1, 3, 'dark');
        INSERT INTO line_items (profile_id, bucket, name, amount, status) VALUES (1, 'needs', 'Rent', 900.0, 'normal');
        """
    )
    conn.commit()
    conn.close()

    monkeypatch.setenv("DB_PATH", str(db_path))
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
    assert settings_row["needs_pct"] == 0.5
    assert settings_row["wants_pct"] == 0.3
    assert settings_row["savings_pct"] == 0.2
    assert settings_row["needs_label"] == "Needs"
    assert settings_row["wants_label"] == "Wants"
    assert settings_row["savings_label"] == "Savings"

    conn = get_connection()
    income_cols = {row["name"]: row["notnull"] for row in conn.execute("PRAGMA table_info(income_sources)")}
    settings_col_info = {row["name"]: row["notnull"] for row in conn.execute("PRAGMA table_info(settings)")}
    conn.close()
    assert income_cols["schedule_day"] == 0
    assert settings_col_info["schedule_day"] == 0

    conn = get_connection()
    line_item_row = conn.execute("SELECT * FROM line_items WHERE profile_id = 1").fetchone()
    conn.close()
    assert line_item_row["name"] == "Rent"
    assert line_item_row["schedule_type"] == "monthday"
    assert line_item_row["schedule_day"] == 1
    assert line_item_row["show_on_board"] == 0
    assert line_item_row["account_id"] is None

    conn = get_connection()
    kinds = {r["name"]: r["kind"] for r in conn.execute("SELECT name, kind FROM profiles")}
    conn.close()
    assert kinds == {"Existing": "person", "Household": "household"}
