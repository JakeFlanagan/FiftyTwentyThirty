import json
from datetime import date

from flask import Blueprint, jsonify, request

from backend import schedule as sched_mod
from backend.db import get_connection

transfers_bp = Blueprint("transfers", __name__)

SCHEDULE_TYPES = ("monthday", "weekday_ordinal", "interval_weeks", "once")
# fixed: the stored amount. wants_weekly: what's left of the receiver's Wants
# for their pay cycle, spread over the days to their next payday, times 7.
# line_weekly: the monthly total of the named bill lines (food, fuel), spread
# the same way.
AMOUNT_MODES = ("fixed", "wants_weekly", "line_weekly")
_SCHED = "t.schedule_type, t.schedule_day, t.weekday, t.week_ordinal, t.interval_weeks, t.anchor_date"
_SELECT = (
    f"SELECT t.id, t.name, t.amount, t.amount_mode, t.line_item_ids, ta.private AS to_private, t.from_account_id, t.to_account_id, {_SCHED}, "
    "fa.profile_id AS from_profile_id, ta.profile_id AS to_profile_id, "
    "fp.name || ' ' || fa.name AS from_name, tp.name || ' ' || ta.name AS to_name "
    "FROM transfers t "
    "JOIN accounts fa ON fa.id = t.from_account_id JOIN profiles fp ON fp.id = fa.profile_id "
    "JOIN accounts ta ON ta.id = t.to_account_id JOIN profiles tp ON tp.id = ta.profile_id "
)


def serialize(row, today=None):
    sched = sched_mod.schedule_from_row(row)
    nxt = sched_mod.next_occurrence(sched, today or date.today(), inclusive=True)
    return {
        "id": row["id"],
        "name": row["name"] or f"To {row['to_name']}",
        "custom_name": row["name"],
        "amount": row["amount"],
        "amount_mode": row["amount_mode"],
        "line_item_ids": json.loads(row["line_item_ids"] or "[]"),
        "to_private": bool(row["to_private"]),
        "from_account_id": row["from_account_id"],
        "to_account_id": row["to_account_id"],
        "from_profile_id": row["from_profile_id"],
        "to_profile_id": row["to_profile_id"],
        "from_name": row["from_name"],
        "to_name": row["to_name"],
        "schedule": sched,
        "next_date": nxt.isoformat() if nxt else None,
    }


def fetch_transfers(conn):
    return conn.execute(_SELECT + "ORDER BY t.id").fetchall()


def _validate(conn, data):
    if not isinstance(data, dict):
        return None, "invalid request body"
    mode = data.get("amount_mode") or "fixed"
    if mode not in AMOUNT_MODES:
        return None, "amount_mode must be one of " + ", ".join(AMOUNT_MODES)
    amount = data.get("amount")
    if mode != "fixed" and amount in (None, ""):
        amount = 0
    elif isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount != amount or amount <= 0:
        return None, "amount must be more than zero"
    ids = []
    for key in ("from_account_id", "to_account_id"):
        value = data.get(key)
        if isinstance(value, bool) or not isinstance(value, int):
            return None, f"{key} is required"
        if not conn.execute("SELECT 1 FROM accounts WHERE id = ?", (value,)).fetchone():
            return None, "account not found"
        ids.append(value)
    if ids[0] == ids[1]:
        return None, "from and to must be different accounts"
    raw = data.get("schedule") or {}
    if raw.get("type") not in SCHEDULE_TYPES:
        return None, "schedule type must be one of " + ", ".join(SCHEDULE_TYPES)
    sched = sched_mod.normalize_schedule(raw)
    if sched["type"] in ("once", "interval_weeks"):
        try:
            date.fromisoformat(sched["anchor_date"] or "")
        except ValueError:
            return None, "a start date is required"
    if sched["type"] == "monthday" and not isinstance(sched["day"], int):
        return None, "day of month is required"
    if mode != "fixed" and sched["type"] == "once":
        return None, "a worked-out amount needs a repeating schedule"
    line_ids = []
    if mode == "line_weekly":
        raw_ids = data.get("line_item_ids")
        if not isinstance(raw_ids, list) or not raw_ids or not all(isinstance(i, int) and not isinstance(i, bool) for i in raw_ids):
            return None, "choose the bill lines this top-up pays for"
        found = conn.execute(
            f"SELECT COUNT(*) FROM line_items WHERE id IN ({','.join('?' * len(raw_ids))})", raw_ids
        ).fetchone()[0]
        if found != len(set(raw_ids)):
            return None, "bill line not found"
        line_ids = sorted(set(raw_ids))
    return {
        "name": str(data.get("name") or "").strip(),
        "amount": round(float(amount), 2),
        "amount_mode": mode,
        "line_item_ids": json.dumps(line_ids),
        "from_account_id": ids[0],
        "to_account_id": ids[1],
        "sched": sched,
    }, None


def _params(v):
    s = v["sched"]
    return (v["name"], v["amount"], v["amount_mode"], v["line_item_ids"], v["from_account_id"], v["to_account_id"],
            s["type"], s["day"], s["weekday"], s["week_ordinal"], s["interval_weeks"], s["anchor_date"])


def _one(conn, transfer_id):
    row = conn.execute(_SELECT + "WHERE t.id = ?", (transfer_id,)).fetchone()
    return serialize(row) if row else None


@transfers_bp.route("/api/transfers", methods=["GET"])
def list_transfers():
    conn = get_connection()
    rows = [serialize(r) for r in fetch_transfers(conn)]
    conn.close()
    rows.sort(key=lambda r: (r["next_date"] is None, r["next_date"] or "", r["name"].lower()))
    return jsonify(rows)


@transfers_bp.route("/api/transfers", methods=["POST"])
def create_transfer():
    conn = get_connection()
    v, error = _validate(conn, request.get_json(silent=True))
    if error:
        conn.close()
        return jsonify({"error": error}), 400
    cur = conn.execute(
        "INSERT INTO transfers (name, amount, amount_mode, line_item_ids, from_account_id, to_account_id, schedule_type, "
        "schedule_day, weekday, week_ordinal, interval_weeks, anchor_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        _params(v),
    )
    conn.commit()
    out = _one(conn, cur.lastrowid)
    conn.close()
    return jsonify(out), 201


@transfers_bp.route("/api/transfers/<int:transfer_id>", methods=["PUT"])
def update_transfer(transfer_id):
    conn = get_connection()
    v, error = _validate(conn, request.get_json(silent=True))
    if error:
        conn.close()
        return jsonify({"error": error}), 400
    conn.execute(
        "UPDATE transfers SET name = ?, amount = ?, amount_mode = ?, line_item_ids = ?, from_account_id = ?, to_account_id = ?, schedule_type = ?, "
        "schedule_day = ?, weekday = ?, week_ordinal = ?, interval_weeks = ?, anchor_date = ? WHERE id = ?",
        (*_params(v), transfer_id),
    )
    conn.commit()
    out = _one(conn, transfer_id)
    conn.close()
    if not out:
        return jsonify({"error": "transfer not found"}), 404
    return jsonify(out)


@transfers_bp.route("/api/transfers/<int:transfer_id>", methods=["DELETE"])
def delete_transfer(transfer_id):
    conn = get_connection()
    conn.execute("DELETE FROM transfers WHERE id = ?", (transfer_id,))
    conn.commit()
    conn.close()
    return "", 204
