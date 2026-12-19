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
