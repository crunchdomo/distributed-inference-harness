# Build & push the worker image. CDK does this via DockerImageAsset; here it's an
# explicit null_resource so the OpenTofu flow is self-contained. Re-runs only when
# a worker file changes (filemd5 triggers), and only after the ECR repo exists.
resource "null_resource" "build_push" {
  triggers = {
    dockerfile   = filemd5("${path.module}/../worker/Dockerfile")
    app          = filemd5("${path.module}/../worker/app.py")
    fetch_model  = filemd5("${path.module}/../worker/fetch_model.py")
    requirements = filemd5("${path.module}/../worker/requirements.txt")
    repo         = aws_ecr_repository.worker.repository_url
  }

  provisioner "local-exec" {
    # x86_64 to match the CDK worker (onnxruntime crashes on Lambda arm64).
    command = <<-EOT
      set -euo pipefail
      aws ecr get-login-password --region ${local.region} \
        | docker login --username AWS --password-stdin ${local.account_id}.dkr.ecr.${local.region}.amazonaws.com
      docker build --platform linux/amd64 -t ${aws_ecr_repository.worker.repository_url}:latest ${path.module}/../worker
      docker push ${aws_ecr_repository.worker.repository_url}:latest
    EOT
  }

  depends_on = [aws_ecr_repository.worker]
}
