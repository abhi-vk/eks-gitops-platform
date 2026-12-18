"""Incident Tracker: logs failures on the EKS platform (pod crashes, failed
jobs, bad deploys) with a timeline, root cause and file attachments.

create_app() builds the Flask app. Tests call it with their own settings;
gunicorn uses the app built in app/main.py.
"""
import logging
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from .config import Config
from .extensions import db
from .storage import S3Storage

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(overrides: dict | None = None) -> Flask:
    # Logs go to stdout. In Kubernetes, `kubectl logs` and the log collector read them.
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)

    db.init_app(app)
    from . import models  # noqa: F401  (registers the tables with SQLAlchemy)

    app.extensions["storage"] = S3Storage(
        bucket=app.config["S3_BUCKET"],
        region=app.config["AWS_REGION"],
        endpoint_url=app.config["S3_ENDPOINT_URL"],
        auto_create_bucket=app.config["S3_AUTO_CREATE_BUCKET"],
        # Local runs need the S3 stand-in from docker compose. On AWS (APP_ENV dev/prod) real S3 is used.
        enabled=bool(app.config["S3_ENDPOINT_URL"]) or app.config["APP_ENV"] != "local",
    )

    from .api import bp as api_bp
    from .health import bp as health_bp
    from .metrics import init_metrics

    init_metrics(app)
    app.register_blueprint(health_bp)
    app.register_blueprint(api_bp)

    @app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    # API clients get JSON errors, not HTML error pages.
    @app.errorhandler(404)
    def not_found(_):
        if request.path.startswith("/api/"):
            return jsonify({"error": "not found"}), 404
        return "Not found", 404

    @app.errorhandler(405)
    def method_not_allowed(_):
        return jsonify({"error": "method not allowed"}), 405

    @app.errorhandler(413)
    def too_large(_):
        limit_mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        return jsonify({"error": f"file too large (max {limit_mb} MB)"}), 413

    return app
