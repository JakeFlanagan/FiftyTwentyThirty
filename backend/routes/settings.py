import os
import re
from datetime import date

from flask import Blueprint, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from backend.db import get_connection
from backend import schedule as sched_mod

settings_bp = Blueprint("settings", __name__)

_PIN_PATTERN = re.compile(r"\d{6}")
_COLUMNS = (
    "schedule_type, schedule_day, weekday, week_ordinal, interval_weeks, anchor_date, theme, "
    "pin_enabled, needs_pct, wants_pct, savings_pct, needs_label, wants_label, savings_label"
)
_DEFAULT_LABELS = {"needs": "Needs", "wants": "Wants", "savings": "Savings"}


def _validate_bucket_percentages(data):
    pcts = {}
    for bucket in ("needs", "wants", "savings"):
        key = f"{bucket}_pct"
        value = data.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0 or value > 1:
            return None, f"{key} must be a number between 0 and 1"
        pcts[key] = value
    if sum(pcts.values()) > 1 + 1e-9:
        return None, "needs_pct + wants_pct + savings_pct must not exceed 1"
    return pcts, None


def _resolve_bucket_labels(data):
    labels = {}
    for bucket, default in _DEFAULT_LABELS.items():
        key = f"{bucket}_label"
        labels[key] = (data.get(key) or "").strip() or default
    return labels


@settings_bp.route("/api/profiles/<int:profile_id>/settings", methods=["GET"])
def get_settings(profile_id):
    conn = get_connection()
    row = conn.execute(f"SELECT {_COLUMNS} FROM settings WHERE profile_id = ?", (profile_id,)).fetchone()
    conn.close()
    sched = sched_mod.schedule_from_row(row)
    next_date = sched_mod.next_occurrence(sched, date.today(), inclusive=True)
    return jsonify({
        "schedule": sched, "theme": row["theme"],
        "pin_enabled": bool(row["pin_enabled"]), "next_date": next_date.isoformat(),
        "needs_pct": row["needs_pct"], "wants_pct": row["wants_pct"], "savings_pct": row["savings_pct"],
        "needs_label": row["needs_label"], "wants_label": row["wants_label"], "savings_label": row["savings_label"],
    })


@settings_bp.route("/api/profiles/<int:profile_id>/settings/schedule", methods=["PUT"])
def update_schedule(profile_id):
    data = request.get_json()
    sched = sched_mod.normalize_schedule(data["schedule"])
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET schedule_type = ?, schedule_day = ?, weekday = ?, week_ordinal = ?, "
        "interval_weeks = ?, anchor_date = ? WHERE profile_id = ?",
        (sched["type"], sched["day"], sched["weekday"], sched["week_ordinal"],
         sched["interval_weeks"], sched["anchor_date"], profile_id),
    )
    conn.commit()
    conn.close()
    next_date = sched_mod.next_occurrence(sched, date.today(), inclusive=True)
    return jsonify({"schedule": sched, "next_date": next_date.isoformat()})


@settings_bp.route("/api/profiles/<int:profile_id>/settings/percentages", methods=["PUT"])
def update_percentages(profile_id):
    data = request.get_json()
    pcts, error = _validate_bucket_percentages(data)
    if error:
        return jsonify({"error": error}), 400
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET needs_pct = ?, wants_pct = ?, savings_pct = ? WHERE profile_id = ?",
        (pcts["needs_pct"], pcts["wants_pct"], pcts["savings_pct"], profile_id),
    )
    conn.commit()
    conn.close()
    return jsonify(pcts)


@settings_bp.route("/api/profiles/<int:profile_id>/settings/labels", methods=["PUT"])
def update_labels(profile_id):
    data = request.get_json()
    labels = _resolve_bucket_labels(data)
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET needs_label = ?, wants_label = ?, savings_label = ? WHERE profile_id = ?",
        (labels["needs_label"], labels["wants_label"], labels["savings_label"], profile_id),
    )
    conn.commit()
    conn.close()
    return jsonify(labels)


@settings_bp.route("/api/profiles/<int:profile_id>/pin", methods=["POST"])
def set_pin(profile_id):
    pin = (request.get_json() or {}).get("pin", "")
    if not _PIN_PATTERN.fullmatch(pin):
        return jsonify({"error": "pin must be exactly 6 digits"}), 400
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET pin_hash = ?, pin_enabled = 1 WHERE profile_id = ?",
        (generate_password_hash(pin), profile_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"pin_enabled": True})


@settings_bp.route("/api/profiles/<int:profile_id>/pin", methods=["DELETE"])
def clear_pin(profile_id):
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET pin_hash = NULL, pin_enabled = 0 WHERE profile_id = ?", (profile_id,)
    )
    conn.commit()
    conn.close()
    return "", 204


@settings_bp.route("/api/profiles/<int:profile_id>/pin/verify", methods=["POST"])
def verify_pin(profile_id):
    pin = (request.get_json() or {}).get("pin", "")
    conn = get_connection()
    row = conn.execute("SELECT pin_hash FROM settings WHERE profile_id = ?", (profile_id,)).fetchone()
    conn.close()
    ok = bool(row["pin_hash"]) and check_password_hash(row["pin_hash"], pin)
    return jsonify({"ok": ok})


@settings_bp.route("/api/profiles/<int:profile_id>/pin/reset", methods=["POST"])
def reset_pin(profile_id):
    reset_key = (request.get_json() or {}).get("reset_key", "")
    expected = os.environ.get("PIN_RESET_KEY")
    if not expected:
        return jsonify({"error": "PIN reset is not configured on this server"}), 400
    if reset_key != expected:
        return jsonify({"error": "incorrect reset key"}), 403
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET pin_hash = NULL, pin_enabled = 0 WHERE profile_id = ?", (profile_id,)
    )
    conn.commit()
    conn.close()
    return jsonify({"pin_enabled": False})
