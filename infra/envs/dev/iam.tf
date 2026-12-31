# IRSA (IAM Roles for Service Accounts): gives the dev app pod access to the
# dev bucket with temporary credentials, so no AWS key is stored anywhere.

# Read-only look at the shared state, to get the cluster's OIDC provider.
# A new cluster gets a new OIDC address, so after every rebuild of shared,
# apply this folder again. Always apply shared first, then dev.
data "terraform_remote_state" "shared" {
  backend = "s3"
  config = {
    bucket = "eks-gitops-tfstate-179923444604"
    key    = "shared/terraform.tfstate"
    region = "ap-southeast-2"
  }
}

locals {
  oidc_provider_arn = data.terraform_remote_state.shared.outputs.oidc_provider_arn
  # The part after "oidc-provider/": the issuer address used in the conditions.
  oidc_issuer = split("oidc-provider/", local.oidc_provider_arn)[1]
}

# WHO may use the role: only the app's ServiceAccount in the dev namespace.
resource "aws_iam_role" "app" {
  name = "incident-tracker-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = local.oidc_provider_arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "${local.oidc_issuer}:aud" = "sts.amazonaws.com"
          # system:serviceaccount:<namespace>:<ServiceAccount name>
          "${local.oidc_issuer}:sub" = "system:serviceaccount:${var.environment}:incident-tracker-${var.environment}"
        }
      }
    }]
  })
}

# WHAT the role may do: upload and download files in the dev bucket only.
# No delete and no list, because the app never does either.
resource "aws_iam_role_policy" "attachments" {
  name = "attachments-bucket"
  role = aws_iam_role.app.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "ReadWriteAttachments"
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:PutObject"]
      Resource = "${aws_s3_bucket.attachments.arn}/*" # the files inside the bucket
    }]
  })
}
