# Container-image worker Lambda — classifies one shard per invocation. Mirrors the
# CDK Worker: x86_64, memory held constant across the scale experiment (sets the
# per-worker vCPU share). Waits on build_push so the image exists before create.
resource "aws_lambda_function" "worker" {
  function_name = "${var.project}-worker"
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.worker.repository_url}:latest"
  role          = aws_iam_role.worker.arn
  architectures = ["x86_64"]
  memory_size   = var.worker_memory_mb
  timeout       = var.worker_timeout_s

  environment {
    variables = {
      BUCKET_NAME = aws_s3_bucket.data.bucket
      BATCH_SIZE  = tostring(var.batch_size)
      MAX_SEQ_LEN = tostring(var.max_seq_len)
    }
  }

  depends_on = [null_resource.build_push]
}
