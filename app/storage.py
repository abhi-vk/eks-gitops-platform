"""Attachment storage in S3 (or a local S3-compatible server such as SeaweedFS).

Credentials are never passed in here. boto3 finds them itself:
- locally: AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY env vars (dummy values)
- on EKS:  IRSA. The pod's service account maps to an IAM role, and boto3
           picks up short-lived credentials automatically. No keys in the cluster.
"""
import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError


class S3Storage:
    def __init__(self, bucket: str, region: str, endpoint_url: str | None = None,
                 auto_create_bucket: bool = False, enabled: bool = True):
        self.bucket = bucket
        # False when running locally without an S3 server, so a plain `python -m app.main`
        # never falls back to your real AWS credentials (~/.aws) by accident.
        self.enabled = enabled
        self.region = region
        self.endpoint_url = endpoint_url
        self.auto_create_bucket = auto_create_bucket
        self._client = None

    @property
    def client(self):
        # Created on first use, not at import, so the app starts even if S3
        # is briefly unreachable. Only attachment requests depend on S3.
        if self._client is None:
            options = {"retries": {"max_attempts": 3, "mode": "standard"}}
            if self.endpoint_url:
                options["s3"] = {"addressing_style": "path"}  # local S3 servers need path-style URLs
            self._client = boto3.client(
                "s3",
                region_name=self.region,
                endpoint_url=self.endpoint_url,
                config=BotoConfig(**options),
            )
            if self.auto_create_bucket:
                self._ensure_bucket()
        return self._client

    def _ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except ClientError:
            if self.endpoint_url:
                self._client.create_bucket(Bucket=self.bucket)
            else:
                self._client.create_bucket(
                    Bucket=self.bucket,
                    CreateBucketConfiguration={"LocationConstraint": self.region},
                )

    def upload(self, key: str, fileobj, content_type: str) -> None:
        self.client.upload_fileobj(fileobj, self.bucket, key, ExtraArgs={"ContentType": content_type})

    def download(self, key: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        return response["Body"].read()
