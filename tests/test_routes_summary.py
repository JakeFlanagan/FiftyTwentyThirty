def _profile_id(client):
    return client.get("/api/profiles").get_json()[0]["id"]


def test_summary_on_fresh_profile_is_all_zero(client):
    pid = _profile_id(client)
    resp = client.get(f"/api/profiles/{pid}/summary")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total_income"] == 0
    assert data["used"] == 0
    assert data["free"] == 0
    assert data["buckets"]["needs"]["target"] == 0
    assert data["wants_burn_rate"]["daily"] == 0


def test_summary_computes_bucket_targets_and_actuals(client):
    pid = _profile_id(client)
    client.post(f"/api/profiles/{pid}/income", json={"name": "UC", "amount": 1000, "schedule": {"type": "monthday", "day": 3}})
    client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "needs", "name": "Rent", "amount": 400, "status": "normal"},
    )
    client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "wants", "name": "Food", "amount": 350, "status": "normal"},
    )

    data = client.get(f"/api/profiles/{pid}/summary").get_json()
    assert data["total_income"] == 1000
    assert data["buckets"]["needs"]["target"] == 500
    assert data["buckets"]["needs"]["actual"] == 400
    assert data["buckets"]["needs"]["available"] == 100
    assert data["buckets"]["wants"]["target"] == 300
    assert data["buckets"]["wants"]["actual"] == 350
    assert data["buckets"]["wants"]["available"] == -50
    assert data["used"] == 750
    assert data["free"] == 250


def test_summary_wants_burn_rate_present_and_nonnegative(client):
    pid = _profile_id(client)
    client.post(f"/api/profiles/{pid}/income", json={"name": "UC", "amount": 1000, "schedule": {"type": "monthday", "day": 3}})
    client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "wants", "name": "Food", "amount": 100, "status": "normal"},
    )

    data = client.get(f"/api/profiles/{pid}/summary").get_json()
    burn = data["wants_burn_rate"]
    assert burn["daily"] >= 0
    assert burn["weekly"] >= 0
    assert burn["days_remaining"] >= 0
