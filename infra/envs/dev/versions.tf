# Resources that belong to the dev environment only.
terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # Same state bucket as shared, but a different key = a separate state file.
  # An apply or destroy here can't touch shared or prod resources.
  backend "s3" {
    bucket       = "eks-gitops-tfstate-179923444604"
    key          = "dev/terraform.tfstate"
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
      Component = var.environment
    }
  }
}
