# Creates the S3 bucket that stores Terraform state for shared/dev/prod.
# Run once. Everything else in infra/ keeps its state in this bucket.

# Who am I logged in as? Used to make the bucket name unique per account.
data "aws_caller_identity" "current" {}

resource "aws_s3_bucket" "tfstate" {
  # S3 bucket names are global across all AWS accounts, so add the account ID.
  bucket = "eks-gitops-tfstate-${data.aws_caller_identity.current.account_id}"

  # Losing this bucket = Terraform forgets everything it built. Block deletion.
  lifecycle {
    prevent_destroy = true
  }
}

# Keep every old version of the state file, so a bad apply can be rolled back.
resource "aws_s3_bucket_versioning" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  versioning_configuration {
    status = "Enabled"
  }
}

# Encrypt state at rest (state can contain secrets such as DB passwords).
resource "aws_s3_bucket_server_side_encryption_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# The state bucket must never be public.
resource "aws_s3_bucket_public_access_block" "tfstate" {
  bucket                  = aws_s3_bucket.tfstate.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Old state versions are only needed for a while: delete them after 90 days.
resource "aws_s3_bucket_lifecycle_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  rule {
    id     = "expire-old-state-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 90
    }
  }
}
