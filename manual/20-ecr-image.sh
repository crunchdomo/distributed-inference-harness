#!/usr/bin/env bash
# Step 3 — create ECR repo, then build & push the worker image. See TUTORIAL.md "Step 3".
set -euo pipefail
source ./00-env.sh

# TODO: create the repo
#   aws ecr create-repository --repository-name "$ECR_REPO" --region "$AWS_REGION"
# TODO: REPO_URI=$(aws ecr describe-repositories ... repositoryUri ...)
# TODO: docker login to ECR (aws ecr get-login-password | docker login ...)
# TODO: docker build --platform linux/amd64 -t "$REPO_URI:latest" ../worker
# TODO: docker push "$REPO_URI:latest"

echo "Step 3 not implemented yet — fill in per TUTORIAL.md, then re-run." && exit 1
