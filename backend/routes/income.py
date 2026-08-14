from flask import Blueprint, jsonify, request

from backend.db import get_connection

income_bp = Blueprint("income", __name__)


@income_bp.route("/api/profiles/<int:profile_id>/income", methods=["GET"])
def list_income(profile_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, name, amount, pay_day FROM income_sources WHERE profile_id = ? ORDER BY pay_day",
        (profile_id,),
    ).fetchall()
    conn.close()
    return jsonify([dict(row) for row in rows])


@income_bp.route("/api/profiles/<int:profile_id>/income", methods=["POST"])
def create_income(profile_id):
    data = request.get_json()
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO income_sources (profile_id, name, amount, pay_day) VALUES (?, ?, ?, ?)",
        (profile_id, data["name"], data["amount"], data["pay_day"]),
    )
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    return jsonify({"id": new_id, "name": data["name"], "amount": data["amount"], "pay_day": data["pay_day"]}), 201


@income_bp.route("/api/profiles/<int:profile_id>/income/<int:income_id>", methods=["PUT"])
def update_income(profile_id, income_id):
    data = request.get_json()
    conn = get_connection()
    conn.execute(
        "UPDATE income_sources SET name = ?, amount = ?, pay_day = ? WHERE id = ? AND profile_id = ?",
        (data["name"], data["amount"], data["pay_day"], income_id, profile_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"id": income_id, "name": data["name"], "amount": data["amount"], "pay_day": data["pay_day"]})


@income_bp.route("/api/profiles/<int:profile_id>/income/<int:income_id>", methods=["DELETE"])
def delete_income(profile_id, income_id):
    conn = get_connection()
    conn.execute("DELETE FROM income_sources WHERE id = ? AND profile_id = ?", (income_id, profile_id))
    conn.commit()
    conn.close()
    return "", 204
