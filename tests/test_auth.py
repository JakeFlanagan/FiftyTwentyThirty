from tests.conftest import PASSWORD, SETUP_KEY


def test_api_requires_login(anon_client):
    assert anon_client.get("/api/profiles").status_code == 401
    assert anon_client.get("/api/overview").status_code == 401


def test_status_before_setup(anon_client):
    body = anon_client.get("/api/auth/status").get_json()
    assert body == {"setup_required": True, "setup_enabled": True, "authenticated": False}


def test_setup_needs_correct_key(anon_client):
    resp = anon_client.post("/api/auth/setup", json={"setup_key": "wrong", "password": PASSWORD})
    assert resp.status_code == 403
    assert anon_client.get("/api/auth/status").get_json()["setup_required"] is True


def test_setup_disabled_without_env_key(anon_client, monkeypatch):
    monkeypatch.delenv("SETUP_KEY")
    resp = anon_client.post("/api/auth/setup", json={"setup_key": "", "password": PASSWORD})
    assert resp.status_code == 400


def test_setup_rejects_short_password(anon_client):
    resp = anon_client.post("/api/auth/setup", json={"setup_key": SETUP_KEY, "password": "short"})
    assert resp.status_code == 400


def test_login_logout_cycle(client, app):
    client.post("/api/auth/logout")
    assert client.get("/api/profiles").status_code == 401
    assert client.post("/api/auth/login", json={"password": "nope"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
    assert client.get("/api/profiles").status_code == 200


def test_lockout_after_repeated_failures(client):
    client.post("/api/auth/logout")
    for _ in range(5):
        client.post("/api/auth/login", json={"password": "nope"})
    resp = client.post("/api/auth/login", json={"password": PASSWORD})
    assert resp.status_code == 429


def test_password_change_signs_out_other_sessions(client, app):
    other = app.test_client()
    assert other.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
    assert other.get("/api/profiles").status_code == 200

    resp = client.post("/api/auth/password", json={
        "current_password": PASSWORD, "new_password": "a whole new password",
    })
    assert resp.status_code == 200
    assert client.get("/api/profiles").status_code == 200
    assert other.get("/api/profiles").status_code == 401


def test_password_change_checks_current(client):
    resp = client.post("/api/auth/password", json={
        "current_password": "wrong", "new_password": "a whole new password",
    })
    assert resp.status_code == 403


def test_setup_key_resets_forgotten_password(client, app):
    other = app.test_client()
    resp = other.post("/api/auth/setup", json={"setup_key": SETUP_KEY, "password": "reset password here"})
    assert resp.status_code == 200
    assert other.get("/api/profiles").status_code == 200
    assert client.get("/api/profiles").status_code == 401
