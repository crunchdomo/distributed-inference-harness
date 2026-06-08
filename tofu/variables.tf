variable "project" {
  type        = string
  default     = "inference-harness-tofu" # distinct from the CDK stack on `main`
  description = "Name prefix for all resources."
}
variable "worker_memory_mb" {
  type    = number
  default = 3008 # held constant across the scale experiment; sets the vCPU share
}
variable "worker_timeout_s" {
  type    = number
  default = 300
}
variable "batch_size" {
  type    = number
  default = 32
}
variable "max_seq_len" {
  type    = number
  default = 128
}
