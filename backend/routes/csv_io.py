from flask import Blueprint, Response, jsonify, request

from backend.csv_format import EXAMPLE_CSV, TEMPLATE_CSV, export_profile, parse_rows
from backend.db import get_connection

csv_bp = Blueprint("csv_io", __name__)


@csv_bp.route("/api/profiles/<int:profile_id>/csv/preview", methods=["POST"])
def preview_csv(profile_id):
    csv_text = request.get_data(as_text=True)
    parsed, errors = parse_rows(csv_text)
    return jsonify({"rows": parsed, "errors": errors})


@csv_bp.route("/api/profiles/<int:profile_id>/csv/commit", methods=["POST"])
def commit_csv(profile_id):
    mode = request.args.get("mode", "append")
    csv_text = request.get_data(as_text=True)
    parsed, errors = parse_rows(csv_text)
    if errors:
        return jsonify({"errors": errors}), 400

    conn = get_connection()
    if mode == "replace":
        conn.execute("DELETE FROM income_sources WHERE profile_id = ?", (profile_id,))
        conn.execute("DELETE FROM line_items WHERE profile_id = ?", (profile_id,))
        conn.execute("DELETE FROM pots WHERE profile_id = ? AND is_general = 0", (profile_id,))
        conn.execute(
            "UPDATE pots SET balance = 0, target = NULL WHERE profile_id = ? AND is_general = 1",
            (profile_id,),
        )

    for row in parsed:
        if row["type"] == "income":
            conn.execute(
                "INSERT INTO income_sources (profile_id, name, amount, schedule_type, schedule_day) VALUES (?, ?, ?, 'monthday', ?)",
                (profile_id, row["name"], row["amount"], row["pay_day"]),
            )
        elif row["type"] == "line_item":
            conn.execute(
                "INSERT INTO line_items (profile_id, bucket, name, amount, status, schedule_type) "
                "VALUES (?, ?, ?, ?, ?, 'none')",
                (profile_id, row["bucket"], row["name"], row["amount"], row["status"]),
            )
        elif row["type"] == "pot":
            if row["name"] == "General":
                conn.execute(
                    "UPDATE pots SET balance = ?, target = ? WHERE profile_id = ? AND is_general = 1",
                    (row["balance"], row["target"], profile_id),
                )
            else:
                conn.execute(
                    "INSERT INTO pots (profile_id, name, balance, target, is_general) VALUES (?, ?, ?, ?, 0)",
                    (profile_id, row["name"], row["balance"], row["target"]),
                )
    conn.commit()
    conn.close()
    return jsonify({"imported": len(parsed)})


@csv_bp.route("/api/profiles/<int:profile_id>/csv/export", methods=["GET"])
def export_csv(profile_id):
    conn = get_connection()
    income_sources = [dict(r) for r in conn.execute(
        "SELECT name, amount, schedule_day AS pay_day FROM income_sources WHERE profile_id = ?", (profile_id,)
    ).fetchall()]
    line_items = [dict(r) for r in conn.execute(
        "SELECT bucket, name, amount, status FROM line_items WHERE profile_id = ?", (profile_id,)
    ).fetchall()]
    pots = [dict(r) for r in conn.execute(
        "SELECT name, balance, target FROM pots WHERE profile_id = ?", (profile_id,)
    ).fetchall()]
    conn.close()
    csv_text = export_profile(income_sources, line_items, pots)
    return Response(
        csv_text, mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=budget_export.csv"},
    )


@csv_bp.route("/api/csv/template", methods=["GET"])
def download_template():
    return Response(
        TEMPLATE_CSV, mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=budget_template.csv"},
    )


@csv_bp.route("/api/csv/example", methods=["GET"])
def download_example():
    return Response(
        EXAMPLE_CSV, mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=budget_example.csv"},
    )
