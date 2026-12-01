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


# --- Weekly spending money worked out from Wants ------------------------------

from datetime import date as _date

from backend import overview as ov_mod


def _settings(day=1, wants=0.3):
    return {"schedule_type": "monthday", "schedule_day": day, "weekday": None, "week_ordinal": None,
            "interval_weeks": None, "anchor_date": None, "needs_pct": 0.5, "wants_pct": wants, "savings_pct": 0.2,
            "needs_label": "Needs", "wants_label": "Wants", "savings_label": "Savings"}


def test_weekly_allowance_is_wants_left_over_days_to_payday():
    settings = {2: _settings(day=1)}
    budget = ov_mod.person_budget(settings[2], [{"amount": 1000}], [{"bucket": "wants", "amount": 20}])
    assert ov_mod.wants_left(budget) == 280.0
    weekly = {"id": 7, "amount": 0, "amount_mode": "wants_weekly", "to_profile_id": 2,
              "schedule": {"type": "interval_weeks", "interval_weeks": 1, "anchor_date": "2026-12-04",
                           "day": None, "weekday": None, "week_ordinal": None}}
    got = ov_mod.allowance_amounts([weekly], {2: budget}, settings, _date(2026, 12, 1), _date(2027, 1, 1))
    # Fridays 4, 11, 18, 25 Dec; payday 1 Jan. The top-ups start on the 4th,
    # so they cover 28 of the cycle's 31 days: 280 x 28/31 over 4 weeks, level.
    assert [got[(7, _date(2026, 12, d))] for d in (4, 11, 18, 25)] == [63.23, 63.23, 63.23, 63.23]


def test_week_across_payday_borrows_from_next_cycle():
    """Payday the 3rd, transfers on Fridays. The 1 Jan transfer has two days
    left in December's money and five days from January's, and January then
    spreads what's left after those five days."""
    settings = {1: _settings(day=3)}
    budget = ov_mod.person_budget(settings[1], [{"amount": 2778.68}], [{"bucket": "wants", "amount": 438}])
    left = ov_mod.wants_left(budget)
    assert left == 395.6
    weekly = {"id": 1, "amount": 0, "amount_mode": "wants_weekly", "to_profile_id": 1,
              "schedule": {"type": "interval_weeks", "interval_weeks": 1, "anchor_date": "2026-12-04",
                           "day": None, "weekday": None, "week_ordinal": None}}
    got = ov_mod.allowance_amounts([weekly], {1: budget}, settings, _date(2026, 12, 4), _date(2027, 1, 30))
    dec = [got[(1, _date(2026, 12, d))] for d in (4, 11, 18, 25)]
    # Started on the 4th, a day into the cycle: 30 of 31 days to fund.
    assert all(abs(x - left * 30 / 31 / 30 * 7) < 0.02 for x in dec)
    jan1 = got[(1, _date(2027, 1, 1))]
    jan_rate = left / 31
    assert abs(jan1 - (left * 30 / 31 - sum(dec) + jan_rate * 5)) < 0.02
    # January: 395.60 less the five days already paid, over the 26 days from the 8th.
    assert got[(1, _date(2027, 1, 8))] == round((left - jan_rate * 5) / 26 * 7, 2)
    assert 85 < jan1 < 95


def test_private_account_is_only_a_destination(client):
    jake = client.get("/api/profiles").get_json()[0]["id"]
    bills = client.post(f"/api/profiles/{jake}/accounts", json={"name": "Bills", "role": "bills", "balance": 500}).get_json()
    card = client.post(f"/api/profiles/{jake}/accounts", json={"name": "Card", "role": "spending", "balance": 0,
                                                               "private": True}).get_json()
    assert card["private"] == 1
    resp = client.post("/api/transfers", json={
        "amount_mode": "wants_weekly", "from_account_id": bills["id"], "to_account_id": card["id"],
        "schedule": {"type": "interval_weeks", "interval_weeks": 1, "anchor_date": "2026-01-02"},
    })
    assert resp.status_code == 201 and resp.get_json()["amount_mode"] == "wants_weekly"
    ov = client.get("/api/overview").get_json()
    legs = [e for e in ov["events"] if e["kind"] == "transfer"]
    assert legs and all(e["account_id"] == bills["id"] for e in legs)
    assert not any(x["account_id"] == card["id"] for x in ov["exceptions"])
    once = client.post("/api/transfers", json={
        "amount_mode": "wants_weekly", "from_account_id": bills["id"], "to_account_id": card["id"],
        "schedule": {"type": "once", "anchor_date": "2026-01-02"},
    })
    assert once.status_code == 400


def test_monthly_schedule_with_start_date():
    from datetime import date as d
    from backend import schedule as sm
    s = {"type": "monthday", "day": 16, "weekday": None, "week_ordinal": None, "interval_weeks": None,
         "anchor_date": "2027-01-01"}
    assert sm.next_occurrence(s, d(2026, 12, 1)) == d(2027, 1, 16)
    assert sm.next_occurrence(s, d(2027, 1, 16), inclusive=False) == d(2027, 2, 16)
    assert sm.next_occurrence({**s, "anchor_date": None}, d(2026, 12, 1)) == d(2026, 12, 16)
