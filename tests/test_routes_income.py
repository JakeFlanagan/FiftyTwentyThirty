def _profile_id(client):
    return client.get("/api/profiles").get_json()[0]["id"]


def _monthday(day):
    return {"type": "monthday", "day": day}


def test_create_and_list_income(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/income",
        json={"name": "Salary", "amount": 2500.00, "schedule": _monthday(3)},
    )
    assert resp.status_code == 201
    created = resp.get_json()
    assert created["name"] == "Salary"
    assert created["schedule"]["type"] == "monthday"
    assert created["schedule"]["day"] == 3
    assert "next_date" in created
    assert "id" in created

    resp = client.get(f"/api/profiles/{pid}/income")
    rows = resp.get_json()
    assert len(rows) == 1
    assert rows[0]["amount"] == 2500.00
    assert rows[0]["schedule"]["type"] == "monthday"


def test_update_income(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/income",
        json={"name": "Salary", "amount": 2500.00, "schedule": _monthday(3)},
    ).get_json()

    resp = client.put(
        f"/api/profiles/{pid}/income/{created['id']}",
        json={"name": "Salary", "amount": 1500.00, "schedule": _monthday(3)},
    )
    assert resp.status_code == 200
    rows = client.get(f"/api/profiles/{pid}/income").get_json()
    assert rows[0]["amount"] == 1500.00


def test_update_income_can_change_schedule_type(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/income",
        json={"name": "Salary", "amount": 2500.00, "schedule": _monthday(3)},
    ).get_json()

    resp = client.put(
        f"/api/profiles/{pid}/income/{created['id']}",
        json={
            "name": "Salary", "amount": 2500.00,
            "schedule": {"type": "weekday_ordinal", "weekday": 1, "week_ordinal": -1},
        },
    )
    assert resp.status_code == 200
    rows = client.get(f"/api/profiles/{pid}/income").get_json()
    assert rows[0]["schedule"] == {
        "type": "weekday_ordinal", "day": None, "weekday": 1,
        "week_ordinal": -1, "interval_weeks": None, "anchor_date": None,
    }


def test_delete_income(client):
    pid = _profile_id(client)
    created = client.post(
        f"/api/profiles/{pid}/income",
        json={"name": "Salary", "amount": 2500.00, "schedule": _monthday(3)},
    ).get_json()

    resp = client.delete(f"/api/profiles/{pid}/income/{created['id']}")
    assert resp.status_code == 204
    rows = client.get(f"/api/profiles/{pid}/income").get_json()
    assert rows == []


def test_income_scoped_to_profile(client):
    profiles = client.get("/api/profiles").get_json()
    pid_a, pid_b = profiles[0]["id"], profiles[1]["id"]
    client.post(f"/api/profiles/{pid_a}/income", json={"name": "Salary", "amount": 2500.00, "schedule": _monthday(3)})

    assert client.get(f"/api/profiles/{pid_a}/income").get_json() != []
    assert client.get(f"/api/profiles/{pid_b}/income").get_json() == []


def test_income_list_sorted_by_soonest_next_date(client):
    pid = _profile_id(client)
    client.post(f"/api/profiles/{pid}/income", json={"name": "Later", "amount": 100, "schedule": _monthday(28)})
    client.post(f"/api/profiles/{pid}/income", json={"name": "Sooner", "amount": 100, "schedule": _monthday(1)})
    rows = client.get(f"/api/profiles/{pid}/income").get_json()
    assert [r["next_date"] for r in rows] == sorted(r["next_date"] for r in rows)
