variable "region" {
  description = "AWS region (the whole project uses one region)."
  type        = string
  default     = "ap-southeast-2"
}

# GitHub now puts immutable IDs in the token's sub claim:
#   repo:<owner>@<owner_id>/<repo>@<repo_id>:ref:refs/heads/main
# The IDs never change, so a deleted-and-recreated repo (or a new account
# taking the old name) can't match. Seen in CloudTrail, 22 Dec 2026.
variable "github_owner" {
  description = "GitHub account that owns the repo."
  type        = string
  default     = "abhi-vk"
}

variable "github_owner_id" {
  description = "Numeric, never-changing ID of the GitHub account."
  type        = string
  default     = "97803980"
}

variable "github_repo_name" {
  description = "The only GitHub repo allowed to use the role."
  type        = string
  default     = "eks-gitops-platform"
}

variable "github_repo_id" {
  description = "Numeric, never-changing ID of the repo."
  type        = string
  default     = "1457752884"
}

variable "ecr_repo_name" {
  description = "ECR repository CI pushes to (created in envs/shared)."
  type        = string
  default     = "incident-tracker"
}
