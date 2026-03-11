<div align="center">

# 🏦 Enterprise MLOps Platform

### Production-Grade ML Pipeline for Hedge Fund Alpha Signal Prediction

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://python.org)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.2+-EE4C2C?logo=pytorch)](https://pytorch.org)
[![Terraform](https://img.shields.io/badge/Terraform-1.5+-623CE4?logo=terraform)](https://terraform.io)
[![Kubernetes](https://img.shields.io/badge/Kubernetes-1.29-326CE5?logo=kubernetes)](https://kubernetes.io)
[![MLflow](https://img.shields.io/badge/MLflow-2.10+-0194E2?logo=mlflow)](https://mlflow.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**End-to-end MLOps pipeline** from market data ingestion → GPU-accelerated model training → low-latency serving → PnL-aware monitoring

</div>

---

## 🎯 Project Overview

This repository contains a complete, **production-grade MLOps platform** designed for a hedge fund quantitative trading system. It demonstrates how to build, deploy, and operate ML models that predict alpha signals for S&P 500 equities.

### The Scenario

> **QuantVista Capital** (fictional) deploys ML models to predict short-term directional moves in equities. The platform processes tick-level market data, engineers alpha features (VWAP, momentum, RSI, order-book imbalance), trains PyTorch Transformer models on GPU, and serves predictions at sub-millisecond latency during market hours.

### Why This Project?

| Challenge | Our Solution |
|-----------|-------------|
| Models silently degrade as markets shift | Automated drift detection (PSI) triggers retraining |
| Bad model deployment = real money lost | Shadow → Canary → Production promotion pipeline |
| GPU costs explode without management | Spot instances (70% savings) + time-slicing + scale-to-zero |
| Regulatory compliance (MiFID II / SOX) | 7-year WORM audit logs + full prediction traceability |
| Reproducibility across experiments | DVC dataset versioning + MLflow experiment tracking |

---

## 🏛️ Architecture

```mermaid
graph TB
    subgraph "📊 Data Layer"
        A[Exchange APIs] -->|Tick Data| B[Apache Airflow]
        B -->|Clean & Store| C[S3 Data Lake]
        C -->|Version| D[DVC]
    end

    subgraph "🧮 Feature Layer"
        C --> E[Feast Feature Store]
    end

    subgraph "🧠 Training Layer"
        E --> F[Kubeflow Pipeline]
        F --> G[GPU Training - EKS]
        G --> H[MLflow Registry]
    end

    subgraph "🚀 Deployment"
        H --> I[GitHub Actions CI/CD]
        I --> J[ArgoCD GitOps]
        J --> K[KServe on EKS]
    end

    subgraph "📈 Monitoring"
        K --> L[Prometheus + Grafana]
        L --> M[PnL Circuit Breaker]
    end
```

---

## 🛠️ Technology Stack

| Category | Technologies |
|----------|-------------|
| **ML Frameworks** | PyTorch (Transformer), TensorFlow, Scikit-learn, XGBoost |
| **Data Pipeline** | Apache Airflow, Pandas, Feast Feature Store |
| **Experiment Tracking** | MLflow, DVC |
| **Infrastructure** | AWS (EKS, S3, ECR), Terraform (6 modules) |
| **GPU** | NVIDIA A10G/V100, CUDA 12.2, device plugin, time-slicing, DCGM |
| **Model Serving** | KServe, Istio (canary + shadow mode) |
| **CI/CD** | GitHub Actions (3 workflows: test, build, deploy) |
| **GitOps** | ArgoCD, Kustomize (staging + production overlays) |
| **Monitoring** | Prometheus, Grafana, OpenSearch, custom drift detection |
| **Security** | IAM (IRSA), OPA Gatekeeper, Trivy, MiFID II compliance |

---

## 📁 Project Structure

```
enterprise-mlops-platform/
├── 📚 docs/                          # 13 comprehensive documentation chapters
│   ├── 01-architecture.md            # System architecture & data flow
│   ├── 02-infrastructure.md          # Terraform AWS setup (VPC, EKS, S3, GPU)
│   ├── 03-data-pipeline.md           # Airflow DAGs, feature engineering, DVC
│   ├── 04-model-training.md          # PyTorch Transformer, MLflow, financial metrics
│   ├── 05-cicd-pipeline.md           # GitHub Actions workflows
│   ├── 06-gitops-deployment.md       # ArgoCD, Kustomize overlays
│   ├── 07-model-serving.md           # KServe, canary, shadow/paper-trading
│   ├── 08-monitoring.md              # Prometheus, Grafana, drift detection
│   ├── 09-security.md               # IAM, MiFID II/SOX compliance
│   ├── 10-scaling.md                # HPA, distributed training, benchmarks
│   ├── 11-advanced-architecture.md   # Feature stores, ensembles, multi-strategy
│   ├── 12-hedge-fund-walkthrough.md  # Complete day-by-day scenario
│   └── 13-gpu-management-eks.md      # NVIDIA GPU deep dive
│
├── 🏗️ infrastructure/
│   ├── terraform/                    # IaC for complete AWS environment
│   │   ├── modules/vpc/             # Multi-AZ networking
│   │   ├── modules/eks/             # Kubernetes cluster
│   │   ├── modules/s3/              # Data lake, models, audit logs
│   │   ├── modules/ecr/             # Container registry
│   │   ├── modules/iam/             # Least-privilege roles (IRSA)
│   │   ├── modules/gpu/             # GPU node groups (Spot + On-Demand)
│   │   └── environments/            # Production tfvars
│   └── scripts/                     # Bootstrap & setup scripts
│
├── 📊 data-pipeline/
│   └── dags/                        # Airflow DAGs
│       ├── market_data_ingestion_dag.py    # Tick data ingestion (15-min)
│       └── alpha_feature_engineering_dag.py # VWAP, RSI, momentum, OBI
│
├── 🧠 training/
│   ├── src/train_pytorch.py         # AlphaTransformer + DDP + MLflow
│   ├── configs/hyperparams.yaml     # Model hyperparameters
│   ├── Dockerfile                   # CPU training image
│   ├── Dockerfile.gpu               # CUDA 12.2 GPU image
│   └── requirements.txt             # Python dependencies
│
├── ⚡ serving/
│   ├── src/transformer.py           # KServe custom transformer (Feast)
│   └── kserve/                      # Inference manifests
│       ├── inference-service.yaml   # Production serving
│       ├── canary-deployment.yaml   # 10% traffic canary
│       └── shadow-mode.yaml         # Paper trading (Istio mirror)
│
├── 🚀 deployment/
│   ├── kubernetes/
│   │   ├── base/                    # Shared K8s manifests
│   │   └── overlays/
│   │       ├── staging/             # Paper trading config
│   │       └── production/          # Live trading config
│   └── argocd/                      # GitOps application + project
│
├── ⚙️ .github/workflows/
│   ├── ci-test.yaml                 # Lint + unit tests + alpha validation
│   ├── build-push.yaml              # Docker build → ECR + Trivy scan
│   └── deploy-model.yaml           # Financial validation gate + deploy
│
├── 🎮 gpu/
│   ├── nvidia-device-plugin.yaml    # NVIDIA DaemonSet
│   ├── time-slicing-config.yaml     # 4 virtual GPUs per physical GPU
│   └── dcgm-exporter.yaml          # GPU metrics → Prometheus
│
├── 📈 monitoring/
│   ├── prometheus/service-monitor.yaml
│   ├── alerting/alert-rules.yaml    # PnL circuit breaker, GPU health
│   └── drift-detection/             # Market regime drift (PSI)
│
├── ✅ tests/
│   ├── test_preprocess.py           # Data quality tests
│   ├── test_alpha_factors.py        # Feature calculation validation
│   └── test_model.py               # Model shape, gradients, financial metrics
│
├── Makefile                         # Development shortcuts
├── README.md                        # This file
├── LICENSE                          # MIT License
└── .gitignore                       # Python, ML, Terraform, Docker
```

---

## 🚀 Quick Start

### Prerequisites

```bash
aws --version        # AWS CLI v2.x
terraform --version  # >= 1.5.0
kubectl version      # >= 1.29
helm version         # >= 3.x
docker --version     # >= 24.x
python --version     # >= 3.10
```

### 1. Clone & Setup

```bash
git clone https://github.com/ramcreddy-ch/enterprise-mlops-platform.git
cd enterprise-mlops-platform
```

### 2. Provision Infrastructure

```bash
cd infrastructure/terraform
terraform init
terraform plan -var-file=environments/production.tfvars -out=plan.out
terraform apply plan.out
```

### 3. Install GPU Support

```bash
kubectl apply -f gpu/nvidia-device-plugin.yaml
kubectl apply -f gpu/time-slicing-config.yaml
```

### 4. Deploy Platform

```bash
kubectl apply -f deployment/argocd/
kubectl apply -f monitoring/prometheus/
kubectl apply -f monitoring/alerting/
```

### 5. Train a Model

```bash
torchrun --nproc_per_node=4 \
  training/src/train_pytorch.py \
  --config configs/hyperparams.yaml
```

### 6. Serve the Model

```bash
kubectl apply -f serving/kserve/inference-service.yaml
```

---

## 📚 Documentation

Start here → [Chapter 1: System Architecture](docs/01-architecture.md)

Each chapter progresses from **beginner basics** through **intermediate concepts** to **advanced production patterns**:

| # | Chapter | Focus |
|---|---------|-------|
| 1 | [Architecture](docs/01-architecture.md) | System design, data flow, security layers |
| 2 | [Infrastructure](docs/02-infrastructure.md) | Terraform, VPC, EKS, IRSA, GPU nodes |
| 3 | [Data Pipeline](docs/03-data-pipeline.md) | Airflow, feature engineering, DVC, Feast |
| 4 | [Model Training](docs/04-model-training.md) | PyTorch Transformer, DDP, financial metrics |
| 5 | [CI/CD](docs/05-cicd-pipeline.md) | GitHub Actions, Trivy, deployment automation |
| 6 | [GitOps](docs/06-gitops-deployment.md) | ArgoCD, Kustomize, environment management |
| 7 | [Model Serving](docs/07-model-serving.md) | KServe, canary, shadow/paper-trading |
| 8 | [Monitoring](docs/08-monitoring.md) | Prometheus, Grafana, drift detection, circuit breaker |
| 9 | [Security](docs/09-security.md) | IAM, MiFID II, SOX, OPA, network policies |
| 10 | [Scaling](docs/10-scaling.md) | HPA, distributed training, production checklist |
| 11 | [Advanced](docs/11-advanced-architecture.md) | Feature stores, ensembles, multi-strategy |
| 12 | [Walkthrough](docs/12-hedge-fund-walkthrough.md) | Day-by-day hedge fund scenario |
| 13 | [GPU Management](docs/13-gpu-management-eks.md) | NVIDIA, CUDA, time-slicing, DCGM |

---

## 🤝 Contributing

Contributions welcome! Please read each documentation chapter for context before submitting PRs.

## 📄 License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
