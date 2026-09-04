from flask import Blueprint, jsonify, request

from backend.db import get_connection

pots_bp = Blueprint("pots", __name__)


@pots_bp.route("/api/profiles/<int:profile_id>/pots", methods=["GET"])
def list_pots(profile_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, name, balance, target, is_general FROM pots "
        "WHERE profile_id = ? ORDER BY is_general DESC, name COLLATE NOCASE",
        (profile_id,),
    ).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@pots_bp.route("/api/profiles/<int:profile_id>/pots", methods=["POST"])
def create_pot(profile_id):
    data = request.get_json()
    balance = data.get("balance", 0)
    target = data.get("target")
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO pots (profile_id, name, balance, target, is_general) VALUES (?, ?, ?, ?, 0)",
        (profile_id, data["name"], balance, target),
    )
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    return jsonify({
        "id": new_id, "name": data["name"], "balance": balance, "target": target, "is_general": 0,
    }), 201


@pots_bp.route("/api/profiles/<int:profile_id>/pots/<int:pot_id>", methods=["PUT"])
def update_pot(profile_id, pot_id):
    data = request.get_json()
    target = data.get("target")
    conn = get_connection()
    conn.execute(
        "UPDATE pots SET name = ?, balance = ?, target = ? WHERE id = ? AND profile_id = ?",
        (data["name"], data["balance"], target, pot_id, profile_id),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id, name, balance, target, is_general FROM pots WHERE id = ? AND profile_id = ?",
        (pot_id, profile_id),
    ).fetchone()
    conn.close()
    return jsonify(dict(row))


@pots_bp.route("/api/profiles/<int:profile_id>/pots/<int:pot_id>", methods=["DELETE"])
def delete_pot(profile_id, pot_id):
    conn = get_connection()
    row = conn.execute(
        "SELECT is_general FROM pots WHERE id = ? AND profile_id = ?", (pot_id, profile_id)
    ).fetchone()
    if row and row["is_general"]:
        conn.close()
        return jsonify({"error": "The General pot can't be deleted"}), 400
    conn.execute("DELETE FROM pots WHERE id = ? AND profile_id = ?", (pot_id, profile_id))
    conn.commit()
    conn.close()
    return "", 204
