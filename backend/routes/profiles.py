from flask import Blueprint, jsonify, request

from backend.db import create_profile_rows, get_connection

profiles_bp = Blueprint("profiles", __name__)

PROFILE_TABLES = ("line_items", "income_sources", "pots", "accounts", "settings")


def list_profile_rows(conn):
    # People alphabetically, the household always last.
    return conn.execute(
        "SELECT id, name, kind, wants_share FROM profiles "
        "ORDER BY CASE kind WHEN 'household' THEN 1 ELSE 0 END, name COLLATE NOCASE"
    ).fetchall()


def _clean_name(data):
    return (str((data or {}).get("name") or "")).strip()


@profiles_bp.route("/api/profiles", methods=["GET"])
def list_profiles():
    conn = get_connection()
    rows = list_profile_rows(conn)
    conn.close()
    return jsonify([dict(r) for r in rows])


@profiles_bp.route("/api/profiles", methods=["POST"])
def create_profile():
    name = _clean_name(request.get_json(silent=True))
    if not name:
        return jsonify({"error": "name is required"}), 400

    conn = get_connection()
    if conn.execute("SELECT id FROM profiles WHERE name = ?", (name,)).fetchone():
        conn.close()
        return jsonify({"error": "a profile with that name already exists"}), 400
    profile_id = create_profile_rows(conn, name)
    conn.commit()
    conn.close()
    return jsonify({"id": profile_id, "name": name, "kind": "person"}), 201


@profiles_bp.route("/api/profiles/<int:profile_id>", methods=["PUT"])
def rename_profile(profile_id):
    name = _clean_name(request.get_json(silent=True))
    if not name:
        return jsonify({"error": "name is required"}), 400
    conn = get_connection()
    clash = conn.execute(
        "SELECT id FROM profiles WHERE name = ? AND id != ?", (name, profile_id)
    ).fetchone()
    if clash:
        conn.close()
        return jsonify({"error": "a profile with that name already exists"}), 400
    conn.execute("UPDATE profiles SET name = ? WHERE id = ?", (name, profile_id))
    conn.commit()
    row = conn.execute("SELECT id, name, kind FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "profile not found"}), 404
    return jsonify(dict(row))


@profiles_bp.route("/api/profiles/<int:profile_id>", methods=["DELETE"])
def delete_profile(profile_id):
    conn = get_connection()
    row = conn.execute("SELECT kind FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    if row and row["kind"] == "household":
        conn.close()
        return jsonify({"error": "the household can't be deleted"}), 400
    for table in PROFILE_TABLES:
        conn.execute(f"DELETE FROM {table} WHERE profile_id = ?", (profile_id,))
    conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
    conn.commit()
    conn.close()
    return "", 204
