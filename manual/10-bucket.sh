#!/usr/bin/env bash
# Step 1 — create the S3 bucket. See TUTORIAL.md "Step 1".
set -euo pipefail
source ./00-env.sh

# TODO: create the bucket (remember: LocationConstraint for every region but us-east-1)
#   aws s3api create-bucket --bucket "$BUCKET" --region "$AWS_REGION" \
#     --create-bucket-configuration LocationConstraint="$AWS_REGION"
# TODO: block public access
# TODO: enable default SSE (AES256)

echo "Step 1 not implemented yet — fill in per TUTORIAL.md, then re-run." && exit 1
