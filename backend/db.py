import os
import re
import sqlite3
from pathlib import Path

from flask import g, has_app_context

SCHEMA_PATH = Path(__file__).parent / "schema.sql"

_NEW_SCHEDULE_COLUMNS = [
    ("schedule_type", "TEXT NOT NULL DEFAULT 'monthday'"),
    ("schedule_day", "INTEGER"),
    ("weekday", "INTEGER"),
    ("week_ordinal", "INTEGER"),
    ("interval_weeks", "INTEGER"),
    ("anchor_date", "TEXT"),
]

_BUCKET_PCT_COLUMNS = [
    ("needs_pct", "REAL NOT NULL DEFAULT 0.5"),
    ("wants_pct", "REAL NOT NULL DEFAULT 0.3"),
    ("savings_pct", "REAL NOT NULL DEFAULT 0.2"),
]

_BUCKET_LABEL_COLUMNS = [
    ("needs_label", "TEXT NOT NULL DEFAULT 'Needs'"),
    ("wants_label", "TEXT NOT NULL DEFAULT 'Wants'"),
    ("savings_label", "TEXT NOT NULL DEFAULT 'Savings'"),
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
    # The background sync writes from a second process; wait for its lock
    # rather than failing straight away.
    conn.execute("PRAGMA busy_timeout = 5000")
    # Routes close their own connection on success, but an exception mid-route
    # skips that and leaves an open write transaction holding the database lock
    # until the worker restarts. Track every connection opened in a request so
    # close_connections() can roll back and close whatever a failed route left.
    if has_app_context():
        g.setdefault("db_connections", []).append(conn)
    return conn


def close_connections(_exc=None):
    for conn in g.pop("db_connections", []):
        conn.close()


def _column_names(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _migrate(conn):
    # Old columns (pay_day/reset_day) were NOT NULL; a plain RENAME COLUMN would
    # carry that constraint forward and reject non-monthday schedules (which
    # leave schedule_day NULL). Rebuild the table instead so it matches
    # schema.sql's (nullable) definition exactly.
    income_cols = _column_names(conn, "income_sources")
    if "pay_day" in income_cols:
        conn.executescript(
            """
            ALTER TABLE income_sources RENAME TO income_sources_old;
            CREATE TABLE income_sources (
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
            INSERT INTO income_sources (id, profile_id, name, amount, schedule_type, schedule_day)
                SELECT id, profile_id, name, amount, 'monthday', pay_day FROM income_sources_old;
            DROP TABLE income_sources_old;
            """
        )
    else:
        for col, ddl in _NEW_SCHEDULE_COLUMNS:
            if col not in income_cols:
                conn.execute(f"ALTER TABLE income_sources ADD COLUMN {col} {ddl}")

    settings_cols = _column_names(conn, "settings")
    if "reset_day" in settings_cols:
        conn.executescript(
            """
            ALTER TABLE settings RENAME TO settings_old;
            CREATE TABLE settings (
                profile_id INTEGER PRIMARY KEY REFERENCES profiles(id),
                schedule_type TEXT NOT NULL DEFAULT 'monthday',
                schedule_day INTEGER,
                weekday INTEGER,
                week_ordinal INTEGER,
                interval_weeks INTEGER,
                anchor_date TEXT,
                theme TEXT NOT NULL DEFAULT 'light',
                pin_hash TEXT,
                pin_enabled INTEGER NOT NULL DEFAULT 0,
                needs_pct REAL NOT NULL DEFAULT 0.5,
                wants_pct REAL NOT NULL DEFAULT 0.3,
                savings_pct REAL NOT NULL DEFAULT 0.2,
                needs_label TEXT NOT NULL DEFAULT 'Needs',
                wants_label TEXT NOT NULL DEFAULT 'Wants',
                savings_label TEXT NOT NULL DEFAULT 'Savings'
            );
            INSERT INTO settings (profile_id, schedule_type, schedule_day, theme)
                SELECT profile_id, 'monthday', reset_day, theme FROM settings_old;
            DROP TABLE settings_old;
            """
        )
    else:
        for col, ddl in _NEW_SCHEDULE_COLUMNS + _BUCKET_PCT_COLUMNS + _BUCKET_LABEL_COLUMNS + [
            ("pin_hash", "TEXT"),
            ("pin_enabled", "INTEGER NOT NULL DEFAULT 0"),
        ]:
            if col not in settings_cols:
                conn.execute(f"ALTER TABLE settings ADD COLUMN {col} {ddl}")

    line_item_cols = _column_names(conn, "line_items")
    for col, ddl in _NEW_SCHEDULE_COLUMNS + [("show_on_board", "INTEGER NOT NULL DEFAULT 0")]:
        if col not in line_item_cols:
            conn.execute(f"ALTER TABLE line_items ADD COLUMN {col} {ddl}")
    # Existing rows predate schedule_day and have no sensible value to rename
    # from (unlike income_sources/settings, line_items never had a day
    # column), so backfill the monthday default explicitly.
    conn.execute("UPDATE line_items SET schedule_day = 1 WHERE schedule_type = 'monthday' AND schedule_day IS NULL")

    # v2: profiles become people plus one household, and scheduled items can
    # name the account they land in or leave from.
    if "kind" not in _column_names(conn, "profiles"):
        conn.execute("ALTER TABLE profiles ADD COLUMN kind TEXT NOT NULL DEFAULT 'person'")
    for table in ("income_sources", "line_items"):
        if "account_id" not in _column_names(conn, table):
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN account_id INTEGER REFERENCES accounts(id) ON DELETE SET NULL"
            )
    # Phase 3: accounts can be fed by a bank connection or by imported files.
    account_cols = _column_names(conn, "accounts")
    for col, ddl in (
        ("connection_id", "INTEGER REFERENCES connections(id) ON DELETE SET NULL"),
        ("external_id", "TEXT"),
        ("balance_source", "TEXT NOT NULL DEFAULT 'manual'"),
        ("txn_through", "TEXT"),
    ):
        if col not in account_cols:
            conn.execute(f"ALTER TABLE accounts ADD COLUMN {col} {ddl}")
    # Private accounts (a card someone keeps to themselves) are only a destination.
    if "private" not in _column_names(conn, "accounts"):
        conn.execute("ALTER TABLE accounts ADD COLUMN private INTEGER NOT NULL DEFAULT 0")
    # Transfers can work out their own amount (e.g. weekly spending money).
    if "amount_mode" not in _column_names(conn, "transfers"):
        conn.execute("ALTER TABLE transfers ADD COLUMN amount_mode TEXT NOT NULL DEFAULT 'fixed'")
    # Household budget: a top-up can fund named bill lines (food, fuel).
    if "line_item_ids" not in _column_names(conn, "transfers"):
        conn.execute("ALTER TABLE transfers ADD COLUMN line_item_ids TEXT NOT NULL DEFAULT '[]'")
    # Each person's share of the household Wants (0 = no spending card).
    if "wants_share" not in _column_names(conn, "profiles"):
        conn.execute("ALTER TABLE profiles ADD COLUMN wants_share REAL NOT NULL DEFAULT 0")
    # Bills that must be paid whatever happens.
    if "essential" not in _column_names(conn, "line_items"):
        conn.execute("ALTER TABLE line_items ADD COLUMN essential INTEGER NOT NULL DEFAULT 0")
    if "bank" not in _column_names(conn, "connections"):
        conn.execute("ALTER TABLE connections ADD COLUMN bank TEXT")
    _drop_provider_check(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_transactions_account_date ON transactions(account_id, date)")
    _ensure_household(conn)
    conn.commit()


def _drop_provider_check(conn):
    """The first phase 3 schema listed the allowed providers in a CHECK, which
    blocks adding one. SQLite can't drop a CHECK, so copy the table without it.
    The code already refuses unknown providers."""
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'connections'").fetchone()[0]
    if "CHECK (provider" not in sql:
        return
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        # Build the copy under a new name and rename it into place. Renaming
        # the old table instead would make SQLite repoint accounts' foreign
        # key at the old table, which is then dropped.
        cols = ", ".join(_column_names(conn, "connections"))
        new_sql = re.sub(r"\s*CHECK \(provider IN \([^)]*\)\)", "", sql)
        new_sql = re.sub(r"^CREATE TABLE (IF NOT EXISTS )?\"?connections\"?", "CREATE TABLE connections_new", new_sql)
        conn.execute("BEGIN")
        conn.execute(new_sql)
        conn.execute(f"INSERT INTO connections_new ({cols}) SELECT {cols} FROM connections")
        conn.execute("DROP TABLE connections")
        conn.execute("ALTER TABLE connections_new RENAME TO connections")
        conn.commit()
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


HOUSEHOLD_NAME = "Household"


def create_profile_rows(conn, name, kind="person"):
    cursor = conn.execute("INSERT INTO profiles (name, kind) VALUES (?, ?)", (name, kind))
    profile_id = cursor.lastrowid
    conn.execute(
        "INSERT INTO settings (profile_id, schedule_day, theme) VALUES (?, 3, 'light')",
        (profile_id,),
    )
    conn.execute(
        "INSERT INTO pots (profile_id, name, balance, target, is_general) VALUES (?, 'General', 0, NULL, 1)",
        (profile_id,),
    )
    return profile_id


def _ensure_household(conn):
    if conn.execute("SELECT 1 FROM profiles WHERE kind = 'household'").fetchone():
        return
    existing = conn.execute("SELECT id FROM profiles WHERE name = ?", (HOUSEHOLD_NAME,)).fetchone()
    if existing:
        conn.execute("UPDATE profiles SET kind = 'household' WHERE id = ?", (existing["id"],))
    else:
        create_profile_rows(conn, HOUSEHOLD_NAME, kind="household")


def init_db():
    conn = get_connection()
    with open(SCHEMA_PATH) as f:
        conn.executescript(f.read())
    conn.commit()
    _migrate(conn)
    conn.close()
