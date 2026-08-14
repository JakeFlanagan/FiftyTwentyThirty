from backend.db import get_connection, init_db


def test_init_db_creates_empty_schema(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    init_db()
    conn = get_connection()

    count = conn.execute("SELECT COUNT(*) AS n FROM profiles").fetchone()["n"]
    assert count == 0

    conn.close()


def test_init_db_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    init_db()
    init_db()
    conn = get_connection()
    count = conn.execute("SELECT COUNT(*) AS n FROM profiles").fetchone()["n"]
    assert count == 0
    conn.close()
