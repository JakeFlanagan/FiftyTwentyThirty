"""What every bank connector provides.

A connector turns a stored connection (its decrypted secrets) into remote
accounts, balances and transactions. Sync and the routes only talk to this
interface, so adding a bank means adding one module.
"""

import os
from datetime import datetime, timezone

import requests

TIMEOUT = 30


class ProviderError(Exception):
    """A bank call failed. reauth=True means the consent has lapsed and the
    connection has to be renewed by the user."""

    def __init__(self, message, reauth=False):
        super().__init__(message)
        self.reauth = reauth


def public_url():
    return os.environ.get("PUBLIC_URL", "http://localhost:5000").rstrip("/")


def callback_url():
    return f"{public_url()}/api/connect/callback"


def utcnow():
    return datetime.now(timezone.utc)


class Provider:
    id = ""
    label = ""
    # "oauth": the browser goes to the bank and comes back to /api/connect/callback.
    # "token": the user pastes a token from the bank's developer site.
    kind = "oauth"
    note = ""

    def __init__(self, http=None):
        self.http = http or requests.Session()

    # Configuration -------------------------------------------------------
    def available(self):
        return True

    def missing_config(self):
        return []

    # Connecting ----------------------------------------------------------
    def start(self, state, params):
        """Begin a connection. Returns {"redirect": url} for OAuth, or
        {"secrets": ..., "valid_until": iso|None, "status": ...} for tokens."""
        raise NotImplementedError

    def finish(self, secrets, query):
        """Complete an OAuth callback. Returns {"secrets", "valid_until", "status"}."""
        raise NotImplementedError

    def prepare(self, secrets):
        """Called before each use; returns secrets, refreshed if needed."""
        return secrets

    # Data -----------------------------------------------------------------
    def list_accounts(self, secrets):
        """[{"id", "name", "kind", "transactions": bool}]"""
        raise NotImplementedError

    def balance(self, secrets, remote_id):
        raise NotImplementedError

    def transactions(self, secrets, remote_id, since):
        """[{"external_id", "date": date, "amount": float, "description", "status"}]"""
        raise NotImplementedError

    # Helpers --------------------------------------------------------------
    def _check(self, resp, what):
        if resp.status_code in (401, 403):
            raise ProviderError(f"{self.label}: access to {what} was refused; renew the connection", reauth=True)
        if resp.status_code >= 400:
            detail = ""
            try:
                body = resp.json()
                detail = body.get("message") or body.get("error_description") or body.get("error") or ""
            except ValueError:
                pass
            raise ProviderError(f"{self.label}: {what} failed ({resp.status_code}) {detail}".strip())
        try:
            return resp.json()
        except ValueError as exc:
            raise ProviderError(f"{self.label}: {what} returned something unreadable") from exc
