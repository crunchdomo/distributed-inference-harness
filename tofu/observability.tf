# Observability — a dedicated READ-ONLY IAM user for Grafana's CloudWatch source.
# OPTIONAL: for local work you can instead mount your own ~/.aws (see
# grafana/TUTORIAL.md Step 2). Use this for a "proper", least-privilege setup.
#
# ⚠️ aws_iam_access_key puts the secret in Tofu STATE — keep state private (or use
# the mounted-creds option). Fill in per grafana/TUTORIAL.md "Step 2".
#
# TODO: resource "aws_iam_user" "grafana" { name = "${var.project}-grafana-ro" }
#
# TODO: data "aws_iam_policy_document" "grafana_ro" {
#   statement {
#     actions = [
#       "cloudwatch:GetMetricData", "cloudwatch:GetMetricStatistics",
#       "cloudwatch:ListMetrics", "cloudwatch:DescribeAlarmsForMetric",
#       "tag:GetResources",
#       "logs:DescribeLogGroups", "logs:GetLogGroupFields",
#       "logs:StartQuery", "logs:StopQuery", "logs:GetQueryResults",
#       "states:ListExecutions", "states:DescribeExecution"
#     ]
#     resources = ["*"]   # read-only metric/log APIs aren't resource-scoped
#   }
# }
#
# TODO: resource "aws_iam_user_policy" "grafana_ro" {
#   user   = aws_iam_user.grafana.name
#   policy = data.aws_iam_policy_document.grafana_ro.json
# }
#
# TODO: resource "aws_iam_access_key" "grafana" { user = aws_iam_user.grafana.name }
# TODO: output "grafana_access_key_id"     { value = aws_iam_access_key.grafana.id }
# TODO: output "grafana_secret_access_key" { value = aws_iam_access_key.grafana.secret, sensitive = true }
