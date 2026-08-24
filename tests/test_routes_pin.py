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
