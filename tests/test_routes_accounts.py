from datetime import date


def _profile_id(client, index=0):
    return client.get("/api/profiles").get_json()[index]["id"]


def _create(client, profile_id, **overrides):
    body = {"name": "Bills", "role": "bills", "bank": "Starling", "balance": 231.4}
    body.update(overrides)
    return client.post(f"/api/profiles/{profile_id}/accounts", json=body)


def test_create_and_list_accounts(client):
    pid = _profile_id(client)
    resp = _create(client, pid)
    assert resp.status_code == 201
    acc = resp.get_json()
    assert acc["owner"] == "Profile A"
    assert acc["role"] == "bills"
    assert acc["balance"] == 231.4
    assert acc["balance_updated"] == date.today().isoformat()
    assert [a["id"] for a in client.get("/api/accounts").get_json()] == [acc["id"]]


def test_accounts_sorted_by_person_then_role(client):
    a, b = _profile_id(client, 0), _profile_id(client, 1)
    _create(client, b, name="B Savings", role="savings")
    _create(client, a, name="A Spending", role="spending")
    _create(client, a, name="A Income", role="income")
    names = [x["name"] for x in client.get("/api/accounts").get_json()]
    assert names == ["A Income", "A Spending", "B Savings"]


def test_create_validates(client):
    pid = _profile_id(client)
    assert _create(client, pid, name="").status_code == 400
    assert _create(client, pid, role="crypto").status_code == 400
    assert _create(client, pid, balance="lots").status_code == 400
    assert _create(client, 9999).status_code == 404


def test_update_and_move_owner(client):
    a, b = _profile_id(client, 0), _profile_id(client, 1)
    acc = _create(client, a).get_json()
    resp = client.put(f"/api/accounts/{acc['id']}", json={"name": "Main Bills", "profile_id": b})
    assert resp.status_code == 200
    assert resp.get_json()["name"] == "Main Bills"
    assert resp.get_json()["owner"] == "Profile B"


def test_confirm_balance(client):
    acc = _create(client, _profile_id(client)).get_json()
    resp = client.put(f"/api/accounts/{acc['id']}/balance", json={"balance": 99.99})
    assert resp.get_json()["balance"] == 99.99


def test_delete_account_unlinks_items(client):
    pid = _profile_id(client)
    acc = _create(client, pid).get_json()
    item = client.post(f"/api/profiles/{pid}/line_items", json={
        "bucket": "needs", "name": "Phone", "amount": 18,
        "schedule": {"type": "monthday", "day": 1}, "account_id": acc["id"],
    }).get_json()
    assert item["account_id"] == acc["id"]
    assert client.delete(f"/api/accounts/{acc['id']}").status_code == 204
    items = client.get(f"/api/profiles/{pid}/line_items").get_json()
    assert items[0]["account_id"] is None


def test_items_reject_unknown_account(client):
    pid = _profile_id(client)
    resp = client.post(f"/api/profiles/{pid}/income", json={
        "name": "Salary", "amount": 500, "schedule": {"type": "monthday", "day": 9}, "account_id": 424242,
    })
    assert resp.status_code == 400


def test_deleting_profile_removes_its_accounts(client):
    pid = _profile_id(client)
    _create(client, pid)
    client.delete(f"/api/profiles/{pid}")
    assert client.get("/api/accounts").get_json() == []
