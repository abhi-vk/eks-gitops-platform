# EKS cluster: AWS runs the control plane; our worker nodes run in the private subnets.
# Uses the community module (terraform-aws-modules/eks), the most widely used EKS module.
module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 21.30" # any 21.x from 21.30 up, never 22.0

  name               = var.name               # cluster name: eks-gitops
  kubernetes_version = var.kubernetes_version # 1.37

  # Network: the cluster and its nodes live in the private subnets from vpc.tf.
  vpc_id     = module.vpc.vpc_id
  subnet_ids = module.vpc.private_subnets

  # API endpoint: public so kubectl works from the laptop, private so nodes stay inside the VPC.
  # In a company: restrict endpoint_public_access_cidrs to office/VPN IPs.
  endpoint_public_access  = true
  endpoint_private_access = true

  # Access: only EKS access entries (no old aws-auth ConfigMap).
  # The identity that runs terraform (cli-admin) becomes cluster admin.
  authentication_mode                      = "API"
  enable_cluster_creator_admin_permissions = true

  # IRSA: creates the cluster's OIDC provider so pods can assume IAM roles later (stage 6).
  enable_irsa = true

  # Cost/simplicity for a learning cluster that is destroyed every session:
  # - no customer-managed KMS key (EKS still encrypts Kubernetes secrets with an AWS-owned key)
  # - no control-plane logs to CloudWatch (in production: enable at least "audit")
  create_kms_key              = false
  encryption_config           = null
  enabled_log_types           = []
  create_cloudwatch_log_group = false

  # Core add-ons every cluster needs. vpc-cni is installed before the nodes start,
  # because nodes need it to give pods their VPC IP addresses.
  addons = {
    vpc-cni = {
      before_compute = true
    }
    kube-proxy = {}
    coredns    = {}
  }

  # One managed node group (AKS: node pool) with 2 nodes, one per AZ.
  eks_managed_node_groups = {
    default = {
      ami_type       = "AL2023_x86_64_STANDARD" # Amazon Linux 2023, EKS-optimised
      instance_types = [var.node_instance_type] # c7i-flex.large: 2 vCPU, 4 GB, max 29 pods
      capacity_type  = "ON_DEMAND"              # SPOT = 60-70% cheaper but can be taken back

      min_size     = 2
      desired_size = 2
      max_size     = 3
    }
  }
}
