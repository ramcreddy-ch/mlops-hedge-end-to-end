#!/bin/bash
# ──────────────────────────────────────────────────────────────
# Bootstrap Script — Initial setup for the MLOps platform
# ──────────────────────────────────────────────────────────────

set -euo pipefail

echo "╔══════════════════════════════════════════════════════╗"
echo "║   Enterprise MLOps Platform — Bootstrap             ║"
echo "╚══════════════════════════════════════════════════════╝"

# ── 1. Verify Prerequisites ──────────────────────────────────
echo "[1/6] Checking prerequisites..."

command -v aws >/dev/null 2>&1 || { echo "ERROR: aws CLI not found"; exit 1; }
command -v terraform >/dev/null 2>&1 || { echo "ERROR: terraform not found"; exit 1; }
command -v kubectl >/dev/null 2>&1 || { echo "ERROR: kubectl not found"; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found"; exit 1; }
command -v helm >/dev/null 2>&1 || { echo "ERROR: helm not found"; exit 1; }

echo "  ✓ All prerequisites met"

# ── 2. Create Terraform State Backend ─────────────────────────
echo "[2/6] Creating Terraform state backend..."

aws s3api create-bucket \
  --bucket mlops-platform-terraform-state \
  --region us-east-1 2>/dev/null || echo "  State bucket already exists"

aws dynamodb create-table \
  --table-name mlops-platform-terraform-locks \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST 2>/dev/null || echo "  Lock table already exists"

echo "  ✓ Backend ready"

# ── 3. Provision Infrastructure ────────────────────────────────
echo "[3/6] Provisioning infrastructure with Terraform..."

cd infrastructure/terraform
terraform init
terraform plan -var-file=environments/production.tfvars -out=plan.out
echo "  Review the plan above, then run: terraform apply plan.out"

# ── 4. Configure kubectl ──────────────────────────────────────
echo "[4/6] Configuring kubectl..."

CLUSTER_NAME=$(terraform output -raw eks_cluster_name 2>/dev/null || echo "mlops-platform")
aws eks update-kubeconfig --name "$CLUSTER_NAME" --region us-east-1

echo "  ✓ kubectl configured for cluster: $CLUSTER_NAME"

# ── 5. Install GPU Support ───────────────────────────────────
echo "[5/6] Installing GPU support..."

cd ../..
kubectl apply -f gpu/nvidia-device-plugin.yaml
kubectl apply -f gpu/time-slicing-config.yaml

echo "  ✓ NVIDIA device plugin installed"
echo "  Waiting for GPU nodes..."
kubectl wait --for=condition=ready nodes -l nvidia.com/gpu.present=true --timeout=300s 2>/dev/null || echo "  Note: GPU nodes may take a few minutes to become ready"

# ── 6. Install Platform Components ────────────────────────────
echo "[6/6] Installing platform components..."

# Namespaces
kubectl apply -f deployment/kubernetes/base/namespace.yaml

# ArgoCD
kubectl create namespace argocd 2>/dev/null || true
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl apply -f deployment/argocd/

# Monitoring
kubectl create namespace monitoring 2>/dev/null || true
kubectl apply -f monitoring/prometheus/
kubectl apply -f monitoring/alerting/

echo ""
echo "╔══════════════════════════════════════════════════════╗"
echo "║   Bootstrap complete!                               ║"
echo "║                                                     ║"
echo "║   Next steps:                                       ║"
echo "║   1. terraform apply plan.out (if not done)         ║"
echo "║   2. Deploy model: kubectl apply -f serving/kserve/ ║"
echo "║   3. Port-forward Grafana: make monitor-port-forward║"
echo "╚══════════════════════════════════════════════════════╝"
