from datetime import date, timedelta

from backend.routes.transactions import mark_internal


def test_moves_between_our_accounts_pair_up():
    rows = [
        {"id": 1, "account_id": 1, "date": "2026-11-02", "amount": -100.0},
        {"id": 2, "account_id": 2, "date": "2026-11-03", "amount": 100.0},
        {"id": 3, "account_id": 1, "date": "2026-11-03", "amount": -100.0},  # a real payment of the same size
        {"id": 4, "account_id": 1, "date": "2026-11-04", "amount": 25.0},
    ]
    flags = {r["id"]: r["internal"] for r in mark_internal(rows)}
    assert flags == {1: True, 2: True, 3: False, 4: False}


def _setup(client):
    profiles = client.get("/api/profiles").get_json()
    house = next(p for p in profiles if p["kind"] == "household")
    pot = client.post(f"/api/profiles/{house['id']}/accounts", json={"name": "Bills", "role": "bills", "balance": 100}).get_json()
    save = client.post(f"/api/profiles/{house['id']}/accounts", json={"name": "Savings", "role": "savings", "balance": 0}).get_json()
    client.post(f"/api/profiles/{house['id']}/income", json={"name": "Pay", "amount": 1000, "account_id": pot["id"],
                                                             "schedule": {"type": "monthday", "day": 15}})
    client.post(f"/api/profiles/{house['id']}/line_items", json={"bucket": "needs", "name": "Rent", "amount": 600,
                                                                 "account_id": pot["id"], "schedule": {"type": "monthday", "day": 1}})
    client.post("/api/transfers", json={"amount": 200, "from_account_id": pot["id"], "to_account_id": save["id"],
                                        "schedule": {"type": "monthday", "day": 16}})
    return pot, save


def test_forecast_runs_the_plan_forward(client):
    pot, save = _setup(client)
    f = client.get("/api/forecast?months=12").get_json()
    assert len(f["forecast"]) == 13
    last = f["forecast"][-1]
    # Twelve or thirteen savings transfers of 200, depending on today's date.
    assert last["balances"][str(save["id"])] in (2400.0, 2600.0)
    full = f["forecast"][1]
    assert full["income"] == 1000 and full["needs"] == 600 and full["savings"] == 200 and full["net"] == 200


def test_transactions_by_month_with_filters(client):
    pot, save = _setup(client)
    today = date.today()
    csv = "Date,Description,Amount\n" + "\n".join(
        f"{(today - timedelta(days=d)):%d/%m/%Y},{desc},{amt}" for d, desc, amt in
        ((1, "TESCO", "-20.00"), (2, "SALARY", "1000.00"), (40, "TESCO", "-15.00"))
    )
    client.post(f"/api/accounts/{pot['id']}/statement/import", json={"text": csv})
    months = client.get("/api/transactions/months").get_json()
    assert sum(m["count"] for m in months) == 3
    got = client.get(f"/api/transactions?from={(today - timedelta(days=90)).isoformat()}&q=tesco&dir=out").get_json()
    assert got["count"] == 2 and all(t["description"] == "TESCO" for m in got["months"] for t in m["transactions"])
    assert client.get("/api/transactions?from=bad").status_code == 400
