def _profile_id(client):
    return client.get("/api/profiles").get_json()[0]["id"]


def test_create_and_list_income(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/income", json={"name": "Salary", "amount": 2500.00, "pay_day": 3}
    )
    assert resp.status_code == 201
    created = resp.get_json()
    assert created["name"] == "Salary"
    assert "id" in created

    resp = client.get(f"/api/profiles/{pid}/income")
    rows = resp.get_json()
    assert len(rows) == 1
    assert rows[0]["amount"] == 2500.00


def test_update_income(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/income", json={"name": "Salary", "amount": 2500.00, "pay_day": 3}
    ).get_json()

    resp = client.put(
        f"/api/profiles/{pid}/income/{created['id']}",
        json={"name": "Salary", "amount": 1500.00, "pay_day": 3},
    )
    assert resp.status_code == 200
    rows = client.get(f"/api/profiles/{pid}/income").get_json()
    assert rows[0]["amount"] == 1500.00


def test_delete_income(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/income", json={"name": "Salary", "amount": 2500.00, "pay_day": 3}
    ).get_json()

    resp = client.delete(f"/api/profiles/{pid}/income/{created['id']}")
    assert resp.status_code == 204
    rows = client.get(f"/api/profiles/{pid}/income").get_json()
    assert rows == []


def test_income_scoped_to_profile(client):
    profiles = client.get("/api/profiles").get_json()
    pid_a, pid_b = profiles[0]["id"], profiles[1]["id"]
    client.post(f"/api/profiles/{pid_a}/income", json={"name": "Salary", "amount": 2500.00, "pay_day": 3})

    assert client.get(f"/api/profiles/{pid_a}/income").get_json() != []
    assert client.get(f"/api/profiles/{pid_b}/income").get_json() == []
