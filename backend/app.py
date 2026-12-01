from flask import Flask, request

from backend import auth
from backend.db import close_connections, init_db
from backend.routes.accounts import accounts_bp
from backend.routes.csv_io import csv_bp
from backend.routes.income import income_bp
from backend.routes.line_items import line_items_bp
from backend.routes.overview import overview_bp
from backend.routes.pots import pots_bp
from backend.routes.profiles import profiles_bp
from backend.routes.settings import settings_bp
from backend.routes.summary import summary_bp
from backend.routes.transfers import transfers_bp
from backend.routes.connections import connections_bp
from backend.routes.statements import statements_bp
from backend.routes.household import household_bp
from backend.routes.transactions import transactions_bp
from backend.routes.forecast import forecast_bp


def create_app():
    app = Flask(__name__, static_folder="../frontend", static_url_path="")
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
    init_db()
    app.teardown_appcontext(close_connections)
    auth.configure(app)

    for bp in (profiles_bp, settings_bp, income_bp, line_items_bp, pots_bp, summary_bp,
               csv_bp, accounts_bp, overview_bp, transfers_bp, connections_bp, statements_bp,
               household_bp, transactions_bp, forecast_bp):
        app.register_blueprint(bp)

    @app.route("/")
    def index():
        return app.send_static_file("index.html")

    @app.after_request
    def no_store_api(resp):
        # Financial data shouldn't sit in shared or browser caches.
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        return resp

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
