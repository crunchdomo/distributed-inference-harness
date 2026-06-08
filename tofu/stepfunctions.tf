# Step 7 — the Distributed Map state machine. Fill in per TUTORIAL.md "Step 7".
# The orchestration logic is in statemachine.asl.json (provided complete);
# templatefile() injects the bucket + worker ARN.
# TODO: resource "aws_sfn_state_machine" "fanout" {
#         name = "${var.project}-fanout", role_arn = aws_iam_role.sfn.arn, type = "STANDARD"
#         definition = templatefile("${path.module}/statemachine.asl.json", {
#           bucket = aws_s3_bucket.data.bucket, worker_arn = aws_lambda_function.worker.arn })
#       }
