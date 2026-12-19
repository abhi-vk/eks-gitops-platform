# Which Terraform and which provider versions this folder works with.
terraform {
  required_version = ">= 1.10" # 1.10+ can lock state in S3 without DynamoDB

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0" # any 6.x, never a surprise jump to 7.0
    }
  }

  # No "backend" block here on purpose: this folder creates the state bucket,
  # so its own (tiny) state stays in a local terraform.tfstate file.
}

provider "aws" {
  region = var.region

  # Tags added to every resource Terraform creates from this folder.
  default_tags {
    tags = {
      Project   = "eks-gitops-platform"
      ManagedBy = "terraform"
      Component = "bootstrap"
    }
  }
}
