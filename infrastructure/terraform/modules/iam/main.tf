# ──────────────────────────────────────────────────────────────
# IAM Module — Least-privilege roles for EKS workloads
# ──────────────────────────────────────────────────────────────

variable "project_name" { type = string }
variable "environment" { type = string }
variable "eks_cluster_arn" { type = string }
variable "data_bucket_arn" { type = string }
variable "model_bucket_arn" { type = string }
variable "audit_bucket_arn" { type = string }

# ── EKS Cluster Role ─────────────────────────────────────────

resource "aws_iam_role" "eks_cluster" {
  name = "${var.project_name}-eks-cluster-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "eks.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "eks_cluster_policy" {
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
  role       = aws_iam_role.eks_cluster.name
}

resource "aws_iam_role_policy_attachment" "eks_service_policy" {
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSServicePolicy"
  role       = aws_iam_role.eks_cluster.name
}

# ── EKS Node Role ────────────────────────────────────────────

resource "aws_iam_role" "eks_node" {
  name = "${var.project_name}-eks-node-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "eks_worker" {
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy"
  role       = aws_iam_role.eks_node.name
}

resource "aws_iam_role_policy_attachment" "eks_cni" {
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy"
  role       = aws_iam_role.eks_node.name
}

resource "aws_iam_role_policy_attachment" "ecr_read" {
  policy_arn = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
  role       = aws_iam_role.eks_node.name
}

# ── Training Pod Role (IRSA) ─────────────────────────────────

resource "aws_iam_role" "training" {
  name = "${var.project_name}-training-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRoleWithWebIdentity"
      Effect    = "Allow"
      Principal = { Federated = "arn:aws:iam::ACCOUNT:oidc-provider/oidc.eks.us-east-1.amazonaws.com" }
      Condition = {
        StringEquals = {
          "oidc.eks.us-east-1.amazonaws.com:sub" = "system:serviceaccount:ml-training:training-sa"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "training_s3" {
  name = "${var.project_name}-training-s3-policy"
  role = aws_iam_role.training.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:ListBucket"]
        Resource = ["${var.data_bucket_arn}", "${var.data_bucket_arn}/*"]
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:ListBucket"]
        Resource = ["${var.model_bucket_arn}", "${var.model_bucket_arn}/*"]
      }
    ]
  })
}

# ── Serving Pod Role (IRSA) ──────────────────────────────────

resource "aws_iam_role" "serving" {
  name = "${var.project_name}-serving-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRoleWithWebIdentity"
      Effect    = "Allow"
      Principal = { Federated = "arn:aws:iam::ACCOUNT:oidc-provider/oidc.eks.us-east-1.amazonaws.com" }
      Condition = {
        StringEquals = {
          "oidc.eks.us-east-1.amazonaws.com:sub" = "system:serviceaccount:ml-serving:kserve-sa"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "serving_s3" {
  name = "${var.project_name}-serving-s3-policy"
  role = aws_iam_role.serving.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:ListBucket"]
      Resource = ["${var.model_bucket_arn}", "${var.model_bucket_arn}/*"]
    }]
  })
}

# ── Outputs ──────────────────────────────────────────────────

output "eks_cluster_role_arn" { value = aws_iam_role.eks_cluster.arn }
output "eks_node_role_arn" { value = aws_iam_role.eks_node.arn }
output "training_role_arn" { value = aws_iam_role.training.arn }
output "serving_role_arn" { value = aws_iam_role.serving.arn }
