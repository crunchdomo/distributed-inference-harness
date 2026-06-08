#!/usr/bin/env bash
# Shared config for the manual (CLI) build. Source this from the other scripts:
#   source ./00-env.sh
# Nothing here is hardcoded that shouldn't be — account/region come from your
# configured AWS CLI, matching the "no hardcoded account/region" constraint.
set -euo pipefail

export AWS_REGION="${AWS_REGION:-$(aws configure get region)}"
export ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"

# Resource names (manual build uses a distinct prefix so it never collides with
# the CDK stack on `main`).
export PROJECT="inference-harness-manual"
export BUCKET="${PROJECT}-${ACCOUNT_ID}-${AWS_REGION}"
export WORKER_FN="${PROJECT}-worker"
export ECR_REPO="${PROJECT}-worker"
export SM_NAME="${PROJECT}-fanout"

echo "region=${AWS_REGION} account=${ACCOUNT_ID}"
echo "bucket=${BUCKET}"
