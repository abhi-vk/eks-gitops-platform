"""REST API: /api/v1/...

GET    /incidents                      list (filters: status, severity, environment, service)
POST   /incidents                      create
GET    /incidents/<id>                 one incident with timeline and attachments
PATCH  /incidents/<id>                 change status / severity / root cause / cancel reason,
                                       edit details (manual only). Incidents are never deleted:
                                       a mistake is closed as "cancelled" with a reason.
POST   /incidents/<id>/updates         add a timeline note
POST   /incidents/<id>/attachments     upload a file (multipart form, field "file")
GET    /attachments/<id>               download a file
"""
import io
import logging
import uuid

from flask import Blueprint, current_app, jsonify, request, send_file
from werkzeug.utils import secure_filename

from .extensions import db
from .metrics import INCIDENTS_CREATED
from .models import (ENVIRONMENTS, SEVERITIES, SOURCES, STATUSES, Attachment, Incident,
                     IncidentUpdate, utcnow)

bp = Blueprint("api", __name__, url_prefix="/api/v1")
log = logging.getLogger(__name__)

MAX_LIST = 200
# Editable incident details and their max length (description/environment are checked separately).
DETAIL_FIELDS = {"title": 200, "description": 10000, "service": 100, "environment": 10}


def error(message: str, status: int = 400):
    return jsonify({"error": message}), status


def _text(data: dict, field: str, max_len: int, required: bool = True) -> str | None:
    value = data.get(field)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValueError(f"'{field}' is required")
        return None
    if not isinstance(value, str):
        raise ValueError(f"'{field}' must be text")
    value = value.strip()
    if len(value) > max_len:
        raise ValueError(f"'{field}' must be at most {max_len} characters")
    return value


def _choice(data: dict, field: str, choices: tuple, default: str | None = None) -> str:
    value = data.get(field, default)
    if value not in choices:
        raise ValueError(f"'{field}' must be one of: {', '.join(choices)}")
    return value


STORAGE_OFF = ("attachments need object storage: run with docker compose (MinIO) "
               "or on AWS (S3)")


def _get_incident(incident_id: int) -> Incident | None:
    return db.session.get(Incident, incident_id)


@bp.get("/incidents")
def list_incidents():
    query = db.select(Incident)
    for field, choices in (("status", STATUSES), ("severity", SEVERITIES),
                           ("environment", ENVIRONMENTS)):
        value = request.args.get(field)
        if value:
            if value not in choices:
                return error(f"'{field}' must be one of: {', '.join(choices)}")
            query = query.where(getattr(Incident, field) == value)
    service = request.args.get("service")
    if service:
        query = query.where(Incident.service == service)
    query = query.order_by(Incident.created_at.desc(), Incident.id.desc()).limit(MAX_LIST)
    incidents = db.session.scalars(query).all()
    return jsonify([i.to_dict() for i in incidents])


@bp.post("/incidents")
def create_incident():
    data = request.get_json(silent=True) or {}
    try:
        incident = Incident(
            title=_text(data, "title", 200),
            description=_text(data, "description", 10000, required=False) or "",
            severity=_choice(data, "severity", SEVERITIES),
            service=_text(data, "service", 100),
            environment=_choice(data, "environment", ENVIRONMENTS),
            source=_choice(data, "source", SOURCES, default="manual"),
            created_by=_text(data, "created_by", 100),
            status="open",
        )
    except ValueError as exc:
        return error(str(exc))

    incident.updates.append(IncidentUpdate(
        message=f"Incident opened as {incident.severity} in {incident.environment}",
        author=incident.created_by,
    ))
    db.session.add(incident)
    db.session.commit()
    INCIDENTS_CREATED.labels(incident.severity, incident.environment, incident.source).inc()
    log.info("Incident %s created: %s %s", incident.id, incident.severity, incident.title)
    return jsonify(incident.to_dict(detail=True)), 201


@bp.get("/incidents/<int:incident_id>")
def get_incident(incident_id: int):
    incident = _get_incident(incident_id)
    if incident is None:
        return error("incident not found", 404)
    return jsonify(incident.to_dict(detail=True))


@bp.patch("/incidents/<int:incident_id>")
def update_incident(incident_id: int):
    incident = _get_incident(incident_id)
    if incident is None:
        return error("incident not found", 404)
    data = request.get_json(silent=True) or {}

    # Details (title, description, service, environment) can be edited only on
    # incidents a person created. Alert-created ones keep what the alert sent.
    if any(field in data for field in DETAIL_FIELDS) and incident.source != "manual":
        return error(f"details of '{incident.source}' incidents can't be edited", 403)

    try:
        author = _text(data, "author", 100)
        changes = []
        edited = []
        for field in DETAIL_FIELDS:
            if field not in data:
                continue
            if field == "environment":
                value = _choice(data, field, ENVIRONMENTS)
            elif field == "description":
                value = _text(data, field, 10000, required=False) or ""
            else:
                value = _text(data, field, DETAIL_FIELDS[field])
            if value != getattr(incident, field):
                setattr(incident, field, value)
                edited.append(field)
        if edited:
            changes.append(f"Edited details: {', '.join(edited)}")
        if "root_cause" in data:
            incident.root_cause = _text(data, "root_cause", 10000, required=False)
        if "cancel_reason" in data:
            incident.cancel_reason = _text(data, "cancel_reason", 2000, required=False)
        if "severity" in data:
            severity = _choice(data, "severity", SEVERITIES)
            if severity != incident.severity:
                changes.append(f"Severity changed {incident.severity} → {severity}")
                incident.severity = severity
        if "status" in data:
            status = _choice(data, "status", STATUSES)
            if status != incident.status:
                if status == "resolved":
                    if not incident.root_cause:
                        raise ValueError("'root_cause' is required to resolve an incident")
                    incident.resolved_at = utcnow()
                elif status == "cancelled":
                    if not incident.cancel_reason:
                        raise ValueError("'cancel_reason' is required to cancel an incident")
                    incident.resolved_at = None
                else:
                    incident.resolved_at = None  # reopened
                changes.append(f"Status changed {incident.status} → {status}")
                incident.status = status
        if incident.status == "resolved" and not incident.root_cause:
            raise ValueError("a resolved incident must keep a 'root_cause'")
        if incident.status == "cancelled" and not incident.cancel_reason:
            raise ValueError("a cancelled incident must keep a 'cancel_reason'")
    except ValueError as exc:
        db.session.rollback()
        return error(str(exc))

    if "root_cause" in data and incident.root_cause:
        changes.append(f"Root cause: {incident.root_cause}")
    if "cancel_reason" in data and incident.cancel_reason:
        changes.append(f"Cancel reason: {incident.cancel_reason}")
    for message in changes:
        incident.updates.append(IncidentUpdate(message=message, author=author))
    incident.updated_at = utcnow()
    db.session.commit()
    return jsonify(incident.to_dict(detail=True))


@bp.post("/incidents/<int:incident_id>/updates")
def add_update(incident_id: int):
    incident = _get_incident(incident_id)
    if incident is None:
        return error("incident not found", 404)
    data = request.get_json(silent=True) or {}
    try:
        update = IncidentUpdate(message=_text(data, "message", 5000),
                                author=_text(data, "author", 100))
    except ValueError as exc:
        return error(str(exc))
    incident.updates.append(update)
    incident.updated_at = utcnow()
    db.session.commit()
    return jsonify(update.to_dict()), 201


@bp.post("/incidents/<int:incident_id>/attachments")
def upload_attachment(incident_id: int):
    incident = _get_incident(incident_id)
    if incident is None:
        return error("incident not found", 404)
    if not current_app.extensions["storage"].enabled:
        return error(STORAGE_OFF, 503)
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return error("send the file in a multipart form field named 'file'")
    filename = secure_filename(upload.filename) or "attachment"
    uploaded_by = (request.form.get("uploaded_by") or "").strip()[:100] or "unknown"
    content = upload.read()
    content_type = upload.mimetype or "application/octet-stream"

    # Unique key, so two files with the same name never overwrite each other.
    key = f"incidents/{incident.id}/{uuid.uuid4().hex}-{filename}"
    storage = current_app.extensions["storage"]
    try:
        storage.upload(key, io.BytesIO(content), content_type)
    except Exception:
        log.exception("Upload to object storage failed for incident %s", incident.id)
        return error("could not store the file, try again later", 502)

    attachment = Attachment(filename=filename, content_type=content_type,
                            size_bytes=len(content), s3_key=key, uploaded_by=uploaded_by)
    incident.attachments.append(attachment)
    incident.updates.append(IncidentUpdate(message=f"Attached {filename}", author=uploaded_by))
    incident.updated_at = utcnow()
    db.session.commit()
    return jsonify(attachment.to_dict()), 201


@bp.get("/attachments/<int:attachment_id>")
def download_attachment(attachment_id: int):
    attachment = db.session.get(Attachment, attachment_id)
    if attachment is None:
        return error("attachment not found", 404)
    storage = current_app.extensions["storage"]
    if not storage.enabled:
        return error(STORAGE_OFF, 503)
    try:
        content = storage.download(attachment.s3_key)
    except Exception:
        log.exception("Download from object storage failed for attachment %s", attachment.id)
        return error("could not read the file, try again later", 502)
    return send_file(io.BytesIO(content), mimetype=attachment.content_type,
                     as_attachment=True, download_name=attachment.filename)
