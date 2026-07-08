# Step 5 — IAM. Fill in the WORKER role per TUTORIAL.md "Step 5".
# The STATE-MACHINE role + policy below is provided complete (it's the fiddly part:
# it must let the Map invoke the worker, touch S3, AND start its own child executions).

# --- Worker role: assume-by-Lambda, CloudWatch Logs, read/write the data bucket ---
data "aws_iam_policy_document" "worker_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "worker" {
  name               = "${var.project}-worker"
  assume_role_policy = data.aws_iam_policy_document.worker_assume.json
}

# Managed policy for CloudWatch Logs (the timing lines the scaling curve is built from).
resource "aws_iam_role_policy_attachment" "worker_logs" {
  role       = aws_iam_role.worker.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# Least-privilege S3: read input shards, write results — the one bucket only.
data "aws_iam_policy_document" "worker_s3" {
  statement {
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.data.arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn]
  }
}

resource "aws_iam_role_policy" "worker_s3" {
  role   = aws_iam_role.worker.id
  policy = data.aws_iam_policy_document.worker_s3.json
}

# --- State-machine role (PROVIDED) ---
data "aws_iam_policy_document" "sfn_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["states.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "sfn" {
  name               = "${var.project}-sfn"
  assume_role_policy = data.aws_iam_policy_document.sfn_assume.json
}

locals {
  sm_arn  = "arn:aws:states:${local.region}:${local.account_id}:stateMachine:${var.project}-fanout"
  sm_exec = "arn:aws:states:${local.region}:${local.account_id}:execution:${var.project}-fanout/*"
}

data "aws_iam_policy_document" "sfn" {
  statement {
    actions   = ["lambda:InvokeFunction"]
    resources = [aws_lambda_function.worker.arn, "${aws_lambda_function.worker.arn}:*"]
  }
  statement {
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.data.arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn]
  }
  # A Distributed Map runs each item as a CHILD execution, so the role must be able
  # to start/observe executions of its own state machine.
  statement {
    actions   = ["states:StartExecution", "states:DescribeExecution", "states:StopExecution", "states:RedriveExecution"]
    resources = [local.sm_arn, local.sm_exec]
  }
}

resource "aws_iam_role_policy" "sfn" {
  role   = aws_iam_role.sfn.id
  policy = data.aws_iam_policy_document.sfn.json
}
