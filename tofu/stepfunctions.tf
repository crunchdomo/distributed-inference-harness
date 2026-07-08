# Distributed Map state machine. Orchestration lives in statemachine.asl.json
# (complete); templatefile() injects the bucket name and worker ARN. Outer machine
# is STANDARD; the Map runs EXPRESS child workflows (set in the ASL ProcessorConfig).
resource "aws_sfn_state_machine" "fanout" {
  name     = "${var.project}-fanout"
  role_arn = aws_iam_role.sfn.arn
  type     = "STANDARD"

  definition = templatefile("${path.module}/statemachine.asl.json", {
    bucket     = aws_s3_bucket.data.bucket
    worker_arn = aws_lambda_function.worker.arn
  })
}
