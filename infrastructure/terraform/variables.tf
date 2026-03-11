# ──────────────────────────────────────────────────────────────
# Variables
# ──────────────────────────────────────────────────────────────

variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
  default     = "mlops-platform"
}

variable "environment" {
  description = "Environment (dev, staging, production)"
  type        = string
  default     = "production"
}

variable "vpc_cidr" {
  description = "CIDR block for VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  description = "List of availability zones"
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b", "us-east-1c"]
}

# ── EKS ──────────────────────────────────────────────────────

variable "eks_cluster_version" {
  description = "EKS Kubernetes version"
  type        = string
  default     = "1.29"
}

variable "cpu_instance_types" {
  description = "Instance types for CPU node group"
  type        = list(string)
  default     = ["m5.xlarge", "m5.2xlarge"]
}

variable "cpu_desired_size" {
  type    = number
  default = 3
}

variable "cpu_max_size" {
  type    = number
  default = 10
}

variable "cpu_min_size" {
  type    = number
  default = 2
}

# ── GPU ──────────────────────────────────────────────────────

variable "gpu_training_instance_types" {
  description = "GPU instance types for training"
  type        = list(string)
  default     = ["g5.12xlarge"]
}

variable "gpu_training_desired_size" {
  type    = number
  default = 0
}

variable "gpu_training_max_size" {
  type    = number
  default = 8
}

variable "gpu_inference_instance_types" {
  description = "GPU instance types for inference"
  type        = list(string)
  default     = ["g5.xlarge"]
}

variable "gpu_inference_desired_size" {
  type    = number
  default = 2
}

variable "gpu_inference_max_size" {
  type    = number
  default = 20
}
