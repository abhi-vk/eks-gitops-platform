# Managed PostgreSQL for the app, in the isolated database subnets.

# Firewall for the database: only the EKS nodes may connect, and only on 5432.
# (Pods use the node's network interface, so pod traffic comes from the node security group.)
resource "aws_security_group" "rds" {
  name        = "${var.name}-rds"
  description = "PostgreSQL: allow 5432 from EKS nodes only"
  vpc_id      = module.vpc.vpc_id
}

resource "aws_vpc_security_group_ingress_rule" "rds_from_nodes" {
  security_group_id            = aws_security_group.rds.id
  referenced_security_group_id = module.eks.node_security_group_id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "PostgreSQL from EKS nodes"
}
# No egress rule needed: security groups are stateful, so replies are allowed automatically.

resource "aws_db_instance" "postgres" {
  identifier = "${var.name}-postgres"

  engine         = "postgres"
  engine_version = var.postgres_version # 16, same major version as docker compose
  instance_class = var.db_instance_class

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true # encrypted at rest

  # First database created inside the server. prod gets its own database later.
  db_name  = "incidents_dev"
  username = "incidents"

  # RDS generates the password and stores it in AWS Secrets Manager.
  # Nobody types it, and it never appears in code, state outputs or Git.
  manage_master_user_password = true

  # Network: private database subnets, only reachable through the security group above.
  db_subnet_group_name   = module.vpc.database_subnet_group_name
  vpc_security_group_ids = [aws_security_group.rds.id]
  publicly_accessible    = false

  # Learning-cluster settings (destroyed every session). Production values in brackets.
  multi_az                 = false # [true: standby copy in the second AZ, automatic failover]
  backup_retention_period  = 1     # [7-35 days]
  skip_final_snapshot      = true  # [false: take a snapshot before deleting]
  deletion_protection      = false # [true]
  delete_automated_backups = true
  apply_immediately        = true # [false: apply changes in the maintenance window]
}
