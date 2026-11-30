from datetime import date

from backend import schedule as sched_mod
from tests.test_overview import ACCOUNTS, INCOME, ITEMS, PROFILES, TODAY, _monthday, _settings
from backend.overview import build_overview


def _accounts(client):
    profiles = client.get("/api/profiles").get_json()
    a, b = profiles[0]["id"], profiles[1]["id"]
    src = client.post(f"/api/profiles/{a}/accounts", json={"name": "Income", "role": "income", "balance": 500}).get_json()
    dst = client.post(f"/api/profiles/{b}/accounts", json={"name": "Bills", "role": "bills", "balance": 10}).get_json()
    return src, dst


def _transfer(client, src, dst, **overrides):
    body = {"amount": 84.54, "from_account_id": src["id"], "to_account_id": dst["id"],
            "schedule": {"type": "monthday", "day": 2}}
    body.update(overrides)
    return client.post("/api/transfers", json=body)


def test_create_list_update_delete(client):
    src, dst = _accounts(client)
    resp = _transfer(client, src, dst)
    assert resp.status_code == 201
    t = resp.get_json()
    assert t["from_name"] == "Profile A Income"
    assert t["to_name"] == "Profile B Bills"
    assert t["name"] == "To Profile B Bills"
    assert t["next_date"] is not None

    resp = client.put(f"/api/transfers/{t['id']}", json={
        "name": "Joint top-up", "amount": 90, "from_account_id": src["id"], "to_account_id": dst["id"],
        "schedule": {"type": "monthday", "day": 3},
    })
    assert resp.get_json()["name"] == "Joint top-up"
    assert resp.get_json()["amount"] == 90
    assert len(client.get("/api/transfers").get_json()) == 1
    assert client.delete(f"/api/transfers/{t['id']}").status_code == 204
    assert client.get("/api/transfers").get_json() == []


def test_validation(client):
    src, dst = _accounts(client)
    assert _transfer(client, src, dst, amount=0).status_code == 400
    assert _transfer(client, src, src).status_code == 400
    assert _transfer(client, src, dst, to_account_id=999).status_code == 400
    assert _transfer(client, src, dst, schedule={"type": "none"}).status_code == 400
    assert _transfer(client, src, dst, schedule={"type": "once"}).status_code == 400
    assert _transfer(client, src, dst, schedule={"type": "once", "anchor_date": "2026-12-04"}).status_code == 201


def test_deleting_account_removes_its_transfers(client):
    src, dst = _accounts(client)
    _transfer(client, src, dst)
    client.delete(f"/api/accounts/{src['id']}")
    assert client.get("/api/transfers").get_json() == []


def test_once_schedule():
    once = {"type": "once", "anchor_date": "2026-12-04", "day": None, "weekday": None,
            "week_ordinal": None, "interval_weeks": None}
    assert sched_mod.next_occurrence(once, date(2026, 12, 1)) == date(2026, 12, 4)
    assert sched_mod.next_occurrence(once, date(2026, 12, 4), inclusive=True) == date(2026, 12, 4)
    assert sched_mod.next_occurrence(once, date(2026, 12, 4), inclusive=False) is None


# Overview maths with transfers, on the same fixture household as test_overview.

JOINT = {"id": 20, "profile_id": 3, "owner": "Household", "name": "Joint Bills", "role": "bills", "bank": "",
         "balance": 626.0, "balance_updated": "2026-11-30", "sort_order": 0}
JAKE_INCOME = {"id": 21, "profile_id": 1, "owner": "Jake", "name": "Income", "role": "income", "bank": "",
               "balance": 347.01, "balance_updated": "2026-11-30", "sort_order": 0}
LISA_SAVINGS = {"id": 22, "profile_id": 2, "owner": "Lisa", "name": "Savings", "role": "savings", "bank": "",
                "balance": 860.0, "balance_updated": "2026-11-30", "sort_order": 0}
FRESH = [dict(a, balance_updated="2026-11-30") for a in ACCOUNTS] + [JOINT, JAKE_INCOME, LISA_SAVINGS]
HOUSE_ITEMS = ITEMS + [
    {"id": 10, "profile_id": 3, "bucket": "needs", "name": "Rent", "amount": 575.0, "account_id": 20, "schedule": _monthday(1)},
    {"id": 11, "profile_id": 3, "bucket": "needs", "name": "Council tax", "amount": 135.54, "account_id": 20, "schedule": _monthday(8)},
]
TOPUP = {"id": 1, "name": "To Household Joint Bills", "amount": 84.54, "from_account_id": 21, "to_account_id": 20,
         "from_profile_id": 1, "to_profile_id": 3, "from_name": "Jake Income", "to_name": "Household Joint Bills",
         "schedule": _monthday(2)}


def _ov(transfers):
    settings = {p["id"]: _settings() for p in PROFILES}
    return build_overview(PROFILES, settings, INCOME, HOUSE_ITEMS, FRESH, TODAY, 14, transfers)


def test_without_transfer_joint_bills_fall_short():
    ov = _ov([])
    assert any(x["type"] == "Shortfall" and x["person"] == "Household" for x in ov["exceptions"])


def test_transfer_covers_joint_bills_and_shows_both_legs():
    ov = _ov([TOPUP])
    assert not any(x["type"] == "Shortfall" and x["person"] == "Household" for x in ov["exceptions"])
    legs = [e for e in ov["events"] if e["source"]["type"] == "transfer"]
    assert [(e["person"], e["amount"]) for e in legs] == [("Household", 84.54), ("Jake", -84.54)]
    council = next(e for e in ov["events"] if e["name"] == "Council tax")
    assert council["balance_after"] == 0.0


def test_cross_person_transfer_moves_budget():
    ov = _ov([TOPUP])
    people = {p["name"]: p for p in ov["people"]}
    assert people["Household"]["budget"]["transfers_in"] == 84.54
    assert people["Jake"]["budget"]["transfers_out"] == 84.54
    # No UC in this fixture, so the household is short by bills less the top-up.
    assert people["Household"]["budget"]["free"] == round(-710.54 + 84.54, 2)
    assert ov["totals"]["budget"]["free"] == round(sum(p["budget"]["free"] for p in ov["people"]), 2)


def test_shortfall_suggests_own_savings_first():
    ov = _ov([TOPUP])
    lisa = next(x for x in ov["exceptions"] if x["type"] == "Shortfall" and x["person"] == "Lisa")
    assert lisa["suggestion"]["from_account_id"] == 22
    assert lisa["suggestion"]["amount"] == 36.22
    assert lisa["suggestion"]["date"] == "2026-12-06"
    assert "Lisa Savings" in lisa["action"]
