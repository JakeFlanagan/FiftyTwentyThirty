"""Enable Banking: one Open Banking aggregator for most UK and EU banks.

Needs ENABLE_BANKING_APP_ID and the application's private key, either inline
in ENABLE_BANKING_KEY or as a file path in ENABLE_BANKING_KEY_FILE. Register
PUBLIC_URL + /api/connect/callback as a redirect URL in the Enable Banking
control panel.
"""

import hashlib
import os
import time
from datetime import date, timedelta
from pathlib import Path

import jwt

from backend.providers.base import Provider, ProviderError, callback_url, utcnow

API = "https://api.enablebanking.com"
# Balance types in order of preference: booked balances before available ones,
# since "available" can include an overdraft.
_BALANCE_ORDER = ("ITBD", "CLBD", "XPCD", "ITAV", "CLAV", "OPBD", "OTHR")
_SKIP_STATUS = {"CNCL", "RJCT"}
DEFAULT_CONSENT_DAYS = 90


class EnableBanking(Provider):
    id = "enablebanking"
    label = "Enable Banking"
    kind = "oauth"
    note = "Most UK banks through Open Banking. Consent lasts up to 90 days, then needs renewing in the bank's app."

    def _app_id(self):
        return os.environ.get("ENABLE_BANKING_APP_ID", "")

    def _key(self):
        inline = os.environ.get("ENABLE_BANKING_KEY", "")
        if inline:
            return inline.replace("\\n", "\n")
        path = os.environ.get("ENABLE_BANKING_KEY_FILE", "")
        return Path(path).read_text() if path and Path(path).exists() else ""

    def missing_config(self):
        missing = []
        if not self._app_id():
            missing.append("ENABLE_BANKING_APP_ID")
        if not self._key():
            missing.append("ENABLE_BANKING_KEY or ENABLE_BANKING_KEY_FILE")
        return missing

    def available(self):
        return not self.missing_config()

    def _headers(self):
        now = int(time.time())
        token = jwt.encode(
            {"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": now, "exp": now + 3600},
            self._key(), algorithm="RS256", headers={"kid": self._app_id()},
        )
        return {"Authorization": f"Bearer {token}"}

    def _get(self, path, what, params=None):
        return self._check(self.http.get(API + path, headers=self._headers(), params=params, timeout=30), what)

    def _post(self, path, what, body):
        return self._check(self.http.post(API + path, headers=self._headers(), json=body, timeout=30), what)

    # Connecting -----------------------------------------------------------
    def banks(self, country="GB"):
        data = self._get("/aspsps", "the bank list", {"country": country})
        return [
            {"name": a["name"], "country": a.get("country", country),
             "max_days": int(a.get("maximum_consent_validity", DEFAULT_CONSENT_DAYS * 86400)) // 86400}
            for a in data.get("aspsps", [])
            if "personal" in (a.get("psu_types") or ["personal"])
        ]

    def start(self, state, params):
        bank = (params or {}).get("bank")
        if not bank:
            raise ProviderError("Choose a bank first.")
        days = min(int((params or {}).get("max_days") or DEFAULT_CONSENT_DAYS), DEFAULT_CONSENT_DAYS)
        valid_until = (utcnow() + timedelta(days=days)).replace(microsecond=0).isoformat()
        data = self._post("/auth", "starting the bank login", {
            "access": {"valid_until": valid_until},
            "aspsp": {"name": bank, "country": (params or {}).get("country", "GB")},
            "state": state,
            "redirect_url": callback_url(),
            "psu_type": "personal",
        })
        return {"redirect": data["url"], "label": bank}

    def finish(self, secrets, query):
        if query.get("error"):
            raise ProviderError(f"The bank said: {query.get('error_description') or query['error']}")
        code = query.get("code")
        if not code:
            raise ProviderError("The bank didn't return an authorisation code.")
        data = self._post("/sessions", "finishing the bank login", {"code": code})
        accounts = [
            {"id": a["uid"], "name": _account_name(a), "kind": "account", "transactions": True}
            for a in data.get("accounts", []) if a.get("uid")
        ]
        return {
            "secrets": {"session_id": data["session_id"], "accounts": accounts},
            "valid_until": (data.get("access") or {}).get("valid_until"),
            "status": "active",
        }

    # Data -----------------------------------------------------------------
    def list_accounts(self, secrets):
        # The session's accounts are fixed at consent time.
        return secrets.get("accounts", [])

    def balance(self, secrets, remote_id):
        data = self._get(f"/accounts/{remote_id}/balances", "balances")
        by_type = {b.get("balance_type"): b for b in data.get("balances", [])}
        for t in _BALANCE_ORDER:
            if t in by_type:
                return _signed(by_type[t]["balance_amount"]["amount"], by_type[t].get("credit_debit_indicator"))
        if data.get("balances"):
            b = data["balances"][0]
            return _signed(b["balance_amount"]["amount"], b.get("credit_debit_indicator"))
        raise ProviderError("Enable Banking: the bank returned no balance")

    def transactions(self, secrets, remote_id, since):
        out, key, pages = [], None, 0
        while pages < 50:
            params = {"date_from": since.isoformat()}
            if key:
                params["continuation_key"] = key
            data = self._get(f"/accounts/{remote_id}/transactions", "transactions", params)
            for t in data.get("transactions", []):
                if t.get("status") in _SKIP_STATUS:
                    continue
                when = t.get("booking_date") or t.get("value_date") or t.get("transaction_date")
                if not when:
                    continue
                amount = _signed(t["transaction_amount"]["amount"], t.get("credit_debit_indicator"))
                desc = " ".join(t.get("remittance_information") or []).strip()
                party = ((t.get("creditor") if amount < 0 else t.get("debtor")) or {}).get("name") or ""
                description = " · ".join(x for x in (party, desc) if x) or "Transaction"
                ref = t.get("entry_reference") or t.get("transaction_id")
                if not ref:
                    ref = hashlib.sha1(f"{when}|{amount}|{description}".encode()).hexdigest()[:20]
                out.append({
                    "external_id": f"eb:{ref}", "date": date.fromisoformat(when[:10]), "amount": amount,
                    "description": description[:300], "status": "booked" if t.get("status") == "BOOK" else "pending",
                })
            key = data.get("continuation_key")
            pages += 1
            if not key:
                break
        return out


def _signed(amount, indicator):
    value = round(float(amount), 2)
    return -abs(value) if indicator == "DBIT" else value


def _account_name(a):
    name = a.get("name") or a.get("product") or a.get("details")
    ident = (a.get("account_id") or {}).get("iban") or ((a.get("account_id") or {}).get("other") or {}).get("identification") or ""
    tail = f" ••{ident[-4:]}" if ident else ""
    return f"{name or 'Account'}{tail}"
