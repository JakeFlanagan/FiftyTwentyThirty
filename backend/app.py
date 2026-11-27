from flask import Flask

from backend.db import close_connections, init_db
from backend.routes.profiles import profiles_bp
from backend.routes.settings import settings_bp
from backend.routes.income import income_bp
from backend.routes.line_items import line_items_bp
from backend.routes.pots import pots_bp
from backend.routes.summary import summary_bp
from backend.routes.csv_io import csv_bp


def create_app():
    app = Flask(__name__, static_folder="../frontend", static_url_path="")
    init_db()
    app.teardown_appcontext(close_connections)

    app.register_blueprint(profiles_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(income_bp)
    app.register_blueprint(line_items_bp)
    app.register_blueprint(pots_bp)
    app.register_blueprint(summary_bp)
    app.register_blueprint(csv_bp)

    @app.route("/")
    def index():
        return app.send_static_file("index.html")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
