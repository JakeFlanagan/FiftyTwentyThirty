"""Pull balances and transactions from connected banks into linked accounts.

Run on demand from the app, or on a timer:

    python -m backend.sync            # once
    python -m backend.sync --loop     # every SYNC_INTERVAL_HOURS (default 6)

Banks under Open Banking usually allow about four unattended refreshes a
day, so the loop shouldn't run more often than every six hours.
"""

import argparse
import json
import os
import sys
import time
from datetime import date, timedelta

from backend.db import get_connection, init_db
from backend.providers import ProviderError, get_provider
from backend.vault import seal, unseal

HISTORY_DAYS = 89
OVERLAP_DAYS = 5


def load_connection(conn, connection_id):
    row = conn.execute("SELECT * FROM connections WHERE id = ?", (connection_id,)).fetchone()
    if not row:
        return None
    data = dict(row)
    data["secrets"] = unseal(row["secrets"])
    data["remote_accounts"] = json.loads(row["remote_accounts"] or "[]")
    return data


def save_connection(conn, connection_id, **fields):
    if "secrets" in fields:
        fields["secrets"] = seal(fields["secrets"])
    if "remote_accounts" in fields:
        fields["remote_accounts"] = json.dumps(fields["remote_accounts"])
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE connections SET {cols} WHERE id = ?", (*fields.values(), connection_id))


def store_transactions(conn, account_id, rows, source):
    """Insert or refresh transactions. Returns how many were new."""
    count = lambda: conn.execute("SELECT COUNT(*) FROM transactions WHERE account_id = ?", (account_id,)).fetchone()[0]
    before = count()
    for r in rows:
        d = r["date"].isoformat() if isinstance(r["date"], date) else r["date"]
        conn.execute(
            "INSERT INTO transactions (account_id, external_id, date, amount, description, status, source) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(account_id, external_id) DO UPDATE SET date = excluded.date, amount = excluded.amount, "
            "description = excluded.description, status = excluded.status",
            (account_id, r["external_id"], d, r["amount"], r.get("description", ""), r.get("status", "booked"), source),
        )
    return count() - before


def follow_bank_names(conn, linked, old_remote, remote_by_id):
    """Keep linked accounts named as the bank names them. An account is renamed
    when the bank's name changed since the last sync, or when it still carries
    the long "Bank · Account" label it was created with. Names typed in the app
    are otherwise left alone."""
    old_by_id = {r["id"]: r for r in old_remote or []}
    renamed = []
    for acc in linked:
        new, old = remote_by_id.get(acc["external_id"]), old_by_id.get(acc["external_id"])
        if not new:
            continue
        bare = new.get("account_name") or new["name"]
        changed_at_bank = old is not None and old["name"] != new["name"]
        still_long_label = acc["name"] in (new["name"], (old or {}).get("name")) and acc["name"] != bare
        if (changed_at_bank or still_long_label) and acc["name"] != bare:
            if new.get("bank"):
                conn.execute("UPDATE accounts SET name = ?, bank = ? WHERE id = ?", (bare, new["bank"], acc["id"]))
            else:
                conn.execute("UPDATE accounts SET name = ? WHERE id = ?", (bare, acc["id"]))
            renamed.append({"id": acc["id"], "from": acc["name"], "to": bare})
    return renamed


def _fail(conn, connection_id, exc):
    save_connection(conn, connection_id, last_error=str(exc), status="expired" if exc.reauth else "error")


def sync_connection(connection_id, http=None, today=None):
    today = today or date.today()
    conn = get_connection()
    try:
        c = load_connection(conn, connection_id)
        if not c:
            return {"ok": False, "error": "connection not found"}
        provider = get_provider(c["provider"], http=http)
        try:
            secrets = provider.prepare(c["secrets"])
            if secrets is not c["secrets"]:
                save_connection(conn, connection_id, secrets=secrets)
                conn.commit()
            remote = provider.list_accounts(secrets)
            warnings = provider.warnings(secrets) if hasattr(provider, "warnings") else []
        except ProviderError as exc:
            _fail(conn, connection_id, exc)
            conn.commit()
            return {"ok": False, "error": str(exc)}

        remote_by_id = {r["id"]: r for r in remote}
        linked = conn.execute(
            "SELECT id, name, external_id, txn_through FROM accounts WHERE connection_id = ?", (connection_id,)
        ).fetchall()
        summary = {"ok": True, "accounts": 0, "new_transactions": 0, "errors": [], "warnings": warnings,
                   "renamed": follow_bank_names(conn, linked, c["remote_accounts"], remote_by_id)}
        for acc in linked:
            info = remote_by_id.get(acc["external_id"])
            if not info:
                summary["errors"].append(f"Account {acc['id']} is no longer shared by the bank")
                continue
            try:
                bal = provider.balance(secrets, acc["external_id"])
                conn.execute(
                    "UPDATE accounts SET balance = ?, balance_updated = ?, balance_source = ? WHERE id = ?",
                    (bal, today.isoformat(), c["provider"], acc["id"]),
                )
                if info.get("transactions"):
                    start = today - timedelta(days=HISTORY_DAYS)
                    if acc["txn_through"]:
                        start = max(start, date.fromisoformat(acc["txn_through"]) - timedelta(days=OVERLAP_DAYS))
                    rows = provider.transactions(secrets, acc["external_id"], start)
                    summary["new_transactions"] += store_transactions(conn, acc["id"], rows, c["provider"])
                    conn.execute("UPDATE accounts SET txn_through = ? WHERE id = ?", (today.isoformat(), acc["id"]))
                summary["accounts"] += 1
                conn.commit()
            except ProviderError as exc:
                conn.rollback()
                if exc.reauth:
                    _fail(conn, connection_id, exc)
                    conn.commit()
                    return {"ok": False, "error": str(exc)}
                summary["errors"].append(str(exc))

        save_connection(
            conn, connection_id, remote_accounts=remote, status="active",
            last_error="; ".join(summary["errors"] + warnings) or None,
        )
        if not summary["errors"]:
            conn.execute("UPDATE connections SET last_sync = datetime('now') WHERE id = ?", (connection_id,))
        conn.commit()
        return summary
    finally:
        conn.close()


def sync_all(http=None):
    conn = get_connection()
    ids = [r["id"] for r in conn.execute(
        "SELECT id FROM connections WHERE status IN ('active', 'error', 'awaiting_approval')"
    ).fetchall()]
    conn.close()
    return {cid: sync_connection(cid, http=http) for cid in ids}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sync connected bank accounts.")
    parser.add_argument("--loop", action="store_true", help="keep running, syncing every SYNC_INTERVAL_HOURS")
    args = parser.parse_args(argv)
    init_db()
    hours = max(1.0, float(os.environ.get("SYNC_INTERVAL_HOURS", "6")))
    while True:
        for cid, result in sync_all().items():
            print(f"connection {cid}: {result}", flush=True)
        if not args.loop:
            return 0
        time.sleep(hours * 3600)


if __name__ == "__main__":
    sys.exit(main())
