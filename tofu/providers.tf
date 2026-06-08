# Region comes from AWS_REGION / AWS_DEFAULT_REGION in the environment — not
# hardcoded (same rule as the CDK app on `main`).
provider "aws" {}
