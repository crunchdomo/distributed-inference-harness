data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  account_id  = data.aws_caller_identity.current.account_id
  region      = data.aws_region.current.name
  bucket_name = "${var.project}-${data.aws_caller_identity.current.account_id}-${data.aws_region.current.name}"
}
