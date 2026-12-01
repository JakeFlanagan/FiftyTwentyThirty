"""One household budget: monthly figures, Wants shares, top-ups from bill lines."""

from datetime import date, timedelta

from backend import household as hh

MONTHLY = lambda day: {"type": "monthday", "day": day, "weekday": None, "week_ordinal": None,
                       "interval_weeks": None, "anchor_date": None}
WEEKS = lambda n, anchor="2026-11-30": {"type": "interval_weeks", "day": None, "weekday": None, "week_ordinal": None,
                                        "interval_weeks": n, "anchor_date": anchor}
NONE = {"type": "none", "day": None, "weekday": None, "week_ordinal": None, "interval_weeks": None, "anchor_date": None}


def test_per_month():
    assert hh.per_month(579.60, WEEKS(4)) == 579.60 * 13 / 12
    assert round(hh.per_month(27.05, WEEKS(1)), 2) == 117.22
    assert hh.per_month(100, MONTHLY(3)) == 100
    assert hh.per_month(400, NONE) == 400


def _settings(**kw):
    base = {"schedule_type": "monthday", "schedule_day": 3, "weekday": None, "week_ordinal": None,
            "interval_weeks": None, "anchor_date": None, "needs_pct": 0.5, "wants_pct": 0.3, "savings_pct": 0.2,
            "needs_label": "Needs", "wants_label": "Wants", "savings_label": "Savings"}
    return {**base, **kw}


def test_wants_split_before_subscriptions():
    profiles = [{"id": 1, "name": "Lisa", "kind": "person", "wants_share": 0.5},
                {"id": 2, "name": "Jake", "kind": "person", "wants_share": 0.5},
                {"id": 3, "name": "Household", "kind": "household", "wants_share": 0}]
    settings = {i: _settings() for i in (1, 2, 3)}
    income = [{"amount": 1286.66, "schedule": MONTHLY(3)}, {"amount": 1492.02, "schedule": MONTHLY(15)},
              {"amount": 579.60, "schedule": WEEKS(4)}]
    items = [
        {"id": 1, "profile_id": 2, "bucket": "wants", "amount": 12.99, "schedule": MONTHLY(28)},
        {"id": 2, "profile_id": 2, "bucket": "wants", "amount": 10.39, "schedule": MONTHLY(27)},
        {"id": 3, "profile_id": 1, "bucket": "wants", "amount": 8.99, "schedule": MONTHLY(7)},
        {"id": 4, "profile_id": 1, "bucket": "wants", "amount": 3.70, "schedule": MONTHLY(27)},
        {"id": 5, "profile_id": 3, "bucket": "needs", "amount": 471.63, "schedule": MONTHLY(3), "essential": 1},
    ]
    b = hh.household_budget(profiles, settings, income, items)
    assert b["enabled"] and b["income"] == 3406.58
    assert b["buckets"]["wants"]["target"] == 1021.97
    people = {p["name"]: p for p in b["people"]}
    assert people["Jake"]["card"] == 487.61 and people["Lisa"]["card"] == 498.30
    assert people["Household"]["card"] == 0.0
    assert b["essential"] == 471.63


def _make(client):
    profiles = client.get("/api/profiles").get_json()
    house = next(p for p in profiles if p["kind"] == "household")
    people = [p for p in profiles if p["kind"] == "person"]
    return house, people


def test_food_top_up_from_bill_lines_and_shares_route(client):
    house, people = _make(client)
    pot = client.post(f"/api/profiles/{house['id']}/accounts", json={"name": "Bills", "role": "bills", "balance": 2000}).get_json()
    food = client.post(f"/api/profiles/{house['id']}/accounts", json={"name": "Food card", "role": "spending", "balance": 0}).get_json()
    client.post(f"/api/profiles/{house['id']}/income", json={"name": "Pay", "amount": 3000, "account_id": pot["id"],
                                                             "schedule": {"type": "monthday", "day": 3}})
    a = client.post(f"/api/profiles/{house['id']}/line_items", json={"bucket": "needs", "name": "Human Food", "amount": 400}).get_json()
    b = client.post(f"/api/profiles/{house['id']}/line_items", json={"bucket": "needs", "name": "Pet Food", "amount": 38}).get_json()
    bad = client.post("/api/transfers", json={"amount_mode": "line_weekly", "line_item_ids": [], "from_account_id": pot["id"],
                                              "to_account_id": food["id"], "schedule": {"type": "interval_weeks", "interval_weeks": 1,
                                                                                        "anchor_date": date.today().isoformat()}})
    assert bad.status_code == 400
    t = client.post("/api/transfers", json={"amount_mode": "line_weekly", "line_item_ids": [a["id"], b["id"]],
                                            "from_account_id": pot["id"], "to_account_id": food["id"],
                                            "schedule": {"type": "interval_weeks", "interval_weeks": 1,
                                                         "anchor_date": date.today().isoformat()}})
    assert t.status_code == 201 and t.get_json()["line_item_ids"] == sorted([a["id"], b["id"]])
    ov = client.get("/api/overview?days=40").get_json()
    tops = [e for e in ov["events"] if e.get("auto") and e["leg"] == "transfer_out"]
    assert tops and all(60 < -e["amount"] < 140 for e in tops)
    # Over a whole cycle the top-ups add up to the lines' monthly total.
    assert not any(e["name"] in ("Human Food", "Pet Food") for e in ov["events"])

    shares = client.put("/api/household/shares", json={"shares": {str(people[0]["id"]): 0.5, str(people[1]["id"]): 0.5}})
    assert shares.status_code == 200 and shares.get_json()["enabled"]
    too_much = client.put("/api/household/shares", json={"shares": {str(people[0]["id"]): 0.8, str(people[1]["id"]): 0.5}})
    assert too_much.status_code == 400
    hb = client.get("/api/household").get_json()
    assert hb["income"] == 3000 and {p["wants_allowance"] for p in hb["people"] if p["wants_share"]} == {450.0}
    assert {l["name"] for l in hb["lines"]} == {"Human Food", "Pet Food"}


def test_bill_can_move_to_another_person_and_be_essential(client):
    house, people = _make(client)
    item = client.post(f"/api/profiles/{people[0]['id']}/line_items",
                       json={"bucket": "needs", "name": "Rent", "amount": 470, "schedule": {"type": "monthday", "day": 3}}).get_json()
    moved = client.put(f"/api/profiles/{people[0]['id']}/line_items/{item['id']}",
                       json={"bucket": "needs", "name": "Rent", "amount": 470, "essential": True,
                             "schedule": {"type": "monthday", "day": 3}, "profile_id": house["id"]}).get_json()
    assert moved["profile_id"] == house["id"] and moved["essential"] is True
    assert client.get(f"/api/profiles/{house['id']}/line_items").get_json()[0]["name"] == "Rent"
