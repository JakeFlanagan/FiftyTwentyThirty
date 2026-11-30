from datetime import date, timedelta

from backend.overview import build_overview, occurrences


def _settings(**overrides):
    row = {
        "schedule_type": "monthday", "schedule_day": 28, "weekday": None, "week_ordinal": None,
        "interval_weeks": None, "anchor_date": None,
        "needs_pct": 0.5, "wants_pct": 0.3, "savings_pct": 0.2,
        "needs_label": "Bills", "wants_label": "Spending", "savings_label": "Savings",
    }
    row.update(overrides)
    return row


def _monthday(day):
    return {"type": "monthday", "day": day, "weekday": None, "week_ordinal": None,
            "interval_weeks": None, "anchor_date": None}


TODAY = date(2026, 11, 30)
PROFILES = [
    {"id": 1, "name": "Jake", "kind": "person"},
    {"id": 2, "name": "Lisa", "kind": "person"},
    {"id": 3, "name": "Household", "kind": "household"},
]
ACCOUNTS = [
    {"id": 10, "profile_id": 2, "owner": "Lisa", "name": "Bills", "role": "bills", "bank": "Starling",
     "balance": 212.75, "balance_updated": "2026-11-30", "sort_order": 0},
    {"id": 11, "profile_id": 2, "owner": "Lisa", "name": "Income", "role": "income", "bank": "Barclays",
     "balance": 12.40, "balance_updated": "2026-11-01", "sort_order": 0},
]
INCOME = [
    {"id": 1, "profile_id": 2, "name": "Salary", "amount": 520.0, "account_id": 11, "schedule": _monthday(9)},
]
ITEMS = [
    {"id": 1, "profile_id": 2, "bucket": "needs", "name": "Gym", "amount": 24.99, "account_id": 10, "schedule": _monthday(3)},
    {"id": 2, "profile_id": 2, "bucket": "needs", "name": "Car insurance", "amount": 61.48, "account_id": 10, "schedule": _monthday(5)},
    {"id": 3, "profile_id": 2, "bucket": "needs", "name": "Phone and broadband", "amount": 162.50, "account_id": 10, "schedule": _monthday(7)},
    {"id": 4, "profile_id": 2, "bucket": "savings", "name": "Rainy day", "amount": 50.0, "account_id": None, "schedule": _monthday(1)},
    {"id": 5, "profile_id": 1, "bucket": "needs", "name": "Phone", "amount": 18.0, "account_id": None, "schedule": _monthday(1)},
]


def _overview(days=14, accounts=ACCOUNTS):
    settings = {p["id"]: _settings() for p in PROFILES}
    return build_overview(PROFILES, settings, INCOME, ITEMS, accounts, TODAY, days)


def test_occurrences_cover_range():
    start = date(2026, 11, 30)
    assert occurrences(_monthday(1), start, start + timedelta(days=40)) == [date(2026, 12, 1), date(2027, 1, 1)]
    assert occurrences({"type": "none"}, start, start + timedelta(days=40)) == []


def test_running_balance_flags_shortfall():
    ov = _overview()
    phone = next(e for e in ov["events"] if e["name"] == "Phone and broadband")
    assert phone["balance_after"] == -36.22
    assert phone["below_zero"] is True
    shortfall = ov["exceptions"][0]
    assert shortfall["level"] == "action"
    assert shortfall["type"] == "Shortfall"
    assert shortfall["person"] == "Lisa"
    assert shortfall["figure"] == -36.22


def test_savings_items_never_scheduled():
    ov = _overview()
    assert all(e["name"] != "Rainy day" for e in ov["events"])


def test_stale_balance_and_unassigned_items_reported():
    ov = _overview()
    types = {(x["type"], x["person"]) for x in ov["exceptions"]}
    assert ("Stale balance", "Lisa") in types
    assert ("No account", "Jake") in types


def test_person_status_and_budget():
    ov = _overview()
    people = {p["name"]: p for p in ov["people"]}
    assert people["Lisa"]["status"] == "action"
    # Jake has an £18 bill and no income, so his plan is over-committed.
    assert people["Jake"]["status"] == "check"
    assert any(x["type"] == "Over-planned" and x["person"] == "Jake" for x in ov["exceptions"])
    assert people["Household"]["status"] == "ok"
    lisa = people["Lisa"]["budget"]
    assert lisa["income"] == 520.0
    assert lisa["buckets"]["needs"]["amount"] == 248.97
    assert lisa["buckets"]["needs"]["label"] == "Bills"
    assert lisa["free"] == round(520 - 248.97 - 50, 2)
    assert people["Lisa"]["balance"] == 225.15


def test_next_movement_per_account():
    ov = _overview()
    bills = next(a for a in ov["people"][1]["accounts"] if a["id"] == 10)
    assert bills["next"] == {"date": "2026-12-03", "name": "Gym", "amount": -24.99}
    assert bills["shortfall"] == {"date": "2026-12-07", "balance": -36.22}


def test_household_target_weighted_by_income():
    ov = _overview()
    total = ov["totals"]["budget"]
    assert total["income"] == 520.0
    assert total["buckets"]["needs"]["target_pct"] == 0.5


def test_window_length():
    ov = _overview(days=7)
    assert len(ov["days"]) == 7
    assert ov["end"] == "2026-12-06"
    assert all(e["date"] <= "2026-12-06" for e in ov["events"])


def test_overview_route(client):
    resp = client.get("/api/overview?days=10")
    assert resp.status_code == 200
    body = resp.get_json()
    assert [p["name"] for p in body["people"]][-1] == "Household"
    assert len(body["days"]) == 10
    assert client.get("/api/overview?days=x").status_code == 400
