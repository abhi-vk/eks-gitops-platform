"""Health endpoints used by Kubernetes probes.

/health  liveness:  "is the process alive?" Checks nothing external.
         If it fails, Kubernetes RESTARTS the container.
         It must not check the database. Otherwise a DB outage would make
         Kubernetes restart every pod in a loop, which fixes nothing.

/ready   readiness: "can this pod serve traffic right now?" Checks the database.
         If it fails, Kubernetes stops sending traffic to the pod (no restart).
"""
import logging

from flask import Blueprint, current_app, jsonify
from sqlalchemy import text

from .extensions import db

bp = Blueprint("health", __name__)
log = logging.getLogger(__name__)


@bp.get("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "version": current_app.config["APP_VERSION"],
            "environment": current_app.config["APP_ENV"],
        }
    )


@bp.get("/ready")
def ready():
    try:
        db.session.execute(text("SELECT 1"))
    except Exception:  # any DB error means "not ready"
        log.exception("Readiness check failed: database unreachable")
        db.session.rollback()
        return jsonify({"status": "not ready", "reason": "database unreachable"}), 503
    return jsonify({"status": "ready"})
