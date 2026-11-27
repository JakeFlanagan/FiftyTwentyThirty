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
    assert created["schedule"]["type"] == "none"
    assert created["next_date"] is None

    rows = client.get(f"/api/profiles/{pid}/line_items").get_json()
    assert len(rows) == 1
    assert rows[0]["name"] == "Rent"
    assert "schedule" in rows[0]
    assert "next_date" in rows[0]


def test_create_line_item_defaults_status_to_normal(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "wants", "name": "Monthly Food", "amount": 400.00},
    )
    assert resp.get_json()["status"] == "normal"


def test_create_line_item_defaults_schedule_to_none_when_omitted(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "wants", "name": "Monthly Food", "amount": 400.00},
    )
    assert resp.get_json()["schedule"] == {
        "type": "none", "day": None, "weekday": None,
        "week_ordinal": None, "interval_weeks": None, "anchor_date": None,
    }
    assert resp.get_json()["next_date"] is None
    assert resp.get_json()["show_on_board"] is False


def test_create_line_item_accepts_custom_schedule(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/line_items",
        json={
            "bucket": "needs", "name": "Rent", "amount": 900.00,
            "schedule": {"type": "weekday_ordinal", "weekday": 0, "week_ordinal": 1},
        },
    )
    body = resp.get_json()
    assert body["schedule"] == {
        "type": "weekday_ordinal", "day": None, "weekday": 0,
        "week_ordinal": 1, "interval_weeks": None, "anchor_date": None,
    }
    assert body["next_date"] is not None


def test_create_line_item_can_set_show_on_board(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "wants", "name": "Misc want", "amount": 20.00, "show_on_board": True},
    )
    assert resp.get_json()["show_on_board"] is True


def test_savings_bucket_ignores_schedule_and_show_on_board(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/line_items",
        json={
            "bucket": "savings", "name": "Emergency fund", "amount": 200.00,
            "schedule": {"type": "monthday", "day": 5}, "show_on_board": True,
        },
    )
    body = resp.get_json()
    assert body["schedule"]["type"] == "none"
    assert body["next_date"] is None
    assert body["show_on_board"] is False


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


def test_list_line_items_orders_by_due_date_then_undated_alphabetically(client):
    pid = _profile_id(client)

    def future(anchor):
        return {"type": "interval_weeks", "interval_weeks": 4, "anchor_date": anchor}

    items = [
        {"bucket": "needs", "name": "Zebra", "amount": 1},
        {"bucket": "needs", "name": "Apple", "amount": 1},
        {"bucket": "needs", "name": "Later", "amount": 1, "schedule": future("2099-12-01")},
        {"bucket": "needs", "name": "Sooner", "amount": 1, "schedule": future("2099-01-01")},
    ]
    for item in items:
        client.post(f"/api/profiles/{pid}/line_items", json=item)

    names = [row["name"] for row in client.get(f"/api/profiles/{pid}/line_items").get_json()]
    assert names == ["Sooner", "Later", "Apple", "Zebra"]


def test_create_line_item_rejects_missing_amount(client):
    pid = _profile_id(client)
    for amount in (None, "", "12"):
        resp = client.post(
            f"/api/profiles/{pid}/line_items",
            json={"bucket": "needs", "name": "Rent", "amount": amount},
        )
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "amount is required"
    assert client.get(f"/api/profiles/{pid}/line_items").get_json() == []


def test_update_line_item_rejects_missing_name(client):
    pid = _profile_id(client)
    item = client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "needs", "name": "Rent", "amount": 900.00},
    ).get_json()
    resp = client.put(
        f"/api/profiles/{pid}/line_items/{item['id']}",
        json={"bucket": "needs", "name": "  ", "amount": 900.00},
    )
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "name is required"


def test_failed_route_does_not_leave_database_locked(client):
    import sqlite3

    from backend.db import _db_path, get_connection

    pid = _profile_id(client)
    # Simulate a route that starts a write and then raises before commit/close.
    with client.application.app_context():
        conn = get_connection()
        conn.execute(
            "INSERT INTO line_items (profile_id, bucket, name, amount) VALUES (?, 'needs', 'x', 1)",
            (pid,),
        )
    other = sqlite3.connect(_db_path(), timeout=0.1)
    other.execute("BEGIN IMMEDIATE")
    other.rollback()
    other.close()
    assert client.get(f"/api/profiles/{pid}/line_items").get_json() == []
