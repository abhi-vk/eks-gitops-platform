# Goes into ci.yml (role-to-assume). Not a secret: it's useless without a
# valid GitHub token from this repo's main branch.
output "role_arn" {
  description = "IAM role GitHub Actions assumes."
  value       = aws_iam_role.github_actions.arn
}
