import pytest


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test_budget.db"))
    from backend.app import create_app

    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        test_client.post("/api/profiles", json={"name": "Profile A"})
        test_client.post("/api/profiles", json={"name": "Profile B"})
        yield test_client
