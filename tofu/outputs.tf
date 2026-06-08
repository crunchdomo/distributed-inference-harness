output "bucket_name" {
  value       = aws_s3_bucket.data.bucket
  description = "Data bucket (pass to stage_data.py --bucket)."
}
output "worker_function_name" {
  value       = aws_lambda_function.worker.function_name
  description = "Worker Lambda name."
}
output "state_machine_arn" {
  value       = aws_sfn_state_machine.fanout.arn
  description = "Distributed Map state machine ARN (pass to run.py --state-machine-arn)."
}
