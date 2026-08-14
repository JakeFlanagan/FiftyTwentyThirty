from flask import Blueprint, jsonify, request

from backend.db import get_connection

profiles_bp = Blueprint("profiles", __name__)


@profiles_bp.route("/api/profiles", methods=["GET"])
def list_profiles():
    conn = get_connection()
    rows = conn.execute("SELECT id, name FROM profiles ORDER BY id").fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@profiles_bp.route("/api/profiles", methods=["POST"])
def create_profile():
    data = request.get_json()
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name is required"}), 400

    conn = get_connection()
    existing = conn.execute("SELECT id FROM profiles WHERE name = ?", (name,)).fetchone()
    if existing:
        conn.close()
        return jsonify({"error": "a profile with that name already exists"}), 400

    cursor = conn.execute("INSERT INTO profiles (name) VALUES (?)", (name,))
    profile_id = cursor.lastrowid
    conn.execute(
        "INSERT INTO settings (profile_id, reset_day, theme) VALUES (?, 3, 'light')",
        (profile_id,),
    )
    conn.execute(
        "INSERT INTO pots (profile_id, name, balance, target, is_general) VALUES (?, 'General', 0, NULL, 1)",
        (profile_id,),
    )
    conn.commit()
    conn.close()
    return jsonify({"id": profile_id, "name": name}), 201


@profiles_bp.route("/api/profiles/<int:profile_id>", methods=["DELETE"])
def delete_profile(profile_id):
    conn = get_connection()
    for table in ("line_items", "income_sources", "pots", "settings"):
        conn.execute(f"DELETE FROM {table} WHERE profile_id = ?", (profile_id,))
    conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
    conn.commit()
    conn.close()
    return "", 204
