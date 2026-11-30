"""Monzo direct, through Monzo's developer API.

Create a confidential client at developers.monzo.com with redirect URL
PUBLIC_URL + /api/connect/callback and set MONZO_CLIENT_ID and
MONZO_CLIENT_SECRET. After logging in, access has to be approved in the
Monzo app, and Monzo asks for that again every 90 days. Each Monzo login
(you, Lisa) is its own connection.
"""

import os
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import urlencode

from backend.providers.base import Provider, ProviderError, callback_url, utcnow

API = "https://api.monzo.com"
AUTH = "https://auth.monzo.com/"
SCA_DAYS = 90


class Monzo(Provider):
    id = "monzo"
    label = "Monzo"
    kind = "oauth"
    note = "Direct to Monzo. You approve access in the Monzo app after logging in, and again every 90 days."

    def _client(self):
        return os.environ.get("MONZO_CLIENT_ID", ""), os.environ.get("MONZO_CLIENT_SECRET", "")

    def missing_config(self):
        cid, secret = self._client()
        return [n for n, v in (("MONZO_CLIENT_ID", cid), ("MONZO_CLIENT_SECRET", secret)) if not v]

    def available(self):
        return not self.missing_config()

    def start(self, state, params):
        cid, _ = self._client()
        query = urlencode({"client_id": cid, "redirect_uri": callback_url(), "response_type": "code", "state": state})
        return {"redirect": f"{AUTH}?{query}", "label": "Monzo"}

    def _token(self, form, what):
        cid, secret = self._client()
        resp = self.http.post(f"{API}/oauth2/token", data={"client_id": cid, "client_secret": secret, **form}, timeout=30)
        data = self._check(resp, what)
        return {
            "access_token": data["access_token"],
            "refresh_token": data.get("refresh_token"),
            "expires_at": (utcnow() + timedelta(seconds=int(data.get("expires_in", 21600)))).isoformat(),
        }

    def finish(self, secrets, query):
        if query.get("error"):
            raise ProviderError(f"Monzo said: {query.get('error_description') or query['error']}")
        tokens = self._token(
            {"grant_type": "authorization_code", "redirect_uri": callback_url(), "code": query.get("code", "")},
            "finishing the Monzo login",
        )
        return {
            "secrets": tokens,
            "valid_until": (utcnow() + timedelta(days=SCA_DAYS)).replace(microsecond=0).isoformat(),
            # Nothing can be read until the login is approved in the app.
            "status": "awaiting_approval",
        }

    def prepare(self, secrets):
        expires = secrets.get("expires_at")
        if expires and datetime.fromisoformat(expires) > utcnow() + timedelta(minutes=2):
            return secrets
        if not secrets.get("refresh_token"):
            raise ProviderError("Monzo: the login has expired; renew the connection", reauth=True)
        fresh = self._token({"grant_type": "refresh_token", "refresh_token": secrets["refresh_token"]}, "refreshing the Monzo login")
        return {**secrets, **fresh}

    def _get(self, secrets, path, what, params=None):
        resp = self.http.get(API + path, headers={"Authorization": f"Bearer {secrets['access_token']}"}, params=params, timeout=30)
        if resp.status_code == 403:
            raise ProviderError("Monzo: approve access in the Monzo app (Account > Settings > Privacy & security > Manage apps)", reauth=False)
        return self._check(resp, what)

    def list_accounts(self, secrets):
        out = []
        for a in self._get(secrets, "/accounts", "accounts").get("accounts", []):
            if a.get("closed"):
                continue
            name = {"uk_retail": "Current account", "uk_retail_joint": "Joint account"}.get(a.get("type"), a.get("description") or "Account")
            out.append({"id": f"acc:{a['id']}", "name": name, "kind": "account", "transactions": True})
            pots = self._get(secrets, "/pots", "pots", {"current_account_id": a["id"]}).get("pots", [])
            for p in pots:
                if not p.get("deleted"):
                    out.append({"id": f"pot:{a['id']}:{p['id']}", "name": f"Pot: {p.get('name', 'Pot')}", "kind": "pot", "transactions": False})
        return out

    def balance(self, secrets, remote_id):
        parts = remote_id.split(":")
        if parts[0] == "acc":
            data = self._get(secrets, "/balance", "balance", {"account_id": parts[1]})
            return round(data.get("balance", 0) / 100, 2)
        for p in self._get(secrets, "/pots", "pots", {"current_account_id": parts[1]}).get("pots", []):
            if p["id"] == parts[2]:
                return round(p.get("balance", 0) / 100, 2)
        raise ProviderError("Monzo: that pot no longer exists")

    def transactions(self, secrets, remote_id, since):
        parts = remote_id.split(":")
        if parts[0] != "acc":
            return []
        cursor = datetime.combine(since, time.min, tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        out, pages = [], 0
        while pages < 50:
            batch = self._get(secrets, "/transactions", "transactions", {
                "account_id": parts[1], "since": cursor, "limit": 100, "expand[]": "merchant",
            }).get("transactions", [])
            for t in batch:
                if t.get("decline_reason"):
                    continue
                merchant = t.get("merchant")
                name = merchant.get("name") if isinstance(merchant, dict) else None
                out.append({
                    "external_id": f"mz:{t['id']}", "date": date.fromisoformat(t["created"][:10]),
                    "amount": round(t.get("amount", 0) / 100, 2),
                    "description": (name or t.get("description") or "Transaction")[:300],
                    "status": "booked" if t.get("settled") else "pending",
                })
            pages += 1
            if len(batch) < 100:
                break
            cursor = batch[-1]["id"]
        return out
