# Printed after apply. The shared/dev/prod folders put this name in their backend block.
output "state_bucket_name" {
  description = "Name of the S3 bucket that holds Terraform state."
  value       = aws_s3_bucket.tfstate.bucket
}
