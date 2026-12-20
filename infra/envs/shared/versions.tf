# Shared platform pieces used by both dev and prod: VPC, EKS, ECR, RDS.
terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # Remote state: stored in the bucket that infra/bootstrap created.
  # Backend blocks cannot use variables, so the values are written out here.
  backend "s3" {
    bucket       = "eks-gitops-tfstate-179923444604"
    key          = "shared/terraform.tfstate" # path of this folder's state inside the bucket
    region       = "ap-southeast-2"
    encrypt      = true # state file encrypted in S3
    use_lockfile = true # lock file in S3 so two applies cannot run at once
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project   = "eks-gitops-platform"
      ManagedBy = "terraform"
      Component = "shared"
    }
  }
}
