import json
from datetime import date

from flask import Blueprint, jsonify, request

from backend.db import get_connection
from backend.statements import read_statement
from backend.sync import store_transactions

statements_bp = Blueprint("statements", __name__)

MAX_TEXT = 5_000_000


def _saved_mappings(conn):
    return {r["signature"]: json.loads(r["mapping"]) for r in conn.execute("SELECT signature, mapping FROM import_formats")}


def _body():
    data = request.get_json(silent=True) or {}
    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        return None, "choose a statement file"
    if len(text) > MAX_TEXT:
        return None, "that file is too large"
    mapping = data.get("mapping")
    if mapping is not None and not isinstance(mapping, dict):
        return None, "invalid column layout"
    return data, None


def _summary(parsed):
    txns = parsed["transactions"]
    return {
        "kind": parsed["kind"], "headers": parsed["headers"], "mapping": parsed["mapping"],
        "needs_mapping": parsed["needs_mapping"], "known": parsed.get("known", False),
        "sample": parsed.get("sample", []), "errors": parsed["errors"][:20], "error_count": len(parsed["errors"]),
        "count": len(txns),
        "first": min(t["date"] for t in txns).isoformat() if txns else None,
        "last": max(t["date"] for t in txns).isoformat() if txns else None,
        "balance": {"amount": parsed["balance"]["amount"],
                    "date": parsed["balance"]["date"].isoformat() if parsed["balance"]["date"] else None}
        if parsed.get("balance") else None,
        "preview": [{"date": t["date"].isoformat(), "amount": t["amount"], "description": t["description"]}
                    for t in sorted(txns, key=lambda t: t["date"], reverse=True)[:8]],
    }


@statements_bp.route("/api/accounts/<int:account_id>/statement/preview", methods=["POST"])
def preview(account_id):
    data, error = _body()
    if error:
        return jsonify({"error": error}), 400
    conn = get_connection()
    parsed = read_statement(data["text"], _saved_mappings(conn), data.get("mapping"))
    conn.close()
    return jsonify(_summary(parsed))


@statements_bp.route("/api/accounts/<int:account_id>/statement/import", methods=["POST"])
def import_statement(account_id):
    data, error = _body()
    if error:
        return jsonify({"error": error}), 400
    conn = get_connection()
    try:
        acc = conn.execute("SELECT id, txn_through FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if not acc:
            return jsonify({"error": "account not found"}), 404
        parsed = read_statement(data["text"], _saved_mappings(conn), data.get("mapping"))
        if parsed["needs_mapping"] or not parsed["transactions"]:
            return jsonify({"error": "nothing could be read from that file", **_summary(parsed)}), 400
        if parsed["kind"] == "csv" and parsed["signature"]:
            conn.execute(
                "INSERT INTO import_formats (signature, name, mapping) VALUES (?, ?, ?) "
                "ON CONFLICT(signature) DO UPDATE SET mapping = excluded.mapping, name = excluded.name",
                (parsed["signature"], str(data.get("format_name") or ""), json.dumps(parsed["mapping"])),
            )
        new = store_transactions(conn, account_id, parsed["transactions"], "import")
        last = max(t["date"] for t in parsed["transactions"])
        through = max(last, date.fromisoformat(acc["txn_through"])) if acc["txn_through"] else last
        conn.execute("UPDATE accounts SET txn_through = ? WHERE id = ?", (through.isoformat(), account_id))
        bal = parsed.get("balance")
        used_balance = False
        if data.get("use_balance") and bal and bal["amount"] is not None:
            conn.execute(
                "UPDATE accounts SET balance = ?, balance_updated = ?, balance_source = 'import' WHERE id = ?",
                (bal["amount"], (bal["date"] or last).isoformat(), account_id),
            )
            used_balance = True
        conn.commit()
        return jsonify({"imported": len(parsed["transactions"]), "new": new, "through": through.isoformat(),
                        "balance_updated": used_balance})
    finally:
        conn.close()


@statements_bp.route("/api/accounts/<int:account_id>/transactions", methods=["GET"])
def list_transactions(account_id):
    try:
        limit = max(1, min(int(request.args.get("limit", 60)), 500))
    except ValueError:
        limit = 60
    conn = get_connection()
    rows = [dict(r) for r in conn.execute(
        "SELECT id, date, amount, description, status, source FROM transactions WHERE account_id = ? "
        "ORDER BY date DESC, id DESC LIMIT ?", (account_id, limit),
    ).fetchall()]
    conn.close()
    return jsonify(rows)
