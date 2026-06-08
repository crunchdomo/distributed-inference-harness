#!/usr/bin/env bash
# Step 8 — start one execution and verify. See TUTORIAL.md "Step 8".
set -euo pipefail
source ./00-env.sh
CONCURRENCY="${1:-5}"
RUN_ID="${2:-manual-run-1}"

# TODO: SM_ARN=$(aws stepfunctions list-state-machines --query "stateMachines[?name=='$SM_NAME'].stateMachineArn" --output text)
# TODO: aws stepfunctions start-execution --state-machine-arn "$SM_ARN" \
#         --name "$RUN_ID" --input "{\"run_id\":\"$RUN_ID\",\"concurrency\":$CONCURRENCY}"
# TODO: poll describe-execution until status != RUNNING
# TODO: verify: aws s3 ls "s3://$BUCKET/results/$RUN_ID/" | wc -l  (== shard count)

echo "Step 8 not implemented yet — fill in per TUTORIAL.md, then re-run." && exit 1
