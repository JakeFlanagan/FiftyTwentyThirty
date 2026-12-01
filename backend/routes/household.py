from flask import Blueprint, jsonify, request

from backend import household as hh
from backend.db import get_connection
from backend.routes.overview import _SCHED, _with_schedule
from backend.routes.profiles import list_profile_rows

household_bp = Blueprint("household", __name__)


def _load(conn):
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
        f"SELECT id, profile_id, bucket, name, amount, account_id, essential, status, {_SCHED} FROM line_items"
    ).fetchall()]
    return profiles, settings, income, items


@household_bp.route("/api/household", methods=["GET"])
def get_household():
    """The one household budget, plus every income and bill line with its
    monthly figure, for the Budget page."""
    conn = get_connection()
    profiles, settings, income, items = _load(conn)
    conn.close()
    budget = hh.household_budget(profiles, settings, income, items)
    names = {p["id"]: p["name"] for p in profiles}
    strip = lambda rows: [
        {**{k: v for k, v in r.items() if k not in ("schedule_type", "schedule_day", "weekday", "week_ordinal",
                                                     "interval_weeks", "anchor_date")},
         "person": names.get(r["profile_id"], ""), "monthly": round(hh.per_month(r["amount"], r["schedule"]), 2),
         **({"essential": bool(r["essential"])} if "essential" in r else {})}
        for r in rows
    ]
    return jsonify({**budget, "income_lines": strip(income), "lines": strip(items)})


@household_bp.route("/api/household/shares", methods=["PUT"])
def set_shares():
    """{"shares": {"<profile id>": 0.5, ...}}; shares are fractions and must add up to 1 or less."""
    data = request.get_json(silent=True) or {}
    shares = data.get("shares")
    if not isinstance(shares, dict):
        return jsonify({"error": "shares must be an object of profile id to fraction"}), 400
    clean = {}
    for key, value in shares.items():
        try:
            pid = int(key)
        except (TypeError, ValueError):
            return jsonify({"error": "unknown person"}), 400
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            return jsonify({"error": "each share must be between 0 and 1"}), 400
        clean[pid] = round(float(value), 4)
    if sum(clean.values()) > 1.0001:
        return jsonify({"error": "shares add up to more than 100%"}), 400
    conn = get_connection()
    known = {r["id"] for r in conn.execute("SELECT id FROM profiles").fetchall()}
    if not set(clean) <= known:
        conn.close()
        return jsonify({"error": "unknown person"}), 400
    for pid, value in clean.items():
        conn.execute("UPDATE profiles SET wants_share = ? WHERE id = ?", (value, pid))
    conn.commit()
    conn.close()
    return get_household()
