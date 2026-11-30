from datetime import date

from flask import Blueprint, jsonify, request

from backend import schedule as sched_mod
from backend.db import get_connection
from backend.overview import build_overview
from backend.routes.accounts import fetch_accounts
from backend.routes.profiles import list_profile_rows
from backend.routes.transfers import fetch_transfers, serialize as serialize_transfer

overview_bp = Blueprint("overview", __name__)

_SCHED = "schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date"


def _with_schedule(row):
    d = dict(row)
    d["schedule"] = sched_mod.schedule_from_row(row)
    return d


@overview_bp.route("/api/overview", methods=["GET"])
def get_overview():
    try:
        days = int(request.args.get("days", 14))
    except ValueError:
        return jsonify({"error": "days must be a whole number"}), 400
    days = max(1, min(days, 120))

    conn = get_connection()
    profiles = [dict(r) for r in list_profile_rows(conn)]
    settings = {
        r["profile_id"]: r
        for r in conn.execute(
            f"SELECT profile_id, {_SCHED}, needs_pct, wants_pct, savings_pct, "
            "needs_label, wants_label, savings_label FROM settings"
        ).fetchall()
    }
    income = [_with_schedule(r) for r in conn.execute(
        f"SELECT id, profile_id, name, amount, account_id, {_SCHED} FROM income_sources"
    ).fetchall()]
    items = [_with_schedule(r) for r in conn.execute(
        f"SELECT id, profile_id, bucket, name, amount, account_id, {_SCHED} FROM line_items"
    ).fetchall()]
    accounts = fetch_accounts(conn)
    transfers = [serialize_transfer(r) for r in fetch_transfers(conn)]
    conn.close()

    return jsonify(build_overview(profiles, settings, income, items, accounts, date.today(), days, transfers))
