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
    status TEXT NOT NULL DEFAULT 'normal' CHECK (status IN ('normal','warning','urgent')),
    schedule_type TEXT NOT NULL DEFAULT 'monthday',
    schedule_day INTEGER,
    weekday INTEGER,
    week_ordinal INTEGER,
    interval_weeks INTEGER,
    anchor_date TEXT,
    show_on_board INTEGER NOT NULL DEFAULT 0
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
