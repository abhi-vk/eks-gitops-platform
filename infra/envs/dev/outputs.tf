output "attachments_bucket_name" {
  description = "Goes into gitops/dev/values.yaml as S3_BUCKET."
  value       = aws_s3_bucket.attachments.bucket
}

output "app_role_arn" {
  description = "Goes on the dev ServiceAccount as eks.amazonaws.com/role-arn."
  value       = aws_iam_role.app.arn
}
