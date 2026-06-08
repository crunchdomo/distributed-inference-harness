#!/usr/bin/env bash
# Step 4 — the worker's IAM role (trust + logs + S3). See TUTORIAL.md "Step 4".
set -euo pipefail
source ./00-env.sh

# TODO: create-role with a trust policy allowing lambda.amazonaws.com to assume it
# TODO: attach-role-policy AWSLambdaBasicExecutionRole (CloudWatch Logs)
# TODO: put-role-policy 's3-access' granting GetObject/PutObject on $BUCKET/* and
#       ListBucket on $BUCKET (least privilege)

echo "Step 4 not implemented yet — fill in per TUTORIAL.md, then re-run." && exit 1
