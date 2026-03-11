# 🏗️ Chapter 2: Infrastructure Setup

> Provision the complete AWS infrastructure using Terraform — VPC, EKS, S3, ECR, IAM, and GPU node groups.

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | What is Terraform, IaC basics, cloud resource concepts |
| 🟡 **Intermediate** | Terraform modules, EKS networking, S3 lifecycle, IAM roles |
| 🔴 **Advanced** | IRSA, GPU node groups, cost optimization, multi-AZ HA, VPC flow logs |

---

## 🟢 Beginner: What is Infrastructure as Code (IaC)?

Instead of manually clicking through the AWS Console to create resources, we define our infrastructure in code (Terraform `.tf` files). This gives us:

| Benefit | Explanation |
|---------|-------------|
| **Reproducibility** | Run `terraform apply` and get an identical environment every time |
| **Version control** | Infrastructure changes are PR-reviewed just like application code |
| **Automation** | CI/CD can provision entire environments automatically |
| **Drift detection** | `terraform plan` shows you exactly what changed vs what was expected |
| **Documentation** | The code IS the documentation of your infrastructure |

### Terraform Workflow (3 Commands)

```bash
# 1. Initialize — download provider plugins (AWS, Kubernetes)
terraform init

# 2. Plan — preview what will be created/changed/destroyed
terraform plan -var-file=environments/production.tfvars -out=plan.out

# 3. Apply — execute the plan
terraform apply plan.out
```

---

## 🟡 Intermediate: Module Architecture

We organize Terraform into **modules** — reusable building blocks that encapsulate related resources:

```mermaid
graph TB
    subgraph "🏠 Terraform Root (main.tf)"
        A[main.tf] -->|calls| B[🌐 VPC Module]
        A -->|calls| C[☸️ EKS Module]
        A -->|calls| D[📦 S3 Module]
        A -->|calls| E[🐳 ECR Module]
        A -->|calls| F[🔑 IAM Module]
        A -->|calls| G[🎮 GPU Module]
    end

    subgraph "🌐 VPC (networking)"
        B --> B1[3 Public Subnets]
        B --> B2[3 Private Subnets]
        B --> B3[3 NAT Gateways]
        B --> B4[Internet Gateway]
        B --> B5[VPC Flow Logs]
    end

    subgraph "☸️ EKS (compute)"
        C --> C1[Control Plane]
        C --> C2[CPU Node Group - m5.xlarge]
        C --> C3[OIDC Provider - IRSA]
        C --> C4[Add-ons: CoreDNS, VPC CNI, EBS CSI]
    end

    subgraph "🎮 GPU (accelerated compute)"
        G --> G1[Training Nodes - g5.12xlarge SPOT]
        G --> G2[Inference Nodes - g5.xlarge ON-DEMAND]
    end

    subgraph "📦 S3 (storage)"
        D --> D1[Data Lake - raw ticks]
        D --> D2[Model Artifacts]
        D --> D3[Audit Logs - 7yr retention]
    end
```

### Why This Module Structure?

- **VPC module** is standalone — changing networking doesn't touch compute
- **GPU module** is separate from EKS — you can add/remove GPU nodes without affecting the cluster
- **IAM module** centralizes all permissions — security team can review in one place
- Each module has its own `main.tf`, `variables.tf`, and `outputs.tf`

---

## 🌐 VPC Module — Network Foundation

### What is a VPC?

A **Virtual Private Cloud** is your isolated network inside AWS. Think of it as your own private data center in the cloud.

### Why Multi-AZ?

AWS Availability Zones (AZs) are physically separate data centers within a region. If one AZ goes down (hardware failure, power outage), the others continue operating:

```
                        AWS Region: us-east-1
    ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
    │  AZ: 1a      │  │  AZ: 1b      │  │  AZ: 1c      │
    │              │  │              │  │              │
    │ Public:      │  │ Public:      │  │ Public:      │
    │  10.0.0.0/24 │  │ 10.0.1.0/24 │  │ 10.0.2.0/24 │
    │  (NAT, ALB)  │  │  (NAT, ALB)  │  │  (NAT, ALB)  │
    │              │  │              │  │              │
    │ Private:     │  │ Private:     │  │ Private:     │
    │  10.0.100/24 │  │ 10.0.101/24 │  │ 10.0.102/24 │
    │  (EKS nodes) │  │  (EKS nodes) │  │  (GPU nodes) │
    └──────────────┘  └──────────────┘  └──────────────┘
```

### Key Networking Concepts

| Concept | What It Is | Why We Need It |
|---------|-----------|----------------|
| **Public subnet** | Has a route to the internet via Internet Gateway | For ALB (load balancers), NAT Gateways |
| **Private subnet** | No direct internet access — all outbound goes through NAT | For EKS worker nodes (security requirement) |
| **NAT Gateway** | Allows private subnet resources to access the internet (but not the reverse) | GPU nodes need to pull Docker images from ECR |
| **VPC Flow Logs** | Records all network traffic metadata | Required for MiFID II / SOX compliance audit |

### Terraform Code (Key Sections)

```hcl
# Create the VPC
resource "aws_vpc" "main" {
  cidr_block           = "10.0.0.0/16"       # 65,536 IP addresses
  enable_dns_hostnames = true                  # Required for EKS
  enable_dns_support   = true
}

# Private subnets — one per AZ, for EKS worker nodes
resource "aws_subnet" "private" {
  count             = 3                        # One per AZ
  vpc_id            = aws_vpc.main.id
  cidr_block        = cidrsubnet("10.0.0.0/16", 8, count.index + 100)
  availability_zone = var.availability_zones[count.index]

  tags = {
    # These tags tell the AWS Load Balancer Controller
    # to use these subnets for internal load balancers
    "kubernetes.io/role/internal-elb" = "1"
    "kubernetes.io/cluster/mlops-platform-eks" = "shared"
  }
}

# NAT Gateways — one per AZ for high availability
resource "aws_nat_gateway" "main" {
  count         = 3
  allocation_id = aws_eip.nat[count.index].id
  subnet_id     = aws_subnet.public[count.index].id
}

# VPC Flow Logs — required for compliance
resource "aws_flow_log" "main" {
  vpc_id               = aws_vpc.main.id
  traffic_type         = "ALL"              # Log all traffic (not just rejected)
  log_destination_type = "cloud-watch-logs"
}
```

---

## ☸️ EKS Module — Kubernetes Cluster

### What is EKS?

**Amazon Elastic Kubernetes Service** (EKS) is a managed Kubernetes control plane. AWS handles:
- Control plane high availability (3 API servers across 3 AZs)
- Kubernetes version upgrades
- etcd database management

You manage:
- Worker nodes (EC2 instances that run your pods)
- Networking (VPC CNI plugin)
- Add-ons (CoreDNS, metrics-server)

### Node Groups

| Node Group | Instance Type | Count | Purpose | Cost |
|-----------|---------------|-------|---------|------|
| **CPU General** | m5.xlarge (4 vCPU, 16 GB) | 3-10 | Airflow, MLflow, Prometheus, ArgoCD | $0.192/hr |
| **GPU Training** | g5.12xlarge (48 vCPU, 192 GB, 4x A10G) | 0-8 | Model training (Spot) | $5.67/hr (On-Demand) / ~$1.70/hr (Spot) |
| **GPU Inference** | g5.xlarge (4 vCPU, 16 GB, 1x A10G) | 2-20 | KServe model serving | $1.006/hr |

### OIDC & IRSA (Advanced)

**Problem:** How do Kubernetes pods get AWS permissions? You don't want to bake AWS credentials into Docker images.

**Solution: IRSA** (IAM Roles for Service Accounts)

```mermaid
sequenceDiagram
    participant Pod as K8s Pod
    participant SA as K8s Service Account
    participant OIDC as AWS OIDC Provider
    participant STS as AWS STS
    participant S3 as AWS S3

    Pod->>SA: Pod runs with service account "training-sa"
    SA->>OIDC: Present signed JWT token
    OIDC->>STS: Validate token, assume role
    STS->>Pod: Return temporary credentials (15-min)
    Pod->>S3: Access S3 bucket with assumed role
```

Each service account gets exactly the permissions it needs — nothing more:

```hcl
# Training pods can READ data lake, READ/WRITE model artifacts
resource "aws_iam_role_policy" "training_s3" {
  policy = jsonencode({
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:ListBucket"]
        Resource = ["${data_lake_bucket_arn}/*"]     # Read only
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject"]
        Resource = ["${model_bucket_arn}/*"]          # Read + Write
      }
    ]
  })
}
```

### Add-ons Explained

| Add-on | What It Does | Why Required |
|--------|-------------|--------------|
| **CoreDNS** | DNS resolution inside the cluster | Pods need to find each other by service name |
| **kube-proxy** | Network routing rules on each node | Routes traffic to the correct pod |
| **VPC CNI** | Assigns VPC IP addresses to pods | Each pod gets a real VPC IP (not overlay) |
| **EBS CSI** | Enables EBS volume mounts | MLflow and Airflow need persistent storage |

---

## 📦 S3 Module — Data Storage

### Three Buckets, Three Purposes

| Bucket | Purpose | Encryption | Versioning | Lifecycle | Access |
|--------|---------|-----------|------------|-----------|--------|
| **Data Lake** | Raw tick data + features | KMS (AES-256) | ✅ Enabled | Glacier after 90 days | Training pods (read) |
| **Model Artifacts** | Trained models, MLflow artifacts | KMS | ✅ Enabled | Never expire | Training (write), Serving (read) |
| **Audit Logs** | Every prediction + trade signal | KMS | ✅ Enabled | **7-year WORM** | Audit system (write), Compliance (read) |

### What is WORM? (Write Once Read Many)

The audit bucket uses S3 Object Lock in **Compliance mode**:

```hcl
resource "aws_s3_bucket_object_lock_configuration" "audit_logs" {
  bucket = aws_s3_bucket.audit_logs.id
  rule {
    default_retention {
      mode  = "COMPLIANCE"    # Cannot be deleted even by root account
      years = 7               # MiFID II requires 7 years
    }
  }
}
```

This means:
- Nobody (not even AWS admins) can delete prediction logs for 7 years
- Required for MiFID II (EU financial regulation) and SOX compliance
- Each prediction logged: model version, input features, output signal, timestamp

---

## 🎮 GPU Module — NVIDIA Acceleration

### GPU Instance Selection Guide

| Instance | GPUs | GPU Model | GPU Memory | Best For | Spot Available |
|----------|------|-----------|-----------|----------|---------------|
| **g5.xlarge** | 1x | A10G | 24 GB | Inference, fine-tuning | ✅ |
| **g5.2xlarge** | 1x | A10G | 24 GB | Batch inference, medium training | ✅ |
| **g5.12xlarge** | 4x | A10G | 96 GB | Distributed training (recommended) | ✅ |
| **g5.48xlarge** | 8x | A10G | 192 GB | Large model training | ✅ |
| **p3.2xlarge** | 1x | V100 | 16 GB | Research experimentation | ✅ |
| **p3.16xlarge** | 8x | V100 | 128 GB | Production training | ✅ |
| **p4d.24xlarge** | 8x | A100 | 320 GB | Foundation models, huge datasets | ❌ |

> **Our recommendation:** Use **g5.12xlarge** for training (best price/performance for Transformer models) and **g5.xlarge** for inference (cheapest GPU with A10G Tensor Cores).

### Spot vs On-Demand

```hcl
# Training node group — SPOT (can be interrupted, save ~70%)
resource "aws_eks_node_group" "gpu_training" {
  capacity_type  = "SPOT"           # 70% cheaper!
  scaling_config {
    desired_size = 0                # Scale to 0 when not training
    max_size     = 8                # Scale up to 8 for big jobs
    min_size     = 0
  }
}

# Inference node group — ON-DEMAND (must be always available)
resource "aws_eks_node_group" "gpu_inference" {
  capacity_type  = "ON_DEMAND"      # Guaranteed availability
  scaling_config {
    desired_size = 2                # Always 2 nodes for HA
    max_size     = 20               # Scale up during market hours
    min_size     = 1
  }
}
```

**Why Spot for training?** Training jobs can checkpoint and resume. If AWS reclaims a Spot instance, we restart from the last checkpoint. 70% cost savings is too significant to ignore.

**Why On-Demand for inference?** Trading signals must be served without interruption during market hours. A 2-minute Spot interruption could mean missed trades.

### Taints & Tolerations

GPU nodes are **tainted** so only GPU workloads land on them:

```hcl
taint {
  key    = "nvidia.com/gpu"
  value  = "true"
  effect = "NO_SCHEDULE"     # Pods without GPU tolerations won't be scheduled here
}
```

Without taints, Kubernetes might schedule an Airflow web UI pod on a $5.67/hr GPU node — an expensive mistake.

---

## 🚀 Provisioning Steps (Step-by-Step)

### Prerequisites

```bash
# Verify all tools are installed
aws --version          # AWS CLI v2.x
terraform --version    # Terraform >= 1.5.0
kubectl version        # kubectl matching EKS version
helm version           # Helm 3.x
```

### Step 1: Create Terraform State Backend

```bash
# Create S3 bucket for storing Terraform state
aws s3api create-bucket \
  --bucket mlops-platform-terraform-state \
  --region us-east-1

# Create DynamoDB table for state locking (prevents concurrent applies)
aws dynamodb create-table \
  --table-name mlops-platform-terraform-locks \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST
```

### Step 2: Initialize & Plan

```bash
cd infrastructure/terraform
terraform init           # Downloads AWS provider plugin
terraform plan -var-file=environments/production.tfvars -out=plan.out
```

### Step 3: Apply

```bash
terraform apply plan.out
# This takes ~15-20 minutes (EKS cluster creation is the slowest part)
```

### Step 4: Configure kubectl

```bash
aws eks update-kubeconfig \
  --name mlops-platform-eks \
  --region us-east-1

# Verify cluster access
kubectl get nodes
# NAME                           STATUS   ROLES    AGE   VERSION
# ip-10-0-100-42.ec2.internal    Ready    <none>   5m    v1.29
# ip-10-0-101-18.ec2.internal    Ready    <none>   5m    v1.29
# ip-10-0-102-93.ec2.internal    Ready    <none>   5m    v1.29
```

### Step 5: Install GPU Support

```bash
kubectl apply -f gpu/nvidia-device-plugin.yaml
kubectl apply -f gpu/time-slicing-config.yaml

# Verify GPUs are visible
kubectl get nodes -l nvidia.com/gpu.present=true -o wide
kubectl describe node <gpu-node> | grep nvidia.com/gpu
# Allocatable: nvidia.com/gpu: 4
```

---

## 💰 Cost Optimization

| Strategy | Implementation | Monthly Savings | Risk |
|----------|---------------|----------------|------|
| **Spot instances** | GPU training on Spot (70% discount) | ~$12,500 | Job interruption (mitigated by checkpointing) |
| **Scale to zero** | GPU training nodes scale to 0 when idle | ~$6,600 | Cold start (5-10 min) |
| **S3 Intelligent Tiering** | Auto-move cold tick data to cheaper storage | ~$1,600 | None (automatic) |
| **Reserved Instances** | 1-year RI for inference GPU nodes | ~$5,000 | 1-year commitment |
| **Right-sizing** | g5.xlarge (inference) vs g5.12xlarge (training) | ~$2,500 | Under-provisioning |
| **NAT Gateway optimization** | VPC endpoints for S3 (avoid NAT data transfer) | ~$800 | None |

**Estimated total monthly cost:** $15,000-25,000 (depending on training frequency and inference scale)

---

## ➡️ Next Chapter

→ [Chapter 3: Data Pipeline](03-data-pipeline.md) — Build Airflow DAGs for market data ingestion and alpha feature engineering.
