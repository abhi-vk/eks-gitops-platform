variable "region" {
  description = "AWS region for all shared resources."
  type        = string
  default     = "ap-southeast-2"
}

variable "name" {
  description = "Name prefix for shared resources (VPC, subnets, NAT...)."
  type        = string
  default     = "eks-gitops"
}

variable "vpc_cidr" {
  description = "Address range of the whole VPC."
  type        = string
  default     = "10.0.0.0/16"
}

variable "azs" {
  description = "Two availability zones in the region (EKS and RDS need at least 2)."
  type        = list(string)
  default     = ["ap-southeast-2a", "ap-southeast-2b"]
}

variable "kubernetes_version" {
  description = "EKS Kubernetes version (1.37 = AWS default in standard support, Dec 2026)."
  type        = string
  default     = "1.37"
}

variable "node_instance_type" {
  description = "EC2 type for the worker nodes. The free-plan account only allows free-tier-eligible types (t3.medium is refused)."
  type        = string
  default     = "c7i-flex.large"
}

variable "postgres_version" {
  description = "PostgreSQL major version for RDS (matches postgres:16 in docker compose)."
  type        = string
  default     = "16"
}

variable "db_instance_class" {
  description = "RDS instance size. db.t4g.micro = 2 vCPU (burstable), 1 GB RAM, cheapest."
  type        = string
  default     = "db.t4g.micro"
}
