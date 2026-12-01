from datetime import date

from flask import Blueprint, jsonify, request

from backend import forecast as fc
from backend.db import get_connection
from backend.routes.accounts import fetch_accounts
from backend.routes.household import _load
from backend.routes.transfers import fetch_transfers, serialize as serialize_transfer

forecast_bp = Blueprint("forecast", __name__)


@forecast_bp.route("/api/forecast", methods=["GET"])
def get_forecast():
    try:
        months = int(request.args.get("months", 12))
    except ValueError:
        return jsonify({"error": "months must be a whole number"}), 400
    conn = get_connection()
    profiles, settings, income, items = _load(conn)
    accounts = fetch_accounts(conn)
    transfers = [serialize_transfer(r) for r in fetch_transfers(conn)]
    transactions = [dict(r) for r in conn.execute("SELECT account_id, date, amount FROM transactions").fetchall()]
    conn.close()
    return jsonify(fc.run(profiles, settings, income, items, accounts, transfers, date.today(), months, transactions))
