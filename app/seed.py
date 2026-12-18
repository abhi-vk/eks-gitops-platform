"""Load demo incidents so the app looks realistic in a demo.

Run once after migrations:  python -m app.seed
It does nothing if incidents already exist. The scenarios are generic
platform failures, with no real company or client data.
"""
from datetime import timedelta

from app import create_app
from app.extensions import db
from app.models import Incident, IncidentUpdate, utcnow

DEMO = [
    {
        "title": "incident-api pods in CrashLoopBackOff after deploy",
        "description": "New release v1.4.0 synced by Argo CD. Both pods restart every ~30s.",
        "severity": "P1", "service": "incident-api", "environment": "prod",
        "status": "resolved", "created_by": "oncall-engineer", "hours_ago": 50,
        "root_cause": "New image expected DATABASE_URL but the secret key was renamed. "
                      "Rolled back to v1.3.2 in Git, Argo CD synced the rollback.",
        "updates": ["kubectl logs shows KeyError: DATABASE_URL",
                    "Reverted image tag in gitops repo, rollback synced"],
    },
    {
        "title": "Pod OOMKilled under load",
        "description": "incident-api pod restarted with reason OOMKilled during load test.",
        "severity": "P2", "service": "incident-api", "environment": "prod",
        "status": "resolved", "created_by": "oncall-engineer", "hours_ago": 30,
        "root_cause": "Memory limit 128Mi too low. Raised to 256Mi in Helm values.",
        "updates": ["kubectl describe pod: Last State Terminated, Reason OOMKilled"],
    },
    {
        "title": "Argo CD sync failed for incident-tracker (dev)",
        "description": "Application shows SyncFailed: Helm template error.",
        "severity": "P3", "service": "argocd", "environment": "dev",
        "status": "investigating", "created_by": "platform-engineer", "hours_ago": 6,
        "updates": ["Template error in values-dev.yaml, checking last merged PR"],
    },
    {
        "title": "Nightly cleanup CronJob failed (exit code 1)",
        "description": "CronJob attachment-cleanup failed at 02:00, job pod in Error state.",
        "severity": "P3", "service": "attachment-cleanup", "environment": "prod",
        "status": "open", "created_by": "oncall-engineer", "hours_ago": 3,
        "updates": [],
    },
    {
        "title": "ImagePullBackOff: image tag not found in ECR",
        "description": "Deployment references a tag that CI never pushed.",
        "severity": "P2", "service": "incident-api", "environment": "dev",
        "status": "open", "created_by": "platform-engineer", "hours_ago": 1,
        "updates": [],
    },
    {
        "title": "CI pipeline blocked: Trivy found HIGH CVE in base image",
        "description": "GitHub Actions build failed at the image scan step.",
        "severity": "P4", "service": "ci-pipeline", "environment": "dev",
        "status": "resolved", "created_by": "platform-engineer", "hours_ago": 72,
        "root_cause": "Old python base image. Rebuilt on the patched python:3.12-slim.",
        "updates": ["Trivy report attached to the workflow run"],
    },
    {
        "title": "Nightly cleanup CronJob failed",
        "description": "Same failure as the other CronJob incident, logged twice.",
        "severity": "P3", "service": "attachment-cleanup", "environment": "prod",
        "status": "cancelled", "created_by": "oncall-engineer", "hours_ago": 2,
        "cancel_reason": "Duplicate of the earlier 'Nightly cleanup CronJob failed' incident",
        "updates": [],
    },
]


def seed() -> int:
    if db.session.scalar(db.select(db.func.count(Incident.id))):
        print("Incidents already exist, skipping demo data.")
        return 0
    now = utcnow()
    for item in DEMO:
        opened = now - timedelta(hours=item["hours_ago"])
        incident = Incident(
            title=item["title"], description=item["description"], severity=item["severity"],
            service=item["service"], environment=item["environment"], source="manual",
            status=item["status"], created_by=item["created_by"],
            root_cause=item.get("root_cause"), created_at=opened, updated_at=opened,
        )
        incident.updates.append(IncidentUpdate(
            message=f"Incident opened as {item['severity']} in {item['environment']}",
            author=item["created_by"], created_at=opened))
        for n, message in enumerate(item["updates"], start=1):
            incident.updates.append(IncidentUpdate(
                message=message, author=item["created_by"],
                created_at=opened + timedelta(minutes=15 * n)))
        if item["status"] == "cancelled":
            incident.cancel_reason = item["cancel_reason"]
            incident.updates.append(IncidentUpdate(
                message=f"Status changed open → cancelled. Reason: {item['cancel_reason']}",
                author=item["created_by"], created_at=opened + timedelta(minutes=10)))
        if item["status"] == "resolved":
            incident.resolved_at = opened + timedelta(hours=1)
            incident.updates.append(IncidentUpdate(
                message="Status changed open → resolved", author=item["created_by"],
                created_at=incident.resolved_at))
        db.session.add(incident)
    db.session.commit()
    print(f"Added {len(DEMO)} demo incidents.")
    return len(DEMO)


if __name__ == "__main__":
    with create_app().app_context():
        seed()
