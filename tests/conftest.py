"""Test setup: in-memory SQLite for the DB, moto for a fake S3.

No Docker or AWS account needed, so CI can run these on every push.
"""
import boto3
import pytest
from moto import mock_aws

from app import create_app
from app.extensions import db

BUCKET = "test-incident-attachments"


@pytest.fixture
def app(monkeypatch):
    # Fake credentials so boto3 never touches a real AWS account.
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-southeast-2")
    with mock_aws():
        boto3.client("s3", region_name="ap-southeast-2").create_bucket(
            Bucket=BUCKET,
            CreateBucketConfiguration={"LocationConstraint": "ap-southeast-2"},
        )
        app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "S3_BUCKET": BUCKET,
            "S3_ENDPOINT_URL": None,
            "APP_ENV": "test",
            "S3_AUTO_CREATE_BUCKET": False,
        })
        with app.app_context():
            db.create_all()
            yield app
            db.session.remove()
            db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def incident(client):
    response = client.post("/api/v1/incidents", json={
        "title": "incident-api pods in CrashLoopBackOff",
        "description": "Both pods restarting",
        "severity": "P1",
        "service": "incident-api",
        "environment": "prod",
        "created_by": "oncall",
    })
    assert response.status_code == 201
    return response.get_json()
