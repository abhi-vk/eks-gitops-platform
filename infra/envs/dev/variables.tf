variable "region" {
  description = "AWS region for the dev resources."
  type        = string
  default     = "ap-southeast-2"
}

variable "environment" {
  description = "Environment name, used in resource names and tags."
  type        = string
  default     = "dev"
}
