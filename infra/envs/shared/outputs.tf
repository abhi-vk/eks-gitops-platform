# Values printed after apply, and used later by the EKS and RDS code.
output "vpc_id" {
  value = module.vpc.vpc_id
}

output "public_subnet_ids" {
  value = module.vpc.public_subnets
}

output "private_subnet_ids" {
  value = module.vpc.private_subnets
}

output "database_subnet_group_name" {
  value = module.vpc.database_subnet_group_name
}

output "nat_public_ip" {
  description = "The one public IP all outbound traffic from private subnets comes from."
  value       = module.vpc.nat_public_ips
}

output "cluster_name" {
  value = module.eks.cluster_name
}

output "cluster_endpoint" {
  value = module.eks.cluster_endpoint
}

output "oidc_provider_arn" {
  description = "Used later to create IAM roles for pods (IRSA)."
  value       = module.eks.oidc_provider_arn
}

output "configure_kubectl" {
  description = "Run this after apply to point kubectl at the cluster."
  value       = "aws eks update-kubeconfig --region ${var.region} --name ${module.eks.cluster_name}"
}

output "ecr_repository_url" {
  description = "Where images are pushed: <account>.dkr.ecr.<region>.amazonaws.com/incident-tracker"
  value       = aws_ecr_repository.app.repository_url
}

output "rds_endpoint" {
  description = "Hostname:port the app connects to (goes into DATABASE_URL)."
  value       = aws_db_instance.postgres.endpoint
}

output "rds_master_secret_arn" {
  description = "Secrets Manager secret holding the generated DB password (read it, never print it in CI logs)."
  value       = aws_db_instance.postgres.master_user_secret[0].secret_arn
}
