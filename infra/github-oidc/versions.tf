# Lets GitHub Actions use AWS with short-lived credentials (OIDC), no stored keys.
# Kept apart from envs/shared on purpose: shared is destroyed after every session,
# but this role costs nothing and should stay.
terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # Same state bucket as shared, its own key (path) inside it.
  backend "s3" {
    bucket       = "eks-gitops-tfstate-179923444604"
    key          = "github-oidc/terraform.tfstate"
    region       = "ap-southeast-2"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project   = "eks-gitops-platform"
      ManagedBy = "terraform"
      Component = "github-oidc"
    }
  }
}
