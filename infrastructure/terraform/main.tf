# ──────────────────────────────────────────────────────────────
# Enterprise MLOps Platform — Root Terraform Configuration
# Provisions: VPC, EKS, S3, ECR, IAM, GPU Node Groups
# ──────────────────────────────────────────────────────────────

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.30"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.24"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "enterprise-mlops-platform"
      Environment = var.environment
      ManagedBy   = "terraform"
      Team        = "quant-platform"
    }
  }
}

# ──────────────────────────────────────────────────────────────
# VPC Module
# ──────────────────────────────────────────────────────────────

module "vpc" {
  source = "./modules/vpc"

  project_name       = var.project_name
  environment        = var.environment
  vpc_cidr           = var.vpc_cidr
  availability_zones = var.availability_zones
}

# ──────────────────────────────────────────────────────────────
# IAM Module
# ──────────────────────────────────────────────────────────────

module "iam" {
  source = "./modules/iam"

  project_name    = var.project_name
  environment     = var.environment
  eks_cluster_arn = module.eks.cluster_arn
  data_bucket_arn = module.s3.data_lake_bucket_arn
  model_bucket_arn = module.s3.model_artifacts_bucket_arn
  audit_bucket_arn = module.s3.audit_logs_bucket_arn
}

# ──────────────────────────────────────────────────────────────
# EKS Module
# ──────────────────────────────────────────────────────────────

module "eks" {
  source = "./modules/eks"

  project_name       = var.project_name
  environment        = var.environment
  cluster_version    = var.eks_cluster_version
  vpc_id             = module.vpc.vpc_id
  private_subnet_ids = module.vpc.private_subnet_ids
  node_role_arn      = module.iam.eks_node_role_arn
  cluster_role_arn   = module.iam.eks_cluster_role_arn

  cpu_instance_types    = var.cpu_instance_types
  cpu_desired_size      = var.cpu_desired_size
  cpu_max_size          = var.cpu_max_size
  cpu_min_size          = var.cpu_min_size
}

# ──────────────────────────────────────────────────────────────
# GPU Module
# ──────────────────────────────────────────────────────────────

module "gpu" {
  source = "./modules/gpu"

  project_name       = var.project_name
  environment        = var.environment
  cluster_name       = module.eks.cluster_name
  private_subnet_ids = module.vpc.private_subnet_ids
  node_role_arn      = module.iam.eks_node_role_arn

  gpu_training_instance_types  = var.gpu_training_instance_types
  gpu_training_desired_size    = var.gpu_training_desired_size
  gpu_training_max_size        = var.gpu_training_max_size
  gpu_inference_instance_types = var.gpu_inference_instance_types
  gpu_inference_desired_size   = var.gpu_inference_desired_size
  gpu_inference_max_size       = var.gpu_inference_max_size
}

# ──────────────────────────────────────────────────────────────
# S3 Module
# ──────────────────────────────────────────────────────────────

module "s3" {
  source = "./modules/s3"

  project_name = var.project_name
  environment  = var.environment
}

# ──────────────────────────────────────────────────────────────
# ECR Module
# ──────────────────────────────────────────────────────────────

module "ecr" {
  source = "./modules/ecr"

  project_name = var.project_name
  environment  = var.environment
  repositories = ["mlops-training", "mlops-serving", "mlops-transformer"]
}
