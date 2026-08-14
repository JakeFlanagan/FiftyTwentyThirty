from flask import Blueprint, jsonify, request

from backend.db import get_connection

settings_bp = Blueprint("settings", __name__)


@settings_bp.route("/api/profiles/<int:profile_id>/settings", methods=["GET"])
def get_settings(profile_id):
    conn = get_connection()
    row = conn.execute(
        "SELECT reset_day, theme FROM settings WHERE profile_id = ?", (profile_id,)
    ).fetchone()
    conn.close()
    return jsonify(dict(row))


@settings_bp.route("/api/profiles/<int:profile_id>/settings", methods=["PUT"])
def update_settings(profile_id):
    data = request.get_json()
    conn = get_connection()
    conn.execute(
        "UPDATE settings SET reset_day = ?, theme = ? WHERE profile_id = ?",
        (data["reset_day"], data["theme"], profile_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"reset_day": data["reset_day"], "theme": data["theme"]})
