data "aws_caller_identity" "current" {}

# 1. Trust GitHub as an identity provider: AWS can now check that a token
#    really was signed by GitHub. One per AWS account.
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"] # the token's "aud" must be STS
}

# 2. The role CI assumes. The trust policy decides WHO may assume it.
resource "aws_iam_role" "github_actions" {
  name = "github-actions-ecr-push"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          # The key line: only this repo, only the main branch.
          # Without it, any GitHub repo in the world could assume this role.
          "token.actions.githubusercontent.com:sub" = "repo:${var.github_owner}@${var.github_owner_id}/${var.github_repo_name}@${var.github_repo_id}:ref:refs/heads/main"
        }
      }
    }]
  })

  max_session_duration = 3600 # credentials expire after 1 hour
}

# 3. WHAT the role may do: push to one ECR repo, nothing else.
resource "aws_iam_role_policy" "ecr_push" {
  name = "ecr-push-incident-tracker"
  role = aws_iam_role.github_actions.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # docker login to ECR. AWS only allows "*" for this action.
        Sid      = "EcrLogin"
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*"
      },
      {
        # Upload layers and the image manifest, to this one repo only.
        Sid    = "PushToAppRepo"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:InitiateLayerUpload",
          "ecr:UploadLayerPart",
          "ecr:CompleteLayerUpload",
          "ecr:PutImage",
          # Read a manifest: Docker's containerd image store pushes the image's
          # manifest, then HEAD-checks it before pushing the index on top.
          # Without this the push fails with "HEAD .../manifests/sha256:... 403".
          "ecr:BatchGetImage",
        ]
        Resource = "arn:aws:ecr:${var.region}:${data.aws_caller_identity.current.account_id}:repository/${var.ecr_repo_name}"
      }
    ]
  })
}
