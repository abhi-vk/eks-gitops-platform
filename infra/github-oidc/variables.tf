variable "region" {
  description = "AWS region (the whole project uses one region)."
  type        = string
  default     = "ap-southeast-2"
}

variable "github_repo" {
  description = "The only GitHub repo allowed to use the role, as owner/name."
  type        = string
  default     = "abhi-vk/eks-gitops-platform"
}

variable "ecr_repo_name" {
  description = "ECR repository CI pushes to (created in envs/shared)."
  type        = string
  default     = "incident-tracker"
}
