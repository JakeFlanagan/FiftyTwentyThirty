"""Every stored transaction, by month, with filters.

Nothing is ever deleted, so the history grows with every sync and import.
Moves between two of our own accounts show up twice (out of one, into the
other); they're flagged so totals can leave them out.
"""

from datetime import date, timedelta

from flask import Blueprint, jsonify, request

from backend.db import get_connection

transactions_bp = Blueprint("transactions", __name__)

MAX_ROWS = 3000
PAIR_DAYS = 2

_SELECT = (
    "SELECT t.id, t.account_id, t.date, t.amount, t.description, t.status, t.source, "
    "a.name AS account, a.profile_id, p.name AS owner "
    "FROM transactions t JOIN accounts a ON a.id = t.account_id JOIN profiles p ON p.id = a.profile_id "
)


def mark_internal(rows):
    """Flag pairs of equal and opposite amounts on two of our accounts within a
    couple of days of each other: money moved, not earned or spent."""
    ins = {}
    for r in rows:
        if r["amount"] > 0:
            ins.setdefault(round(r["amount"], 2), []).append(r)
    used = set()
    for r in sorted(rows, key=lambda r: r["date"]):
        if r["amount"] >= 0 or r["id"] in used:
            continue
        d = date.fromisoformat(r["date"])
        best = None
        for u in ins.get(round(-r["amount"], 2), []):
            if u["id"] in used or u["account_id"] == r["account_id"]:
                continue
            gap = abs((date.fromisoformat(u["date"]) - d).days)
            if gap <= PAIR_DAYS and (best is None or gap < best[0]):
                best = (gap, u)
        if best:
            used.update((r["id"], best[1]["id"]))
    for r in rows:
        r["internal"] = r["id"] in used
    return rows


def _month_totals(rows):
    months = {}
    for r in rows:
        m = months.setdefault(r["date"][:7], {"month": r["date"][:7], "count": 0, "in": 0.0, "out": 0.0,
                                               "moved": 0.0})
        m["count"] += 1
        if r["internal"]:
            m["moved"] += abs(r["amount"]) / 2
        elif r["amount"] > 0:
            m["in"] += r["amount"]
        else:
            m["out"] += -r["amount"]
    for m in months.values():
        for k in ("in", "out", "moved"):
            m[k] = round(m[k], 2)
        m["net"] = round(m["in"] - m["out"], 2)
    return sorted(months.values(), key=lambda m: m["month"], reverse=True)


def _ids(raw):
    try:
        return [int(x) for x in raw.split(",") if x.strip()] if raw else []
    except ValueError:
        return None


@transactions_bp.route("/api/transactions/months", methods=["GET"])
def months():
    """Totals for every month held, newest first."""
    conn = get_connection()
    rows = [dict(r) for r in conn.execute(_SELECT + "ORDER BY t.date").fetchall()]
    conn.close()
    return jsonify(_month_totals(mark_internal(rows)))


@transactions_bp.route("/api/transactions", methods=["GET"])
def list_transactions():
    """Query: from, to (YYYY-MM-DD, default the last three months), accounts
    and people (comma-separated ids), q (words in the description), dir
    (in/out), hide_moves=1. Returns months newest first with their rows."""
    today = date.today()
    try:
        start = date.fromisoformat(request.args.get("from") or (today.replace(day=1) - timedelta(days=62)).replace(day=1).isoformat())
        end = date.fromisoformat(request.args.get("to") or today.isoformat())
    except ValueError:
        return jsonify({"error": "dates must be YYYY-MM-DD"}), 400
    accounts, people = _ids(request.args.get("accounts")), _ids(request.args.get("people"))
    if accounts is None or people is None:
        return jsonify({"error": "accounts and people are lists of ids"}), 400

    conn = get_connection()
    # A margin either side so moves across the range edge still pair up.
    rows = [dict(r) for r in conn.execute(
        _SELECT + "WHERE t.date BETWEEN ? AND ? ORDER BY t.date DESC, t.id DESC",
        ((start - timedelta(days=PAIR_DAYS)).isoformat(), (end + timedelta(days=PAIR_DAYS)).isoformat()),
    ).fetchall()]
    conn.close()
    mark_internal(rows)

    q = (request.args.get("q") or "").strip().lower()
    direction = request.args.get("dir")
    hide = request.args.get("hide_moves") == "1"
    out = [
        r for r in rows
        if start.isoformat() <= r["date"] <= end.isoformat()
        and (not accounts or r["account_id"] in accounts)
        and (not people or r["profile_id"] in people)
        and (not q or q in (r["description"] or "").lower())
        and (direction != "in" or r["amount"] > 0)
        and (direction != "out" or r["amount"] < 0)
        and not (hide and r["internal"])
    ]
    truncated = len(out) > MAX_ROWS
    out = out[:MAX_ROWS]
    grouped = {m["month"]: {**m, "transactions": []} for m in _month_totals(out)}
    for r in out:
        grouped[r["date"][:7]]["transactions"].append(r)
    return jsonify({
        "from": start.isoformat(), "to": end.isoformat(), "count": len(out), "truncated": truncated,
        "months": sorted(grouped.values(), key=lambda m: m["month"], reverse=True),
    })
