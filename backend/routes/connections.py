import json
import secrets as pysecrets
from urllib.parse import quote

from flask import Blueprint, jsonify, redirect, request

from backend.db import get_connection
from backend.providers import PROVIDERS, ProviderError, get_provider
from backend.sync import load_connection, save_connection, sync_all, sync_connection

connections_bp = Blueprint("connections", __name__)

# Tests swap this for a fake HTTP session.
HTTP = None

_PUBLIC = ("id", "provider", "label", "status", "valid_until", "last_sync", "last_error", "created_at")


def _public(c, linked):
    out = {k: c[k] for k in _PUBLIC}
    out["remote_accounts"] = c["remote_accounts"]
    out["linked"] = linked
    return out


def _linked(conn, connection_id):
    return [dict(r) for r in conn.execute(
        "SELECT a.id, a.name, a.external_id, p.name AS owner FROM accounts a JOIN profiles p ON p.id = a.profile_id "
        "WHERE a.connection_id = ?", (connection_id,)
    ).fetchall()]


@connections_bp.route("/api/connections/providers", methods=["GET"])
def list_providers():
    out = []
    for pid, cls in PROVIDERS.items():
        p = cls()
        out.append({"id": pid, "label": p.label, "kind": p.kind, "note": p.note,
                    "available": p.available(), "missing": p.missing_config()})
    return jsonify(out)


@connections_bp.route("/api/connections/enablebanking/banks", methods=["GET"])
def list_banks():
    try:
        banks = get_provider("enablebanking", HTTP).banks(request.args.get("country", "GB"))
    except ProviderError as exc:
        return jsonify({"error": str(exc)}), 502
    return jsonify(sorted(banks, key=lambda b: b["name"].lower()))


@connections_bp.route("/api/connections", methods=["GET"])
def list_connections():
    conn = get_connection()
    ids = [r["id"] for r in conn.execute("SELECT id FROM connections ORDER BY id").fetchall()]
    out = [_public(load_connection(conn, i), _linked(conn, i)) for i in ids]
    conn.close()
    return jsonify(out)


def _begin(conn, provider, params, connection_id=None):
    """Start (or restart, for renewal) a connection. Returns a JSON response."""
    if not provider.available():
        return jsonify({"error": f"{provider.label} isn't configured on the server: set " + ", ".join(provider.missing_config())}), 400
    state = pysecrets.token_urlsafe(24)
    try:
        result = provider.start(state, params)
    except ProviderError as exc:
        return jsonify({"error": str(exc)}), 400
    label = (params or {}).get("label") or result.get("label") or provider.label
    if connection_id is None:
        cur = conn.execute("INSERT INTO connections (provider, label, status) VALUES (?, ?, 'pending')", (provider.id, label))
        connection_id = cur.lastrowid
    if (params or {}).get("bank"):
        save_connection(conn, connection_id, bank=params["bank"])
    if "redirect" in result:
        save_connection(conn, connection_id, oauth_state=state)
        conn.commit()
        return jsonify({"id": connection_id, "redirect": result["redirect"]})
    # Token providers are connected straight away.
    try:
        remote = provider.list_accounts(result["secrets"])
    except ProviderError as exc:
        conn.rollback()
        return jsonify({"error": str(exc)}), 400
    save_connection(conn, connection_id, secrets=result["secrets"], status=result["status"],
                    valid_until=result.get("valid_until"), remote_accounts=remote, last_error=None)
    conn.commit()
    return jsonify({"id": connection_id, "connected": True})


@connections_bp.route("/api/connections", methods=["POST"])
def create_connection():
    data = request.get_json(silent=True) or {}
    try:
        provider = get_provider(data.get("provider"), HTTP)
    except ProviderError as exc:
        return jsonify({"error": str(exc)}), 400
    conn = get_connection()
    try:
        return _begin(conn, provider, data.get("params") or {})
    finally:
        conn.close()


@connections_bp.route("/api/connections/<int:connection_id>/renew", methods=["POST"])
def renew_connection(connection_id):
    conn = get_connection()
    try:
        c = load_connection(conn, connection_id)
        if not c:
            return jsonify({"error": "connection not found"}), 404
        params = (request.get_json(silent=True) or {}).get("params") or {}
        params.setdefault("label", c["label"])
        if c["provider"] == "enablebanking":
            params.setdefault("bank", c.get("bank") or c["label"])
        return _begin(conn, get_provider(c["provider"], HTTP), params, connection_id)
    finally:
        conn.close()


@connections_bp.route("/api/connect/callback", methods=["GET"])
def oauth_callback():
    """Where the bank sends the browser back. Always ends on the Accounts page."""
    state = request.args.get("state", "")
    conn = get_connection()
    try:
        row = conn.execute("SELECT id FROM connections WHERE oauth_state = ?", (state,)).fetchone() if state else None
        if not row:
            return redirect("/?connect_error=" + quote("That bank login link has expired. Start again.") + "#accounts")
        c = load_connection(conn, row["id"])
        provider = get_provider(c["provider"], HTTP)
        try:
            result = provider.finish(c["secrets"], request.args.to_dict())
            remote = []
            if result["status"] == "active":
                remote = provider.list_accounts(result["secrets"])
        except ProviderError as exc:
            save_connection(conn, c["id"], oauth_state=None, last_error=str(exc),
                            status="error" if c["status"] != "pending" else "pending")
            conn.commit()
            return redirect("/?connect_error=" + quote(str(exc)) + "#accounts")
        save_connection(conn, c["id"], secrets=result["secrets"], status=result["status"], oauth_state=None,
                        valid_until=result.get("valid_until"), remote_accounts=remote, last_error=None)
        # A renewed Enable Banking session hands out new account ids. Re-point
        # linked accounts whose old id has gone, matching on name.
        if remote:
            by_name = {r["name"]: r["id"] for r in remote}
            ids = {r["id"] for r in remote}
            for acc in _linked(conn, c["id"]):
                if acc["external_id"] not in ids:
                    old = next((r for r in c["remote_accounts"] if r["id"] == acc["external_id"]), None)
                    new_id = by_name.get(old["name"]) if old else None
                    conn.execute("UPDATE accounts SET external_id = ? WHERE id = ?", (new_id, acc["id"]))
        conn.commit()
        return redirect(f"/?connected={c['id']}#accounts")
    finally:
        conn.close()


@connections_bp.route("/api/connections/<int:connection_id>/accounts", methods=["POST"])
def refresh_remote_accounts(connection_id):
    """Re-read which accounts the bank shares (e.g. after approving Monzo access)."""
    conn = get_connection()
    try:
        c = load_connection(conn, connection_id)
        if not c:
            return jsonify({"error": "connection not found"}), 404
        provider = get_provider(c["provider"], HTTP)
        try:
            secrets = provider.prepare(c["secrets"])
            remote = provider.list_accounts(secrets)
        except ProviderError as exc:
            return jsonify({"error": str(exc)}), 400
        status = "active" if c["status"] in ("awaiting_approval", "error") else c["status"]
        save_connection(conn, connection_id, secrets=secrets, remote_accounts=remote, status=status, last_error=None)
        conn.commit()
        return jsonify(_public(load_connection(conn, connection_id), _linked(conn, connection_id)))
    finally:
        conn.close()


@connections_bp.route("/api/connections/<int:connection_id>/link", methods=["POST"])
def link_account(connection_id):
    """Point a local account at one of the connection's remote accounts, or
    create a new local account for it."""
    data = request.get_json(silent=True) or {}
    remote_id = data.get("remote_id")
    conn = get_connection()
    try:
        c = load_connection(conn, connection_id)
        if not c:
            return jsonify({"error": "connection not found"}), 404
        remote = next((r for r in c["remote_accounts"] if r["id"] == remote_id), None)
        if not remote:
            return jsonify({"error": "that account isn't shared by this connection"}), 400
        conn.execute("UPDATE accounts SET connection_id = NULL, external_id = NULL, balance_source = 'manual' "
                     "WHERE connection_id = ? AND external_id = ?", (connection_id, remote_id))
        account_id = data.get("account_id")
        if account_id is None:
            new = data.get("new") or {}
            name = str(new.get("name") or remote["name"]).strip()
            role = new.get("role") if new.get("role") in ("income", "bills", "spending", "savings", "other") else "other"
            if not conn.execute("SELECT 1 FROM profiles WHERE id = ?", (new.get("profile_id"),)).fetchone():
                return jsonify({"error": "choose who the account belongs to"}), 400
            cur = conn.execute(
                "INSERT INTO accounts (profile_id, name, role, bank, balance) VALUES (?, ?, ?, ?, 0)",
                (new["profile_id"], name, role, new.get("bank") or c["label"]),
            )
            account_id = cur.lastrowid
        elif not conn.execute("SELECT 1 FROM accounts WHERE id = ?", (account_id,)).fetchone():
            return jsonify({"error": "account not found"}), 404
        conn.execute("UPDATE accounts SET connection_id = ?, external_id = ? WHERE id = ?",
                     (connection_id, remote_id, account_id))
        conn.commit()
        return jsonify({"account_id": account_id})
    finally:
        conn.close()


@connections_bp.route("/api/accounts/<int:account_id>/unlink", methods=["POST"])
def unlink_account(account_id):
    conn = get_connection()
    conn.execute("UPDATE accounts SET connection_id = NULL, external_id = NULL, balance_source = 'manual' WHERE id = ?",
                 (account_id,))
    conn.commit()
    conn.close()
    return "", 204


@connections_bp.route("/api/connections/<int:connection_id>/sync", methods=["POST"])
def sync_one(connection_id):
    return jsonify(sync_connection(connection_id, http=HTTP))


@connections_bp.route("/api/sync", methods=["POST"])
def sync_everything():
    return jsonify(sync_all(http=HTTP))


@connections_bp.route("/api/connections/<int:connection_id>", methods=["DELETE"])
def delete_connection(connection_id):
    conn = get_connection()
    conn.execute("UPDATE accounts SET connection_id = NULL, external_id = NULL, balance_source = 'manual' "
                 "WHERE connection_id = ?", (connection_id,))
    conn.execute("DELETE FROM connections WHERE id = ?", (connection_id,))
    conn.commit()
    conn.close()
    return "", 204
