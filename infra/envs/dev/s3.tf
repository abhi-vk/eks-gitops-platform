# Bucket for files attached to incidents in dev. Prod gets its own bucket.

# Used to make the bucket name unique (S3 names are global across all accounts).
data "aws_caller_identity" "current" {}

resource "aws_s3_bucket" "attachments" {
  bucket = "incident-tracker-${var.environment}-${data.aws_caller_identity.current.account_id}"

  # Dev only: lets terraform destroy delete the bucket even with files in it.
  # In prod: false, so real attachments can't be deleted by accident.
  force_destroy = true
}

# Never public. Users download files through the app, not from S3 directly.
resource "aws_s3_bucket_public_access_block" "attachments" {
  bucket                  = aws_s3_bucket.attachments.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Encrypt files at rest. S3 does this by default; written here to make it explicit.
resource "aws_s3_bucket_server_side_encryption_configuration" "attachments" {
  bucket = aws_s3_bucket.attachments.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}
