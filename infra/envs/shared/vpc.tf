# Network for the whole platform: 1 VPC, 2 AZs, public/private/database subnets.
# Uses the community module (terraform-aws-modules/vpc), the most widely used VPC module.
module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 6.9" # any 6.x from 6.9 up, never 7.0

  name = var.name
  cidr = var.vpc_cidr
  azs  = var.azs

  # One subnet of each kind per AZ (index 0 = first AZ, index 1 = second AZ).
  public_subnets   = ["10.0.0.0/24", "10.0.1.0/24"]     # ALB + NAT gateway
  private_subnets  = ["10.0.16.0/20", "10.0.32.0/20"]   # EKS nodes and pods (each pod uses a VPC IP)
  database_subnets = ["10.0.100.0/24", "10.0.101.0/24"] # RDS only

  # Outbound internet for private subnets through ONE NAT gateway (cost saving).
  # Prod-grade setup: one_nat_gateway_per_az = true, single_nat_gateway = false.
  enable_nat_gateway = true
  single_nat_gateway = true

  # Database subnets get their own route table with no internet route at all.
  create_database_subnet_route_table     = true
  create_database_internet_gateway_route = false
  create_database_nat_gateway_route      = false
  create_database_subnet_group           = true # RDS needs a subnet group spanning 2 AZs

  # Needed for EKS and for private DNS names inside the VPC.
  enable_dns_hostnames = true
  enable_dns_support   = true

  # Tags the AWS Load Balancer Controller uses to find where to put load balancers.
  public_subnet_tags = {
    "kubernetes.io/role/elb" = 1 # internet-facing ALBs go here
  }
  private_subnet_tags = {
    "kubernetes.io/role/internal-elb" = 1 # internal load balancers go here
  }
}

# Free shortcut from the VPC to S3: S3 traffic (attachments, ECR image layers)
# skips the NAT gateway, so we don't pay NAT data-processing charges for it.
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = module.vpc.vpc_id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = module.vpc.private_route_table_ids

  tags = {
    Name = "${var.name}-s3-endpoint"
  }
}
