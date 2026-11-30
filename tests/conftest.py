import pytest

PASSWORD = "correct horse battery"
SETUP_KEY = "test-setup-key"


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test_budget.db"))
    monkeypatch.setenv("SETUP_KEY", SETUP_KEY)
    monkeypatch.setenv("COOKIE_SECURE", "0")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    from backend import auth
    auth._failures.update({"count": 0, "locked_until": 0.0})
    from backend.app import create_app

    app = create_app()
    app.config["TESTING"] = True
    return app


@pytest.fixture()
def anon_client(app):
    with app.test_client() as test_client:
        yield test_client


@pytest.fixture()
def client(app):
    with app.test_client() as test_client:
        resp = test_client.post("/api/auth/setup", json={"setup_key": SETUP_KEY, "password": PASSWORD})
        assert resp.status_code == 200, resp.get_json()
        test_client.post("/api/profiles", json={"name": "Profile A"})
        test_client.post("/api/profiles", json={"name": "Profile B"})
        yield test_client
