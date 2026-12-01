from datetime import date, timedelta

from flask import Blueprint, jsonify, request

from backend import reconcile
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
        f"SELECT id, profile_id, bucket, name, amount, account_id, essential, {_SCHED} FROM line_items"
    ).fetchall()]
    accounts = fetch_accounts(conn)
    transfers = [serialize_transfer(r) for r in fetch_transfers(conn)]
    today = date.today()
    since = today - timedelta(days=reconcile.LOOKBACK_DAYS + reconcile.DATE_SLACK_DAYS)
    transactions = [dict(r) for r in conn.execute(
        "SELECT id, account_id, date, amount, description FROM transactions WHERE date >= ?", (since.isoformat(),)
    ).fetchall()]
    connections = [dict(r) for r in conn.execute(
        "SELECT c.id, c.provider, c.label, c.status, c.valid_until, c.last_error, "
        "(SELECT a.profile_id FROM accounts a WHERE a.connection_id = c.id ORDER BY a.id LIMIT 1) AS profile_id "
        "FROM connections c"
    ).fetchall()]
    dismissed = [r["key"] for r in conn.execute("SELECT key FROM dismissals").fetchall()]
    conn.close()

    return jsonify(build_overview(
        profiles, settings, income, items, accounts, today, days, transfers,
        transactions=transactions, connections=connections, dismissed=dismissed,
    ))


@overview_bp.route("/api/dismissals", methods=["POST"])
def dismiss():
    key = str((request.get_json(silent=True) or {}).get("key") or "").strip()
    if not key or len(key) > 200:
        return jsonify({"error": "key is required"}), 400
    conn = get_connection()
    conn.execute("INSERT OR IGNORE INTO dismissals (key) VALUES (?)", (key,))
    conn.commit()
    conn.close()
    return "", 204
