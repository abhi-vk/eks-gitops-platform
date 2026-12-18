"""Database tables.

incidents          one row per failure (what broke, how bad, where, status)
                   status: open -> investigating -> resolved, or cancelled (with a reason)
incident_updates   the timeline: notes and status changes on an incident
attachments        metadata only (name, size, S3 key). The file itself is in S3.

The schema is created by Alembic migrations (migrations/), never by the app
at startup, so schema changes are versioned and run once per deploy.
"""
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .extensions import db

SEVERITIES = ("P1", "P2", "P3", "P4")
STATUSES = ("open", "investigating", "resolved", "cancelled")
CLOSED_STATUSES = ("resolved", "cancelled")
ENVIRONMENTS = ("dev", "prod")
SOURCES = ("manual", "alertmanager")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:  # SQLite drops the timezone; values are stored as UTC
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


class Incident(db.Model):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(2), index=True)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    service: Mapped[str] = mapped_column(String(100))
    environment: Mapped[str] = mapped_column(String(10))
    source: Mapped[str] = mapped_column(String(20), default="manual")
    created_by: Mapped[str] = mapped_column(String(100))
    root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Why it was cancelled (duplicate, logged by mistake, false alarm).
    # Incidents are never deleted, only closed with a reason (audit trail).
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    updates: Mapped[list["IncidentUpdate"]] = relationship(
        back_populates="incident", cascade="all, delete-orphan", order_by="IncidentUpdate.id"
    )
    attachments: Mapped[list["Attachment"]] = relationship(
        back_populates="incident", cascade="all, delete-orphan", order_by="Attachment.id"
    )

    def to_dict(self, detail: bool = False) -> dict:
        data = {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "severity": self.severity,
            "status": self.status,
            "service": self.service,
            "environment": self.environment,
            "source": self.source,
            "created_by": self.created_by,
            "root_cause": self.root_cause,
            "cancel_reason": self.cancel_reason,
            "created_at": iso(self.created_at),
            "updated_at": iso(self.updated_at),
            "resolved_at": iso(self.resolved_at),
        }
        if detail:
            data["updates"] = [u.to_dict() for u in self.updates]
            data["attachments"] = [a.to_dict() for a in self.attachments]
        return data


class IncidentUpdate(db.Model):
    __tablename__ = "incident_updates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    message: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    incident: Mapped[Incident] = relationship(back_populates="updates")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "message": self.message,
            "author": self.author,
            "created_at": iso(self.created_at),
        }


class Attachment(db.Model):
    __tablename__ = "attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    s3_key: Mapped[str] = mapped_column(String(500), unique=True)
    uploaded_by: Mapped[str] = mapped_column(String(100))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    incident: Mapped[Incident] = relationship(back_populates="attachments")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "filename": self.filename,
            "content_type": self.content_type,
            "size_bytes": self.size_bytes,
            "uploaded_by": self.uploaded_by,
            "uploaded_at": iso(self.uploaded_at),
            "download_url": f"/api/v1/attachments/{self.id}",
        }
