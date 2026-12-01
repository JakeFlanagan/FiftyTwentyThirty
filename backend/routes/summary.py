from datetime import date

from flask import Blueprint, jsonify

from backend import calculations as calc
from backend import household as hh
from backend import schedule as schedule_mod
from backend.db import get_connection
from backend.overview import cross_person_transfers
from backend.routes.transfers import fetch_transfers, serialize as serialize_transfer

summary_bp = Blueprint("summary", __name__)

BUCKETS = ["needs", "wants", "savings"]


@summary_bp.route("/api/profiles/<int:profile_id>/summary", methods=["GET"])
def get_summary(profile_id):
    conn = get_connection()
    income_rows = conn.execute(
        "SELECT amount, schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date "
        "FROM income_sources WHERE profile_id = ?", (profile_id,)
    ).fetchall()
    item_rows = conn.execute(
        "SELECT bucket, amount, schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date "
        "FROM line_items WHERE profile_id = ?", (profile_id,)
    ).fetchall()
    settings_row = conn.execute(
        "SELECT schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date, "
        "needs_pct, wants_pct, savings_pct FROM settings WHERE profile_id = ?", (profile_id,)
    ).fetchone()
    transfers = [serialize_transfer(r) for r in fetch_transfers(conn)]
    conn.close()
    transfers_in, transfers_out = cross_person_transfers(transfers, profile_id)

    # Monthly figures: a 4-weekly payment counts 13/12 of itself each month.
    income_sources = [{"amount": hh.per_month(r["amount"], schedule_mod.schedule_from_row(r))} for r in income_rows]
    line_items = [{"bucket": r["bucket"], "amount": hh.per_month(r["amount"], schedule_mod.schedule_from_row(r))}
                  for r in item_rows]
    income = calc.total_income(income_sources)
    used_amount = calc.used(line_items)

    bucket_pcts = {
        "needs": settings_row["needs_pct"],
        "wants": settings_row["wants_pct"],
        "savings": settings_row["savings_pct"],
    }

    buckets = {}
    for bucket in BUCKETS:
        target_pct = bucket_pcts[bucket]
        target = calc.bucket_target(income, target_pct)
        actual = calc.bucket_actual(line_items, bucket)
        buckets[bucket] = {
            "target": round(target, 2),
            "target_pct": target_pct,
            "actual": round(actual, 2),
            "pct": round(calc.bucket_actual_pct(actual, income), 4),
            "available": round(calc.available_to_spend(target, actual), 2),
        }

    reset_schedule = schedule_mod.schedule_from_row(settings_row)
    next_reset = schedule_mod.next_occurrence(reset_schedule, date.today(), inclusive=False)
    remaining = calc.days_remaining(date.today(), next_reset)
    wants_burn = calc.burn_rate(buckets["wants"]["available"], remaining)

    return jsonify({
        "total_income": round(income, 2),
        "used": round(used_amount, 2),
        "transfers_in": round(transfers_in, 2),
        "transfers_out": round(transfers_out, 2),
        "free": round(calc.free(income, used_amount) + transfers_in - transfers_out, 2),
        "buckets": buckets,
        "wants_burn_rate": {
            "daily": round(wants_burn["daily"], 2),
            "weekly": round(wants_burn["weekly"], 2),
            "days_remaining": remaining,
        },
    })
