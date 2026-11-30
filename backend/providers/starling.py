"""Starling direct, with a personal access token.

Create the token at developer.starlingbank.com (Personal Access, after linking
your account by scanning the QR code in the Starling app) with the scopes
account:read, balance:read, transaction:read and savings-goal:read (or
space:read). Each person's Starling login needs its own token.
"""

from datetime import date, datetime, time, timezone

from backend.providers.base import Provider, ProviderError

API = "https://api.starlingbank.com/api/v2"
_SKIP_STATUS = {"DECLINED", "REVERSED", "REFUNDED", "UPCOMING", "ACCOUNT_CHECK"}


def _minor(obj):
    return round(((obj or {}).get("minorUnits") or 0) / 100, 2)


class Starling(Provider):
    id = "starling"
    label = "Starling"
    kind = "token"
    note = "Direct to Starling with a personal access token from developer.starlingbank.com. No aggregator in the middle."

    def _get(self, secrets, path, what, params=None):
        resp = self.http.get(API + path, headers={"Authorization": f"Bearer {secrets['token']}"}, params=params, timeout=30)
        return self._check(resp, what)

    def start(self, state, params):
        token = ((params or {}).get("token") or "").strip()
        if not token:
            raise ProviderError("Paste a personal access token.")
        secrets = {"token": token}
        accounts = self.list_accounts(secrets)
        if not accounts:
            raise ProviderError("That token can't see any accounts. Link the account in the developer portal first.")
        return {"secrets": secrets, "valid_until": None, "status": "active", "label": "Starling"}

    def _spaces(self, secrets, account_uid):
        """Savings goals and spending spaces. Older and newer API versions
        expose these differently, so try both and tolerate either missing."""
        found = []
        try:
            data = self._get(secrets, f"/account/{account_uid}/spaces", "spaces")
            for g in data.get("savingsGoals", []):
                found.append((f"goal:{account_uid}:{g['savingsGoalUid']}", g.get("name", "Space"), _minor(g.get("totalSaved"))))
            for s in data.get("spendingSpaces", []):
                found.append((f"space:{account_uid}:{s['spaceUid']}", s.get("name", "Space"), _minor(s.get("balance"))))
            return found
        except ProviderError as exc:
            if exc.reauth:
                raise
        try:
            data = self._get(secrets, f"/account/{account_uid}/savings-goals", "savings goals")
            for g in data.get("savingsGoalList", []):
                found.append((f"goal:{account_uid}:{g['savingsGoalUid']}", g.get("name", "Space"), _minor(g.get("totalSaved"))))
        except ProviderError as exc:
            if exc.reauth:
                raise
        return found

    def list_accounts(self, secrets):
        data = self._get(secrets, "/accounts", "accounts")
        out = []
        for a in data.get("accounts", []):
            uid, cat = a["accountUid"], a.get("defaultCategory", "")
            out.append({"id": f"acc:{uid}:{cat}", "name": a.get("name") or "Starling account", "kind": "account", "transactions": True})
            for sid, name, _bal in self._spaces(secrets, uid):
                # Each space is its own feed category, so it has its own transactions.
                out.append({"id": sid, "name": f"Space: {name}", "kind": "space", "transactions": True})
        return out

    def balance(self, secrets, remote_id):
        kind, account_uid, rest = remote_id.split(":", 2)
        if kind == "acc":
            data = self._get(secrets, f"/accounts/{account_uid}/balance", "balance")
            return _minor(data.get("effectiveBalance") or data.get("clearedBalance"))
        for sid, _name, bal in self._spaces(secrets, account_uid):
            if sid == remote_id:
                return bal
        raise ProviderError("Starling: that space no longer exists")

    def transactions(self, secrets, remote_id, since):
        """Feed for the main account (its default category) or for one space
        (whose uid is its category). Directions are from that balance's point
        of view: moving money into a space is OUT on the main account and IN
        on the space."""
        _kind, account_uid, category = remote_id.split(":", 2)
        start = datetime.combine(since, time.min, tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        end = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        data = self._get(
            secrets, f"/feed/account/{account_uid}/category/{category}/transactions-between", "transactions",
            {"minTransactionTimestamp": start, "maxTransactionTimestamp": end},
        )
        out = []
        for f in data.get("feedItems", []):
            if f.get("status") in _SKIP_STATUS:
                continue
            amount = _minor(f.get("amount"))
            if f.get("direction") == "OUT":
                amount = -amount
            when = (f.get("transactionTime") or f.get("settlementTime") or "")[:10]
            if not when:
                continue
            description = " · ".join(x for x in (f.get("counterPartyName"), f.get("reference")) if x) or "Transaction"
            out.append({
                "external_id": f"st:{f['feedItemUid']}", "date": date.fromisoformat(when), "amount": amount,
                "description": description[:300], "status": "booked" if f.get("status") == "SETTLED" else "pending",
            })
        return out
