#!/usr/bin/env bash
# Step 6 — the Step Functions role. See TUTORIAL.md "Step 6".
# The policy below is provided in full (it's fiddly and easy to get wrong): it must
# let the state machine invoke the worker, read the manifest, write errors, AND
# start/describe/stop its own CHILD executions (that's how a Distributed Map runs).
set -euo pipefail
source ./00-env.sh

WORKER_ARN="arn:aws:lambda:${AWS_REGION}:${ACCOUNT_ID}:function:${WORKER_FN}"
SM_ARN="arn:aws:states:${AWS_REGION}:${ACCOUNT_ID}:stateMachine:${SM_NAME}"
SM_EXEC="arn:aws:states:${AWS_REGION}:${ACCOUNT_ID}:execution:${SM_NAME}/*"

# TODO: create-role with a trust policy allowing states.amazonaws.com to assume it
#   aws iam create-role --role-name "${PROJECT}-sfn-role" \
#     --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"states.amazonaws.com"},"Action":"sts:AssumeRole"}]}'

# Then attach this permissions policy (provided — just run it after create-role):
read -r -d '' POLICY <<JSON || true
{
  "Version": "2012-10-17",
  "Statement": [
    { "Effect": "Allow", "Action": "lambda:InvokeFunction",
      "Resource": ["${WORKER_ARN}", "${WORKER_ARN}:*"] },
    { "Effect": "Allow", "Action": ["s3:GetObject","s3:PutObject"],
      "Resource": "arn:aws:s3:::${BUCKET}/*" },
    { "Effect": "Allow", "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::${BUCKET}" },
    { "Effect": "Allow",
      "Action": ["states:StartExecution","states:DescribeExecution","states:StopExecution","states:RedriveExecution"],
      "Resource": ["${SM_ARN}", "${SM_EXEC}"] }
  ]
}
JSON
# TODO: aws iam put-role-policy --role-name "${PROJECT}-sfn-role" \
#         --policy-name fanout --policy-document "$POLICY"

echo "Step 6 not implemented yet — fill in per TUTORIAL.md, then re-run." && exit 1
