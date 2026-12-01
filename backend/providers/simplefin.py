"""SimpleFIN, the open read-only protocol that BankSync and SimpleFIN Bridge serve.

The user creates SimpleFIN access at their aggregator and pastes the setup
token here. The token is a base64 claim URL that works once: posting to it
returns an access URL with credentials in it, which is what gets stored.

One GET of /accounts returns every shared account with its balance and
transactions, and aggregators cap how often that can be called. So each
provider instance (one per sync run) fetches once and answers balance and
transaction lookups from that copy.
"""

import base64
import binascii
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit

from backend.providers.base import Provider, ProviderError

HISTORY_DAYS = 89


def _split_access_url(access_url):
    """https://user:pass@host/path -> ("https://host/path", (user, pass))."""
    parts = urlsplit(access_url)
    if parts.scheme != "https" or not parts.username:
        raise ProviderError("SimpleFIN: the server returned an access URL that isn't usable")
    host = parts.hostname + (f":{parts.port}" if parts.port else "")
    base = urlunsplit((parts.scheme, host, parts.path.rstrip("/"), "", ""))
    return base, (parts.username, parts.password or "")


def _epoch_date(value):
    try:
        value = int(value or 0)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    return datetime.fromtimestamp(value, timezone.utc).date()


def _amount(raw):
    try:
        return round(float(raw), 2)
    except (TypeError, ValueError):
        return None


class SimpleFIN(Provider):
    id = "simplefin"
    label = "SimpleFIN"
    kind = "token"
    note = "Paste a SimpleFIN setup token from BankSync or SimpleFIN Bridge. It reads every bank linked there."

    def __init__(self, http=None):
        super().__init__(http)
        self._data = None

    # Connecting ------------------------------------------------------------
    def start(self, state, params):
        token = "".join(((params or {}).get("token") or "").split())
        if not token:
            raise ProviderError("Paste the SimpleFIN setup token.")
        try:
            claim_url = base64.b64decode(token + "=" * (-len(token) % 4), validate=True).decode().strip()
        except (binascii.Error, UnicodeDecodeError):
            raise ProviderError("That isn't a SimpleFIN setup token. Copy the whole token again.") from None
        if not claim_url.startswith("https://"):
            raise ProviderError("That isn't a SimpleFIN setup token. Copy the whole token again.")
        resp = self.http.post(claim_url, headers={"Content-Length": "0"}, timeout=30)
        if resp.status_code == 403:
            raise ProviderError("That setup token has already been used or has expired. Create a new one.")
        if resp.status_code >= 400:
            raise ProviderError(f"SimpleFIN: claiming the token failed ({resp.status_code})")
        access_url = (resp.text or "").strip()
        _split_access_url(access_url)
        return {"secrets": {"access_url": access_url}, "valid_until": None, "status": "active", "label": "SimpleFIN"}

    # Data --------------------------------------------------------------------
    def _fetch(self, secrets):
        if self._data is not None:
            return self._data
        base, auth = _split_access_url(secrets["access_url"])
        start = datetime.now(timezone.utc) - timedelta(days=HISTORY_DAYS)
        resp = self.http.get(
            base + "/accounts", auth=auth, timeout=60,
            params={"start-date": int(start.timestamp()), "pending": 1},
        )
        if resp.status_code == 402:
            raise ProviderError("SimpleFIN: the subscription at your aggregator needs paying", reauth=True)
        data = self._check(resp, "accounts")
        self._data = data
        return data

    def warnings(self, secrets):
        """Messages the server attaches, e.g. a bank that needs logging in again."""
        data = self._fetch(secrets)
        out = [e for e in data.get("errors") or [] if isinstance(e, str)]
        out += [e.get("msg") or e.get("message") or "" for e in data.get("errlist") or [] if isinstance(e, dict)]
        return [m for m in out if m]

    def _account(self, secrets, remote_id):
        for a in self._fetch(secrets).get("accounts") or []:
            if a.get("id") == remote_id:
                return a
        raise ProviderError("SimpleFIN: that account is no longer shared")

    def list_accounts(self, secrets):
        out = []
        for a in self._fetch(secrets).get("accounts") or []:
            org = (a.get("org") or {}).get("name") or (a.get("org") or {}).get("domain") or ""
            name = a.get("name") or "Account"
            out.append({
                "id": a["id"], "name": f"{org} · {name}" if org else name,
                "kind": "account", "transactions": True, "currency": a.get("currency"),
                "bank": org, "account_name": name,
            })
        return out

    def balance(self, secrets, remote_id):
        value = _amount(self._account(secrets, remote_id).get("balance"))
        if value is None:
            raise ProviderError("SimpleFIN: the balance for that account was missing")
        return value

    def transactions(self, secrets, remote_id, since):
        out = []
        for t in self._account(secrets, remote_id).get("transactions") or []:
            when = _epoch_date(t.get("posted")) or _epoch_date(t.get("transacted_at"))
            amount = _amount(t.get("amount"))
            if when is None or amount is None or when < since:
                continue
            payee, desc, memo = (t.get(k) or "" for k in ("payee", "description", "memo"))
            parts = [payee] if payee else []
            if desc and desc != payee:
                parts.append(desc)
            if memo and memo not in parts:
                parts.append(memo)
            out.append({
                "external_id": f"sf:{t['id']}", "date": when, "amount": amount,
                "description": (" · ".join(parts) or "Transaction")[:300],
                "status": "pending" if t.get("pending") or not _epoch_date(t.get("posted")) else "booked",
            })
        return out
