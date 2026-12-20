# Private image registry for the app. CI pushes here; EKS nodes pull from here
# (the node IAM role already has AmazonEC2ContainerRegistryReadOnly).
resource "aws_ecr_repository" "app" {
  name = "incident-tracker"

  # A tag can never be overwritten: tag v = git SHA always means the same image.
  image_tag_mutability = "IMMUTABLE"

  # Basic vulnerability scan every time an image is pushed (Trivy in CI is the main gate).
  image_scanning_configuration {
    scan_on_push = true
  }

  # This learning stack is destroyed every session, so allow deleting the repo
  # even when it still holds images. In production: false (protect the images).
  force_delete = true
}

# Housekeeping: old images are deleted automatically so storage doesn't grow forever.
resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Delete untagged images after 1 day"
        selection = {
          tagStatus   = "untagged"
          countType   = "sinceImagePushed"
          countUnit   = "days"
          countNumber = 1
        }
        action = { type = "expire" }
      },
      {
        rulePriority = 2
        description  = "Keep only the 20 most recent images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 20
        }
        action = { type = "expire" }
      }
    ]
  })
}
