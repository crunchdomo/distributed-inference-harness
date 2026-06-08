#!/usr/bin/env bash
# Step 7 — create the Distributed Map state machine from the ASL template.
# See TUTORIAL.md "Step 7" and statemachine.asl.json.
set -euo pipefail
source ./00-env.sh

# TODO: WORKER_ARN=$(aws lambda get-function ... FunctionArn ...)
# TODO: SFN_ROLE_ARN=$(aws iam get-role --role-name "${PROJECT}-sfn-role" ...)
# TODO: render the ASL — RESTRICT envsubst to just these two vars so it doesn't
#       touch the ASL's own $.run_id / $$.Map.Item.Value:
#   export WORKER_ARN BUCKET
#   envsubst '$BUCKET $WORKER_ARN' < statemachine.asl.json > /tmp/asl.json
# TODO: aws stepfunctions create-state-machine --name "$SM_NAME" \
#         --role-arn "$SFN_ROLE_ARN" --type STANDARD --definition file:///tmp/asl.json

echo "Step 7 not implemented yet — fill in per TUTORIAL.md, then re-run." && exit 1
