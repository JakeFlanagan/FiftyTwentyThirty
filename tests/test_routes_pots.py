def _profile_id(client):
    return client.get("/api/profiles").get_json()[0]["id"]


def test_general_pot_exists_on_a_fresh_profile(client):
    pid = _profile_id(client)
    pots = client.get(f"/api/profiles/{pid}/pots").get_json()
    assert len(pots) == 1
    assert pots[0]["name"] == "General"
    assert pots[0]["is_general"] == 1


def test_create_and_list_pot(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/pots", json={"name": "Rainy Day", "balance": 1500.00, "target": 1000}
    )
    assert resp.status_code == 201
    created = resp.get_json()
    assert created["is_general"] == 0

    pots = client.get(f"/api/profiles/{pid}/pots").get_json()
    assert len(pots) == 2


def test_pot_accepts_negative_balance(client):
    pid = _profile_id(client)
    resp = client.post(f"/api/profiles/{pid}/pots", json={"name": "Car", "balance": -150.00, "target": 2000})
    assert resp.status_code == 201
    assert resp.get_json()["balance"] == -150.00


def test_update_pot_balance(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/pots", json={"name": "Rainy Day", "balance": 1500.00, "target": 1000}
    ).get_json()

    resp = client.put(
        f"/api/profiles/{pid}/pots/{created['id']}",
        json={"name": "Rainy Day", "balance": 950.00, "target": 1000},
    )
    assert resp.status_code == 200
    pots = client.get(f"/api/profiles/{pid}/pots").get_json()
    updated = [p for p in pots if p["id"] == created["id"]][0]
    assert updated["balance"] == 950.00


def test_delete_pot(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/pots", json={"name": "Christmas", "balance": 0, "target": 1500}
    ).get_json()

    resp = client.delete(f"/api/profiles/{pid}/pots/{created['id']}")
    assert resp.status_code == 204
    pots = client.get(f"/api/profiles/{pid}/pots").get_json()
    assert len(pots) == 1


def test_general_pot_cannot_be_deleted(client):
    pid = _profile_id(client)
    general = client.get(f"/api/profiles/{pid}/pots").get_json()[0]

    resp = client.delete(f"/api/profiles/{pid}/pots/{general['id']}")
    assert resp.status_code == 400
    assert "error" in resp.get_json()

    pots = client.get(f"/api/profiles/{pid}/pots").get_json()
    assert len(pots) == 1
