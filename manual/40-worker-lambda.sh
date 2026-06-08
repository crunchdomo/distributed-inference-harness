#!/usr/bin/env bash
# Step 5 — create the container-image worker Lambda + test-invoke. See TUTORIAL.md "Step 5".
set -euo pipefail
source ./00-env.sh

# TODO: REPO_URI=$(aws ecr describe-repositories ...)
# TODO: ROLE_ARN=$(aws iam get-role --role-name "${PROJECT}-worker-role" ...)
# TODO: aws lambda create-function --package-type Image --code ImageUri=...
#       --role "$ROLE_ARN" --architectures x86_64 --memory-size 3008 --timeout 300
#       --environment "Variables={BUCKET_NAME=$BUCKET,BATCH_SIZE=32,MAX_SEQ_LEN=128}"
#   (if it says the role can't be assumed, wait ~10s for IAM propagation and retry)
# TODO: test-invoke on input/sst2/shard-00000.jsonl and inspect the output

echo "Step 5 not implemented yet — fill in per TUTORIAL.md, then re-run." && exit 1
