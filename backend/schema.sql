CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS income_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profiles(id),
    name TEXT NOT NULL,
    amount REAL NOT NULL,
    pay_day INTEGER NOT NULL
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
    reset_day INTEGER NOT NULL DEFAULT 3,
    theme TEXT NOT NULL DEFAULT 'light'
);
