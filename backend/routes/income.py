from datetime import date

from flask import Blueprint, jsonify, request

from backend.db import get_connection
from backend.routes.accounts import parse_account_id
from backend import schedule as sched_mod

income_bp = Blueprint("income", __name__)

_COLUMNS = "id, name, amount, schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date, account_id"


def _serialize(row):
    sched = sched_mod.schedule_from_row(row)
    next_date = sched_mod.next_occurrence(sched, date.today(), inclusive=True)
    return {
        "id": row["id"], "name": row["name"], "amount": row["amount"],
        "schedule": sched, "next_date": next_date.isoformat(),
        "account_id": row["account_id"],
    }


@income_bp.route("/api/profiles/<int:profile_id>/income", methods=["GET"])
def list_income(profile_id):
    conn = get_connection()
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM income_sources WHERE profile_id = ? ORDER BY id", (profile_id,)
    ).fetchall()
    conn.close()
    result = [_serialize(row) for row in rows]
    result.sort(key=lambda r: (r["next_date"], r["name"].lower()))
    return jsonify(result)


@income_bp.route("/api/profiles/<int:profile_id>/income", methods=["POST"])
def create_income(profile_id):
    data = request.get_json()
    sched = sched_mod.normalize_schedule(data["schedule"])
    conn = get_connection()
    account_id, error = parse_account_id(conn, data)
    if error:
        conn.close()
        return jsonify({"error": error}), 400
    cursor = conn.execute(
        "INSERT INTO income_sources (profile_id, name, amount, schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date, account_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (profile_id, data["name"], data["amount"], sched["type"], sched["day"], sched["weekday"],
         sched["week_ordinal"], sched["interval_weeks"], sched["anchor_date"], account_id),
    )
    conn.commit()
    new_id = cursor.lastrowid
    row = conn.execute(f"SELECT {_COLUMNS} FROM income_sources WHERE id = ?", (new_id,)).fetchone()
    conn.close()
    return jsonify(_serialize(row)), 201


@income_bp.route("/api/profiles/<int:profile_id>/income/<int:income_id>", methods=["PUT"])
def update_income(profile_id, income_id):
    data = request.get_json()
    sched = sched_mod.normalize_schedule(data["schedule"])
    conn = get_connection()
    account_id, error = parse_account_id(conn, data)
    if error:
        conn.close()
        return jsonify({"error": error}), 400
    conn.execute(
        "UPDATE income_sources SET name = ?, amount = ?, schedule_type = ?, schedule_day = ?, weekday = ?, "
        "week_ordinal = ?, interval_weeks = ?, anchor_date = ?, account_id = ? WHERE id = ? AND profile_id = ?",
        (data["name"], data["amount"], sched["type"], sched["day"], sched["weekday"],
         sched["week_ordinal"], sched["interval_weeks"], sched["anchor_date"], account_id, income_id, profile_id),
    )
    new_owner = data.get("profile_id")
    if isinstance(new_owner, int) and not isinstance(new_owner, bool) and new_owner != profile_id:
        if conn.execute("SELECT 1 FROM profiles WHERE id = ?", (new_owner,)).fetchone():
            conn.execute("UPDATE income_sources SET profile_id = ? WHERE id = ? AND profile_id = ?",
                         (new_owner, income_id, profile_id))
    conn.commit()
    row = conn.execute(f"SELECT {_COLUMNS} FROM income_sources WHERE id = ?", (income_id,)).fetchone()
    conn.close()
    return jsonify(_serialize(row))


@income_bp.route("/api/profiles/<int:profile_id>/income/<int:income_id>", methods=["DELETE"])
def delete_income(profile_id, income_id):
    conn = get_connection()
    conn.execute("DELETE FROM income_sources WHERE id = ? AND profile_id = ?", (income_id, profile_id))
    conn.commit()
    conn.close()
    return "", 204
