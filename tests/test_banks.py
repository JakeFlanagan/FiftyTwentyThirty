"""Bank connectors, sync and reconciliation against fake bank APIs."""

from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from backend import reconcile
from backend.routes import connections as connections_routes


class Resp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        if isinstance(self._body, str):
            raise ValueError("not json")
        return self._body

    @property
    def text(self):
        return self._body if isinstance(self._body, str) else ""


class FakeHTTP:
    """Routes (method, url) to handler(params, body) -> (status, json)."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def _go(self, method, url, params=None, json=None, data=None, headers=None, auth=None, **_):
        self.calls.append((method, url, params, json or data, headers))
        if auth:
            headers = {**(headers or {}), "auth": auth}
        for (m, prefix), handler in self.routes.items():
            if m == method and url.startswith(prefix):
                status, body = handler(params or {}, json or data or {}, headers or {})
                return Resp(status, body)
        return Resp(404, {"error": f"no fake for {method} {url}"})

    def get(self, url, **kw):
        return self._go("GET", url, **kw)

    def post(self, url, **kw):
        return self._go("POST", url, **kw)


TODAY = date.today()
D = lambda n: (TODAY - timedelta(days=n)).isoformat()


@pytest.fixture()
def people(client):
    profiles = client.get("/api/profiles").get_json()
    return profiles[0]["id"], profiles[1]["id"]


def _use(http):
    connections_routes.HTTP = http


@pytest.fixture(autouse=True)
def _reset_http():
    yield
    connections_routes.HTTP = None


# --- Starling ---------------------------------------------------------------

def starling_http():
    return FakeHTTP({
        ("GET", "https://api.starlingbank.com/api/v2/accounts/acc-1/balance"):
            lambda p, b, h: (200, {"effectiveBalance": {"minorUnits": 21275}}),
        ("GET", "https://api.starlingbank.com/api/v2/accounts"):
            lambda p, b, h: (200, {"accounts": [{"accountUid": "acc-1", "defaultCategory": "cat-1", "name": "Personal"}]})
            if h.get("Authorization") == "Bearer good" else (401, {}),
        ("GET", "https://api.starlingbank.com/api/v2/account/acc-1/spaces"):
            lambda p, b, h: (200, {"savingsGoals": [{"savingsGoalUid": "g1", "name": "Holiday", "totalSaved": {"minorUnits": 50000}}],
                                   "spendingSpaces": []}),
        ("GET", "https://api.starlingbank.com/api/v2/feed/account/acc-1/category/cat-1/transactions-between"):
            lambda p, b, h: (200, {"feedItems": [
                {"feedItemUid": "f1", "amount": {"minorUnits": 2499}, "direction": "OUT", "transactionTime": f"{D(3)}T08:00:00.000Z",
                 "counterPartyName": "PureGym", "status": "SETTLED"},
                {"feedItemUid": "f2", "amount": {"minorUnits": 100}, "direction": "OUT", "transactionTime": f"{D(2)}T08:00:00.000Z",
                 "counterPartyName": "Declined", "status": "DECLINED"},
                {"feedItemUid": "f3", "amount": {"minorUnits": 20000}, "direction": "OUT", "transactionTime": f"{D(4)}T07:00:00.000Z",
                 "counterPartyName": "Holiday", "status": "SETTLED"},
            ]}),
        ("GET", "https://api.starlingbank.com/api/v2/feed/account/acc-1/category/g1/transactions-between"):
            lambda p, b, h: (200, {"feedItems": [
                {"feedItemUid": "g-f3", "amount": {"minorUnits": 20000}, "direction": "IN", "transactionTime": f"{D(4)}T07:00:00.000Z",
                 "counterPartyName": "Personal", "status": "SETTLED"},
            ]}),
    })


def test_starling_connect_link_and_sync(client, people):
    _use(starling_http())
    bad = client.post("/api/connections", json={"provider": "starling", "params": {"token": "nope"}})
    assert bad.status_code == 400
    resp = client.post("/api/connections", json={"provider": "starling", "params": {"token": "good"}}).get_json()
    assert resp["connected"]
    conn = client.get("/api/connections").get_json()[0]
    assert conn["status"] == "active"
    assert [r["id"] for r in conn["remote_accounts"]] == ["acc:acc-1:cat-1", "goal:acc-1:g1"]

    link = client.post(f"/api/connections/{conn['id']}/link", json={
        "remote_id": "acc:acc-1:cat-1", "new": {"profile_id": people[1], "name": "Bills", "role": "bills"},
    }).get_json()
    client.post(f"/api/connections/{conn['id']}/link", json={
        "remote_id": "goal:acc-1:g1", "new": {"profile_id": people[1], "name": "Holiday", "role": "savings"},
    })
    result = client.post(f"/api/connections/{conn['id']}/sync").get_json()
    assert result["ok"] and result["accounts"] == 2 and result["new_transactions"] == 3

    accounts = {a["name"]: a for a in client.get("/api/accounts").get_json()}
    assert accounts["Bills"]["balance"] == 212.75
    assert accounts["Bills"]["balance_source"] == "starling"
    assert accounts["Holiday"]["balance"] == 500.0
    txns = client.get(f"/api/accounts/{link['account_id']}/transactions").get_json()
    assert [(t["amount"], t["description"]) for t in txns] == [(-24.99, "PureGym"), (-200.0, "Holiday")]
    space_txns = client.get(f"/api/accounts/{accounts['Holiday']['id']}/transactions").get_json()
    assert [(t["amount"], t["description"]) for t in space_txns] == [(200.0, "Personal")]

    # A planned move from the main balance into the space matches on both sides.
    client.post("/api/transfers", json={
        "amount": 200, "from_account_id": link["account_id"], "to_account_id": accounts["Holiday"]["id"],
        "schedule": {"type": "monthday", "day": (TODAY - timedelta(days=4)).day},
    })
    recent = [r for r in client.get("/api/overview").get_json()["recent"] if r["kind"] == "transfer"]
    assert sorted(r["state"] for r in recent) == ["done", "done"]

    # Tokens are stored encrypted, never as plain text.
    from backend.db import get_connection
    raw = get_connection().execute("SELECT secrets FROM connections").fetchone()["secrets"]
    assert "good" not in raw


def test_revoked_token_marks_connection_expired(client, people):
    _use(starling_http())
    client.post("/api/connections", json={"provider": "starling", "params": {"token": "good"}})
    from backend.db import get_connection
    from backend.vault import seal
    db = get_connection()
    db.execute("UPDATE connections SET secrets = ?", (seal({"token": "revoked"}),))
    db.commit()
    cid = client.get("/api/connections").get_json()[0]["id"]
    result = client.post(f"/api/connections/{cid}/sync").get_json()
    assert not result["ok"]
    assert client.get("/api/connections").get_json()[0]["status"] == "expired"


# --- SimpleFIN ------------------------------------------------------------

import base64
from datetime import datetime, time, timezone


def _ts(days_ago):
    return int(datetime.combine(TODAY - timedelta(days=days_ago), time(12), timezone.utc).timestamp())


SF_TOKEN = base64.b64encode(b"https://bridge.example/simplefin/claim/abc").decode()


def simplefin_http():
    claimed = {"n": 0}

    def claim(p, b, h):
        claimed["n"] += 1
        return (200, "https://user:pw@bridge.example/simplefin") if claimed["n"] == 1 else (403, "")

    def accounts(p, b, h):
        if h.get("auth") != ("user", "pw"):
            return 403, {}
        return 200, {"errors": ["Lisa's Barclays needs logging in again"], "accounts": [
            {"id": "ACT-1", "name": "Bills", "currency": "GBP", "balance": "212.75", "balance-date": _ts(0),
             "org": {"name": "Starling", "domain": "starlingbank.com"},
             "transactions": [
                 {"id": "T1", "posted": _ts(3), "amount": "-24.99", "description": "PUREGYM", "payee": "PureGym"},
                 {"id": "T2", "posted": 0, "transacted_at": _ts(1), "amount": "-5.00", "description": "Coffee", "pending": True},
                 {"id": "T0", "posted": _ts(200), "amount": "-1.00", "description": "Ancient"},
             ]},
            {"id": "ACT-2", "name": "Saver", "currency": "GBP", "balance": "1000.00", "balance-date": _ts(0),
             "org": {"name": "Monzo"}, "transactions": []},
        ]}

    return FakeHTTP({
        ("POST", "https://bridge.example/simplefin/claim/abc"): claim,
        ("GET", "https://bridge.example/simplefin/accounts"): accounts,
    })


def test_simplefin_claim_link_and_sync(client, people):
    http = simplefin_http()
    _use(http)
    bad = client.post("/api/connections", json={"provider": "simplefin", "params": {"token": "not a token!"}})
    assert bad.status_code == 400
    resp = client.post("/api/connections", json={"provider": "simplefin", "params": {"token": SF_TOKEN}}).get_json()
    assert resp["connected"]
    again = client.post("/api/connections", json={"provider": "simplefin", "params": {"token": SF_TOKEN}})
    assert again.status_code == 400 and "already been used" in again.get_json()["error"]

    conn = next(c for c in client.get("/api/connections").get_json() if c["status"] == "active")
    assert [(r["id"], r["name"]) for r in conn["remote_accounts"]] == [("ACT-1", "Starling · Bills"), ("ACT-2", "Monzo · Saver")]
    link = client.post(f"/api/connections/{conn['id']}/link", json={
        "remote_id": "ACT-1", "new": {"profile_id": people[1], "name": "Bills", "role": "bills"},
    }).get_json()
    client.post(f"/api/connections/{conn['id']}/link", json={
        "remote_id": "ACT-2", "new": {"profile_id": people[1], "name": "Saver", "role": "savings"},
    })

    before = len([c for c in http.calls if c[0] == "GET"])
    result = client.post(f"/api/connections/{conn['id']}/sync").get_json()
    assert result["ok"] and result["accounts"] == 2 and result["new_transactions"] == 2
    assert result["warnings"] == ["Lisa's Barclays needs logging in again"]
    # One fetch answers every account, to stay inside the aggregator's daily limit.
    assert len([c for c in http.calls if c[0] == "GET"]) - before == 1

    accounts = {a["name"]: a for a in client.get("/api/accounts").get_json()}
    assert accounts["Bills"]["balance"] == 212.75 and accounts["Bills"]["balance_source"] == "simplefin"
    assert accounts["Saver"]["balance"] == 1000.0
    txns = client.get(f"/api/accounts/{link['account_id']}/transactions").get_json()
    assert sorted((t["amount"], t["description"], t["status"]) for t in txns) == [
        (-24.99, "PureGym · PUREGYM", "booked"), (-5.0, "Coffee", "pending")]
    conn = next(c for c in client.get("/api/connections").get_json() if c["id"] == conn["id"])
    assert conn["last_sync"] and "Barclays" in conn["last_error"]

    from backend.db import get_connection
    raw = get_connection().execute("SELECT secrets FROM connections WHERE id = ?", (conn["id"],)).fetchone()["secrets"]
    assert "pw@" not in raw


def test_simplefin_follows_bank_renames(client, people):
    http = simplefin_http()
    _use(http)
    client.post("/api/connections", json={"provider": "simplefin", "params": {"token": SF_TOKEN}})
    cid = client.get("/api/connections").get_json()[0]["id"]
    client.post(f"/api/connections/{cid}/link", json={
        "remote_id": "ACT-1", "new": {"profile_id": people[1], "name": "My bills", "role": "bills"}})
    client.post(f"/api/connections/{cid}/link", json={
        "remote_id": "ACT-2", "new": {"profile_id": people[1], "name": "Monzo · Saver", "role": "savings"}})
    first = client.post(f"/api/connections/{cid}/sync").get_json()
    # The auto-made long label is tidied; a name typed in the app is kept.
    assert [(r["from"], r["to"]) for r in first["renamed"]] == [("Monzo · Saver", "Saver")]
    names = sorted((a["name"], a["bank"]) for a in client.get("/api/accounts").get_json())
    assert names == [("My bills", "SimpleFIN"), ("Saver", "Monzo")]

    # Renamed at the bank: the app follows.
    handler = http.routes[("GET", "https://bridge.example/simplefin/accounts")]
    def renamed(p, b, h):
        status, body = handler(p, b, h)
        body["accounts"][0]["name"] = "Household Bills"
        return status, body
    http.routes[("GET", "https://bridge.example/simplefin/accounts")] = renamed
    second = client.post(f"/api/connections/{cid}/sync").get_json()
    assert [r["to"] for r in second["renamed"]] == ["Household Bills"]
    names = sorted((a["name"], a["bank"]) for a in client.get("/api/accounts").get_json())
    assert names == [("Household Bills", "Starling"), ("Saver", "Monzo")]


# --- Monzo ------------------------------------------------------------------

def monzo_http(approved):
    def token(p, body, h):
        assert body["client_secret"] == "shh"
        return 200, {"access_token": "at", "refresh_token": "rt", "expires_in": 21600}

    def accounts(p, b, h):
        if not approved["yes"]:
            return 403, {"code": "forbidden.insufficient_permissions"}
        return 200, {"accounts": [{"id": "acc_1", "type": "uk_retail", "closed": False}]}

    return FakeHTTP({
        ("POST", "https://api.monzo.com/oauth2/token"): token,
        ("GET", "https://api.monzo.com/accounts"): accounts,
        ("GET", "https://api.monzo.com/pots"): lambda p, b, h: (200, {"pots": [{"id": "pot_1", "name": "Bills", "balance": 12345, "deleted": False}]}),
        ("GET", "https://api.monzo.com/balance"): lambda p, b, h: (200, {"balance": 34701}),
        ("GET", "https://api.monzo.com/transactions"): lambda p, b, h: (200, {"transactions": [
            {"id": "tx_1", "amount": -8454, "created": f"{D(1)}T10:00:00Z", "description": "JOINT", "settled": "x",
             "merchant": None},
        ]}),
    })


def test_monzo_oauth_approval_and_sync(client, people, monkeypatch):
    monkeypatch.setenv("MONZO_CLIENT_ID", "cid")
    monkeypatch.setenv("MONZO_CLIENT_SECRET", "shh")
    approved = {"yes": False}
    _use(monzo_http(approved))
    start = client.post("/api/connections", json={"provider": "monzo"}).get_json()
    q = parse_qs(urlparse(start["redirect"]).query)
    assert start["redirect"].startswith("https://auth.monzo.com/") and q["client_id"] == ["cid"]

    back = client.get(f"/api/connect/callback?code=abc&state={q['state'][0]}")
    assert back.status_code == 302 and "connected=" in back.headers["Location"]
    conn = client.get("/api/connections").get_json()[0]
    assert conn["status"] == "awaiting_approval"

    ov = client.get("/api/overview").get_json()
    assert ov["exceptions"] == [] or all(x["type"] != "Approve" for x in ov["exceptions"])  # no linked owner yet

    assert client.post(f"/api/connections/{conn['id']}/accounts").status_code == 400
    approved["yes"] = True
    refreshed = client.post(f"/api/connections/{conn['id']}/accounts").get_json()
    assert refreshed["status"] == "active"
    assert [r["id"] for r in refreshed["remote_accounts"]] == ["acc:acc_1", "pot:acc_1:pot_1"]

    client.post(f"/api/connections/{conn['id']}/link", json={
        "remote_id": "acc:acc_1", "new": {"profile_id": people[0], "name": "Income", "role": "income"},
    })
    result = client.post(f"/api/connections/{conn['id']}/sync").get_json()
    assert result["ok"] and result["new_transactions"] == 1
    acc = client.get("/api/accounts").get_json()[0]
    assert acc["balance"] == 347.01


def test_callback_with_unknown_state(client):
    resp = client.get("/api/connect/callback?code=x&state=nope")
    assert resp.status_code == 302 and "connect_error" in resp.headers["Location"]


def test_unconfigured_provider_is_refused(client, monkeypatch):
    monkeypatch.delenv("MONZO_CLIENT_ID", raising=False)
    resp = client.post("/api/connections", json={"provider": "monzo"})
    assert resp.status_code == 400 and "MONZO_CLIENT_ID" in resp.get_json()["error"]
    providers = {p["id"]: p for p in client.get("/api/connections/providers").get_json()}
    assert providers["starling"]["available"] and not providers["monzo"]["available"]


# --- Enable Banking -----------------------------------------------------------

@pytest.fixture()
def eb_key(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    monkeypatch.setenv("ENABLE_BANKING_APP_ID", "app-123")
    monkeypatch.setenv("ENABLE_BANKING_KEY", pem)
    monkeypatch.setenv("PUBLIC_URL", "https://budget.example")
    return key.public_key()


def eb_http(public_key, seen):
    def authed(handler):
        def wrapped(p, b, h):
            token = h["Authorization"].split(" ", 1)[1]
            claims = jwt.decode(token, public_key, algorithms=["RS256"], audience="api.enablebanking.com")
            assert claims["iss"] == "enablebanking.com"
            assert jwt.get_unverified_header(token)["kid"] == "app-123"
            return handler(p, b, h)
        return wrapped

    def auth(p, body, h):
        seen["auth"] = body
        return 200, {"url": "https://bank.example/login"}

    return FakeHTTP({
        ("GET", "https://api.enablebanking.com/aspsps"): authed(lambda p, b, h: (200, {"aspsps": [
            {"name": "Nationwide", "country": "GB", "maximum_consent_validity": 7776000, "psu_types": ["personal"]},
            {"name": "BizBank", "country": "GB", "psu_types": ["business"]},
        ]})),
        ("POST", "https://api.enablebanking.com/auth"): authed(auth),
        ("POST", "https://api.enablebanking.com/sessions"): authed(lambda p, b, h: (200, {
            "session_id": "s1", "access": {"valid_until": f"{(TODAY + timedelta(days=10)).isoformat()}T00:00:00+00:00"},
            "accounts": [{"uid": "u1", "name": "FlexAccount", "account_id": {"other": {"identification": "12345678"}}}],
        })),
        ("GET", "https://api.enablebanking.com/accounts/u1/balances"): authed(lambda p, b, h: (200, {"balances": [
            {"balance_type": "ITAV", "balance_amount": {"amount": "999.00"}},
            {"balance_type": "CLBD", "balance_amount": {"amount": "860.00"}, "credit_debit_indicator": "CRDT"},
        ]})),
        ("GET", "https://api.enablebanking.com/accounts/u1/transactions"): authed(lambda p, b, h: (200, {
            "transactions": [
                {"entry_reference": "e1", "transaction_amount": {"amount": "36.22"}, "credit_debit_indicator": "DBIT",
                 "status": "BOOK", "booking_date": D(1), "remittance_information": ["TO BILLS"]},
                {"entry_reference": "e2", "transaction_amount": {"amount": "5.00"}, "credit_debit_indicator": "DBIT",
                 "status": "RJCT", "booking_date": D(1)},
            ], "continuation_key": None,
        })),
    })


def test_enable_banking_flow(client, people, eb_key):
    seen = {}
    _use(eb_http(eb_key, seen))
    banks = client.get("/api/connections/enablebanking/banks").get_json()
    assert [b["name"] for b in banks] == ["Nationwide"]

    start = client.post("/api/connections", json={"provider": "enablebanking", "params": {"bank": "Nationwide"}}).get_json()
    assert start["redirect"] == "https://bank.example/login"
    assert seen["auth"]["redirect_url"] == "https://budget.example/api/connect/callback"
    assert seen["auth"]["aspsp"] == {"name": "Nationwide", "country": "GB"}
    state = seen["auth"]["state"]

    assert client.get(f"/api/connect/callback?code=c1&state={state}").status_code == 302
    conn = client.get("/api/connections").get_json()[0]
    assert conn["status"] == "active" and conn["label"] == "Nationwide"
    assert conn["remote_accounts"][0]["name"] == "FlexAccount ••5678"

    client.post(f"/api/connections/{conn['id']}/link", json={
        "remote_id": "u1", "new": {"profile_id": people[1], "name": "Savings", "role": "savings"},
    })
    result = client.post(f"/api/connections/{conn['id']}/sync").get_json()
    assert result == {"ok": True, "accounts": 1, "new_transactions": 1, "errors": [], "warnings": [], "renamed": []}
    acc = client.get("/api/accounts").get_json()[0]
    assert acc["balance"] == 860.0

    # Expiring within a fortnight shows as a renewal on the overview.
    ov = client.get("/api/overview").get_json()
    renew = [x for x in ov["exceptions"] if x["type"] == "Renewal"]
    assert renew and renew[0]["person"] == "Profile B"


# --- Reconciliation -----------------------------------------------------------

def _event(d, amount, acc=1, sid=1, kind="needs"):
    return {"date": d, "amount": amount, "account_id": acc, "kind": kind, "profile_id": 1, "person": "A",
            "name": "Phone", "source": {"type": "line_item", "id": sid}}


def test_match_tolerates_drift_and_dates():
    d = date(2026, 12, 7)
    events = [_event(d, -162.50), _event(d, -18.00, sid=2)]
    txns = [
        {"id": 1, "account_id": 1, "date": "2026-12-08", "amount": -170.00},
        {"id": 2, "account_id": 1, "date": "2026-12-20", "amount": -18.00},
    ]
    m = reconcile.match(events, txns)
    assert m[reconcile.event_key(events[0])]["id"] == 1
    assert reconcile.event_key(events[1]) not in m


def test_missed_needs_data_past_grace():
    d = date(2026, 12, 1)
    e = _event(d, -18.0)
    accounts = [{"id": 1, "txn_through": "2026-12-02"}]
    assert reconcile.missed([e], {}, accounts, date(2026, 12, 5)) == []
    accounts = [{"id": 1, "txn_through": "2026-12-04"}]
    assert reconcile.missed([e], {}, accounts, date(2026, 12, 5)) == [e]
    assert reconcile.missed([e], {}, accounts, date(2026, 12, 5), {reconcile.event_key(e)}) == []


def test_split_payment_matches_bill():
    d = date(2026, 11, 22)
    e = {**_event(d, -7.99), "name": "Ring"}
    txns = [
        {"id": 1, "account_id": 1, "date": "2026-11-23", "amount": -4.99, "description": "Card 50, Ring Solo Plan"},
        {"id": 2, "account_id": 1, "date": "2026-11-23", "amount": -3.00, "description": "Card 50, Ring Ai Solo Plan"},
        {"id": 3, "account_id": 1, "date": "2026-11-23", "amount": -3.00, "description": "Coffee"},
    ]
    m = reconcile.match([e], txns)[reconcile.event_key(e)]
    assert m["amount"] == -7.99 and sorted(p["id"] for p in m["parts"]) == [1, 2]
    # Two unrelated payments that happen to add up don't count.
    other = {**_event(d, -6.0, sid=9), "name": "Gym"}
    assert reconcile.match([other], txns) == {}


def test_missed_waits_for_data_not_sync_date():
    """Synced on the 1st, but the bank's newest transaction is the 25th: a bill
    due on the 28th isn't known to be missed yet."""
    e = _event(date(2026, 11, 28), -12.99)
    accounts = [{"id": 1, "txn_through": "2026-12-01"}]
    txns = [{"id": 1, "account_id": 1, "date": "2026-11-25", "amount": -5.0}]
    assert reconcile.missed([e], {}, accounts, date(2026, 12, 1), transactions=txns) == []
    txns.append({"id": 2, "account_id": 1, "date": "2026-11-30", "amount": -1.0})
    assert reconcile.missed([e], {}, accounts, date(2026, 12, 2), transactions=txns) == [e]


def test_overview_reports_missed_and_done(client, people):
    jake = people[0]
    acc = client.post(f"/api/profiles/{jake}/accounts", json={"name": "Bills", "role": "bills", "balance": 100}).get_json()
    day_paid = (TODAY - timedelta(days=4)).day
    day_missed = (TODAY - timedelta(days=6)).day
    client.post(f"/api/profiles/{jake}/line_items", json={"bucket": "needs", "name": "Paid bill", "amount": 20,
                "schedule": {"type": "monthday", "day": day_paid}, "account_id": acc["id"]})
    client.post(f"/api/profiles/{jake}/line_items", json={"bucket": "needs", "name": "Missed bill", "amount": 30,
                "schedule": {"type": "monthday", "day": day_missed}, "account_id": acc["id"]})
    csv = f"Date,Description,Amount\n{TODAY - timedelta(days=4):%d/%m/%Y},PAID BILL,-20.00\n{TODAY:%d/%m/%Y},COFFEE,-3.00\n"
    client.post(f"/api/accounts/{acc['id']}/statement/import", json={"text": csv})

    ov = client.get("/api/overview").get_json()
    states = {r["name"]: r["state"] for r in ov["recent"]}
    assert states["Paid bill"] == "done"
    assert states["Missed bill"] == "missed"
    missed = next(x for x in ov["exceptions"] if x["type"] == "Missed payment")
    assert client.post("/api/dismissals", json={"key": missed["dismiss_key"]}).status_code == 204
    ov = client.get("/api/overview").get_json()
    assert not any(x["type"] == "Missed payment" for x in ov["exceptions"])
