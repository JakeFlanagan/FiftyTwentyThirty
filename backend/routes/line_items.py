from flask import Blueprint, jsonify, request

from backend.db import get_connection

line_items_bp = Blueprint("line_items", __name__)


@line_items_bp.route("/api/profiles/<int:profile_id>/line_items", methods=["GET"])
def list_line_items(profile_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, bucket, name, amount, status FROM line_items WHERE profile_id = ? ORDER BY bucket, id",
        (profile_id,),
    ).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@line_items_bp.route("/api/profiles/<int:profile_id>/line_items", methods=["POST"])
def create_line_item(profile_id):
    data = request.get_json()
    status = data.get("status", "normal")
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO line_items (profile_id, bucket, name, amount, status) VALUES (?, ?, ?, ?, ?)",
        (profile_id, data["bucket"], data["name"], data["amount"], status),
    )
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    return jsonify({
        "id": new_id, "bucket": data["bucket"], "name": data["name"],
        "amount": data["amount"], "status": status,
    }), 201


@line_items_bp.route("/api/profiles/<int:profile_id>/line_items/<int:item_id>", methods=["PUT"])
def update_line_item(profile_id, item_id):
    data = request.get_json()
    status = data.get("status", "normal")
    conn = get_connection()
    conn.execute(
        "UPDATE line_items SET bucket = ?, name = ?, amount = ?, status = ? WHERE id = ? AND profile_id = ?",
        (data["bucket"], data["name"], data["amount"], status, item_id, profile_id),
    )
    conn.commit()
    conn.close()
    return jsonify({
        "id": item_id, "bucket": data["bucket"], "name": data["name"],
        "amount": data["amount"], "status": status,
    })


@line_items_bp.route("/api/profiles/<int:profile_id>/line_items/<int:item_id>", methods=["DELETE"])
def delete_line_item(profile_id, item_id):
    conn = get_connection()
    conn.execute("DELETE FROM line_items WHERE id = ? AND profile_id = ?", (item_id, profile_id))
    conn.commit()
    conn.close()
    return "", 204
