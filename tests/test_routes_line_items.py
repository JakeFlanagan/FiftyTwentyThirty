def _profile_id(client):
    return client.get("/api/profiles").get_json()[0]["id"]


def test_create_and_list_line_items(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "needs", "name": "Rent", "amount": 900.00, "status": "normal"},
    )
    assert resp.status_code == 201
    created = resp.get_json()
    assert created["bucket"] == "needs"

    rows = client.get(f"/api/profiles/{pid}/line_items").get_json()
    assert len(rows) == 1
    assert rows[0]["name"] == "Rent"


def test_create_line_item_defaults_status_to_normal(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "wants", "name": "Monthly Food", "amount": 400.00},
    )
    assert resp.get_json()["status"] == "normal"


def test_update_line_item(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "needs", "name": "Rent", "amount": 900.00, "status": "normal"},
    ).get_json()

    resp = client.put(
        f"/api/profiles/{pid}/line_items/{created['id']}",
        json={"bucket": "needs", "name": "Rent", "amount": 500.00, "status": "urgent"},
    )
    assert resp.status_code == 200
    rows = client.get(f"/api/profiles/{pid}/line_items").get_json()
    assert rows[0]["amount"] == 500.00
    assert rows[0]["status"] == "urgent"


def test_delete_line_item(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "needs", "name": "Rent", "amount": 900.00, "status": "normal"},
    ).get_json()

    resp = client.delete(f"/api/profiles/{pid}/line_items/{created['id']}")
    assert resp.status_code == 204
    assert client.get(f"/api/profiles/{pid}/line_items").get_json() == []
