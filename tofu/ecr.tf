# Registry for the worker container image (built & pushed by build.tf).
resource "aws_ecr_repository" "worker" {
  name         = "${var.project}-worker"
  force_delete = true
  image_scanning_configuration {
    scan_on_push = false
  }
}
