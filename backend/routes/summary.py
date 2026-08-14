from datetime import date

from flask import Blueprint, jsonify

from backend import calculations as calc
from backend.db import get_connection

summary_bp = Blueprint("summary", __name__)

BUCKETS = ["needs", "wants", "savings"]


@summary_bp.route("/api/profiles/<int:profile_id>/summary", methods=["GET"])
def get_summary(profile_id):
    conn = get_connection()
    income_rows = conn.execute(
        "SELECT amount FROM income_sources WHERE profile_id = ?", (profile_id,)
    ).fetchall()
    item_rows = conn.execute(
        "SELECT bucket, amount FROM line_items WHERE profile_id = ?", (profile_id,)
    ).fetchall()
    settings_row = conn.execute(
        "SELECT reset_day FROM settings WHERE profile_id = ?", (profile_id,)
    ).fetchone()
    conn.close()

    income_sources = [dict(r) for r in income_rows]
    line_items = [dict(r) for r in item_rows]
    income = calc.total_income(income_sources)
    used_amount = calc.used(line_items)

    buckets = {}
    for bucket in BUCKETS:
        target = calc.bucket_target(income, bucket)
        actual = calc.bucket_actual(line_items, bucket)
        buckets[bucket] = {
            "target": round(target, 2),
            "actual": round(actual, 2),
            "pct": round(calc.bucket_actual_pct(actual, income), 4),
            "available": round(calc.available_to_spend(target, actual), 2),
        }

    reset_day = settings_row["reset_day"]
    remaining = calc.days_remaining(date.today(), reset_day)
    wants_burn = calc.burn_rate(buckets["wants"]["available"], remaining)

    return jsonify({
        "total_income": round(income, 2),
        "used": round(used_amount, 2),
        "free": round(calc.free(income, used_amount), 2),
        "buckets": buckets,
        "wants_burn_rate": {
            "daily": round(wants_burn["daily"], 2),
            "weekly": round(wants_burn["weekly"], 2),
            "days_remaining": remaining,
        },
    })
