CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL DEFAULT 'person' CHECK (kind IN ('person','household'))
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
    anchor_date TEXT,
    account_id INTEGER REFERENCES accounts(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS line_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profiles(id),
    bucket TEXT NOT NULL CHECK (bucket IN ('needs','wants','savings')),
    name TEXT NOT NULL,
    amount REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'normal' CHECK (status IN ('normal','warning','urgent')),
    schedule_type TEXT NOT NULL DEFAULT 'monthday',
    schedule_day INTEGER,
    weekday INTEGER,
    week_ordinal INTEGER,
    interval_weeks INTEGER,
    anchor_date TEXT,
    show_on_board INTEGER NOT NULL DEFAULT 0,
    account_id INTEGER REFERENCES accounts(id) ON DELETE SET NULL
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

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profiles(id),
    name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'other' CHECK (role IN ('income','bills','spending','savings','other')),
    bank TEXT NOT NULL DEFAULT '',
    balance REAL NOT NULL DEFAULT 0,
    balance_updated TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS app_user (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    password_hash TEXT NOT NULL,
    session_gen INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS transfers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL DEFAULT '',
    amount REAL NOT NULL,
    from_account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    to_account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    schedule_type TEXT NOT NULL DEFAULT 'monthday',
    schedule_day INTEGER,
    weekday INTEGER,
    week_ordinal INTEGER,
    interval_weeks INTEGER,
    anchor_date TEXT
);

CREATE TABLE IF NOT EXISTS connections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL CHECK (provider IN ('enablebanking','starling','monzo')),
    label TEXT NOT NULL DEFAULT '',
    bank TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    oauth_state TEXT,
    secrets TEXT,
    remote_accounts TEXT NOT NULL DEFAULT '[]',
    valid_until TEXT,
    last_sync TEXT,
    last_error TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    external_id TEXT NOT NULL,
    date TEXT NOT NULL,
    amount REAL NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'booked',
    source TEXT NOT NULL,
    UNIQUE (account_id, external_id)
);

CREATE TABLE IF NOT EXISTS import_formats (
    signature TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    mapping TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dismissals (
    key TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
