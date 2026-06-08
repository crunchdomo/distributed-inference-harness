#!/usr/bin/env bash
# Step 9 — delete everything, in reverse dependency order. See TUTORIAL.md "Step 9".
# Provided in full: order matters (you can't delete a role with policies still on
# it, or a non-empty bucket), and getting it wrong leaves orphaned billable resources.
set -uo pipefail   # NOT -e: keep going even if a resource is already gone
source ./00-env.sh

echo "Tearing down ${PROJECT}..."

# 1) State machine
SM_ARN=$(aws stepfunctions list-state-machines --query "stateMachines[?name=='$SM_NAME'].stateMachineArn" --output text 2>/dev/null || true)
[ -n "${SM_ARN:-}" ] && [ "$SM_ARN" != "None" ] && aws stepfunctions delete-state-machine --state-machine-arn "$SM_ARN"

# 2) Worker Lambda
aws lambda delete-function --function-name "$WORKER_FN" 2>/dev/null || true

# 3) IAM roles — detach/delete policies BEFORE deleting the role
for ROLE in "${PROJECT}-worker-role" "${PROJECT}-sfn-role"; do
  for P in $(aws iam list-role-policies --role-name "$ROLE" --query 'PolicyNames[]' --output text 2>/dev/null); do
    aws iam delete-role-policy --role-name "$ROLE" --policy-name "$P"
  done
  for A in $(aws iam list-attached-role-policies --role-name "$ROLE" --query 'AttachedPolicies[].PolicyArn' --output text 2>/dev/null); do
    aws iam detach-role-policy --role-name "$ROLE" --policy-arn "$A"
  done
  aws iam delete-role --role-name "$ROLE" 2>/dev/null || true
done

# 4) ECR repo (--force deletes images too)
aws ecr delete-repository --repository-name "$ECR_REPO" --force 2>/dev/null || true

# 5) S3 bucket (must be emptied; --force does that)
aws s3 rb "s3://$BUCKET" --force 2>/dev/null || true

echo "Teardown complete."
