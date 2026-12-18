"""All settings come from environment variables (12-factor config).

The same container image runs everywhere. Only the environment changes:
- local (docker-compose): Postgres container + SeaweedFS (S3-compatible)
- EKS dev / prod:         RDS Postgres + real S3, credentials via IRSA

Nothing secret has a real default here. Secrets are injected at runtime
(docker-compose locally, External Secrets from AWS Secrets Manager on EKS).
"""
import os


def _bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes")


class Config:
    # Database. Locally without Docker this falls back to a SQLite file,
    # so `python -m app.main` works with zero setup.
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///incident-tracker.db")
    # pool_pre_ping: test a pooled connection before using it, so a DB
    # restart or failover (e.g. RDS Multi-AZ) doesn't break the next request.
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Object storage for attachments.
    S3_BUCKET = os.environ.get("S3_BUCKET", "incident-attachments")
    # Set only for the local S3 stand-in. Empty on AWS, so boto3 uses real S3.
    S3_ENDPOINT_URL = os.environ.get("S3_ENDPOINT_URL") or None
    # Local only: create the bucket if missing. On AWS, Terraform owns the
    # bucket and the app's IAM role is not allowed to create buckets.
    S3_AUTO_CREATE_BUCKET = _bool("S3_AUTO_CREATE_BUCKET")
    AWS_REGION = os.environ.get("AWS_REGION", "ap-southeast-2")

    # Reject uploads bigger than this (Flask returns 413).
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_UPLOAD_MB", "5")) * 1024 * 1024

    # Shown by /health, so you can see which build and environment is live.
    APP_ENV = os.environ.get("APP_ENV", "local")
    APP_VERSION = os.environ.get("APP_VERSION", "dev")
