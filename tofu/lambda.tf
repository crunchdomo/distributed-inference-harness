# Step 6 — the container-image worker Lambda. Fill in per TUTORIAL.md "Step 6".
# TODO: resource "aws_lambda_function" "worker" {
#         package_type = "Image", image_uri = "${aws_ecr_repository.worker.repository_url}:latest"
#         role = aws_iam_role.worker.arn, architectures = ["x86_64"]
#         memory_size = var.worker_memory_mb, timeout = var.worker_timeout_s
#         environment { variables = { BUCKET_NAME = ..., BATCH_SIZE = ..., MAX_SEQ_LEN = ... } }
#         depends_on = [null_resource.build_push]
#       }
