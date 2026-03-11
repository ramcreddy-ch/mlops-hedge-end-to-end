# ──────────────────────────────────────────────────────────────
# GPU Module — GPU node groups for training and inference
# ──────────────────────────────────────────────────────────────

variable "project_name" { type = string }
variable "environment" { type = string }
variable "cluster_name" { type = string }
variable "private_subnet_ids" { type = list(string) }
variable "node_role_arn" { type = string }
variable "gpu_training_instance_types" { type = list(string) }
variable "gpu_training_desired_size" { type = number }
variable "gpu_training_max_size" { type = number }
variable "gpu_inference_instance_types" { type = list(string) }
variable "gpu_inference_desired_size" { type = number }
variable "gpu_inference_max_size" { type = number }

# ── GPU Training Node Group (Spot for cost savings) ──────────

resource "aws_eks_node_group" "gpu_training" {
  cluster_name    = var.cluster_name
  node_group_name = "${var.project_name}-gpu-training"
  node_role_arn   = var.node_role_arn
  subnet_ids      = var.private_subnet_ids

  instance_types = var.gpu_training_instance_types
  capacity_type  = "SPOT"

  scaling_config {
    desired_size = var.gpu_training_desired_size
    max_size     = var.gpu_training_max_size
    min_size     = 0
  }

  ami_type = "AL2_x86_64_GPU"

  labels = {
    "workload-type"              = "gpu-training"
    "nvidia.com/gpu.present"     = "true"
  }

  taint {
    key    = "nvidia.com/gpu"
    value  = "true"
    effect = "NO_SCHEDULE"
  }

  tags = {
    "k8s.io/cluster-autoscaler/enabled"                   = "true"
    "k8s.io/cluster-autoscaler/${var.cluster_name}"        = "owned"
    Environment                                             = var.environment
  }
}

# ── GPU Inference Node Group (On-Demand for stability) ───────

resource "aws_eks_node_group" "gpu_inference" {
  cluster_name    = var.cluster_name
  node_group_name = "${var.project_name}-gpu-inference"
  node_role_arn   = var.node_role_arn
  subnet_ids      = var.private_subnet_ids

  instance_types = var.gpu_inference_instance_types
  capacity_type  = "ON_DEMAND"

  scaling_config {
    desired_size = var.gpu_inference_desired_size
    max_size     = var.gpu_inference_max_size
    min_size     = 1
  }

  ami_type = "AL2_x86_64_GPU"

  labels = {
    "workload-type"              = "gpu-inference"
    "nvidia.com/gpu.present"     = "true"
  }

  taint {
    key    = "nvidia.com/gpu"
    value  = "true"
    effect = "NO_SCHEDULE"
  }

  tags = {
    "k8s.io/cluster-autoscaler/enabled"                   = "true"
    "k8s.io/cluster-autoscaler/${var.cluster_name}"        = "owned"
    Environment                                             = var.environment
  }
}
