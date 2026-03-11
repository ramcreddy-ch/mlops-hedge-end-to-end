# 🏗️ Chapter 1: System Architecture

> Complete architecture overview of the hedge fund MLOps platform — from market data ingestion to GPU-accelerated alpha signal prediction.

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | What is MLOps, why hedge funds need it, key components |
| 🟡 **Intermediate** | Data flow, component interactions, deployment strategies |
| 🔴 **Advanced** | Multi-region failover, latency optimization, regulatory architecture |

---

## 🎯 What is MLOps?

**MLOps** (Machine Learning Operations) is the practice of applying DevOps principles to Machine Learning systems. It bridges the gap between data science experimentation and production deployment.

### Why Hedge Funds Need MLOps

Traditional software delivers **deterministic** output — the same input always produces the same result. ML models are **probabilistic** — they degrade over time as market conditions change. This creates unique operational challenges:

| Challenge | Without MLOps | With MLOps |
|-----------|--------------|------------|
| **Model decay** | Models silently lose accuracy | Automated drift detection triggers retraining |
| **Reproducibility** | "It worked on my laptop" | DVC + MLflow ensure exact reproduction |
| **Deployment risk** | Big-bang deployments, unknown risk | Shadow → Canary → Production rollout |
| **Audit trail** | No record of why a model was deployed | Every change is a git commit |
| **GPU costs** | Idle $32/hr GPU nodes 24/7 | Auto-scale to zero when not training |

### Real-World Context

> At a typical quant hedge fund, a single bad model deployment can lose **$5M+ in minutes**. This platform implements multiple safety layers: paper trading validation, canary deployments with 10% traffic, PnL circuit breakers, and automated rollback.

---

## 🔍 Platform Overview

Our platform processes **market microstructure data** (tick-level trades and quotes) to predict short-term directional moves for S&P 500 stocks, generating **alpha signals** that the trading desk converts into trade orders.

### What is an Alpha Signal?

An **alpha signal** is a numerical prediction (typically between -1 and +1) indicating the expected direction and magnitude of a stock's near-term price movement:

```
Alpha Signal = +0.7 → Strong BUY signal (model predicts price increase)
Alpha Signal = -0.3 → Moderate SELL signal (model predicts price decrease)
Alpha Signal =  0.0 → No signal (model has no directional conviction)
```

The trading engine receives these signals and converts them into actual trade orders, adjusting position sizes based on signal strength.

---

## 🏛️ High-Level Architecture

```mermaid
graph TB
    subgraph "📊 Data Layer"
        A[Exchange APIs / FIX Protocol] -->|Tick Data| B[Apache Airflow]
        B -->|Ingest & Clean| C[S3 Data Lake]
        C -->|Version Control| D[DVC]
    end

    subgraph "🧮 Feature Engineering Layer"
        C -->|Raw Ticks| E[Feast Feature Store]
        E -->|VWAP, Momentum, OBI| F[Feature Registry]
    end

    subgraph "🧠 Training Layer"
        F -->|Training Features| G[Kubeflow Pipeline]
        G -->|TF / PyTorch| H[GPU Training on EKS]
        H -->|Metrics| I[MLflow Tracking]
        I -->|Champion Model| J[MLflow Model Registry]
    end

    subgraph "🚀 CI/CD & Deployment Layer"
        J -->|Model Artifact| K[GitHub Actions]
        K -->|Docker Image| L[Amazon ECR]
        L -->|GitOps| M[ArgoCD]
        M -->|Deploy| N[EKS Cluster]
    end

    subgraph "⚡ Serving Layer"
        N -->|KServe| O[Inference Service]
        O -->|Alpha Signals| P[Trading Engine]
        O -->|Shadow Mode| Q[Paper Trading]
    end

    subgraph "📈 Monitoring Layer"
        O -->|Metrics| R[Prometheus]
        R -->|Dashboards| S[Grafana]
        O -->|Logs| T[ELK / OpenSearch]
        O -->|Drift| U[Regime Monitor]
        S -->|PnL Alert| V[Circuit Breaker]
    end
```

### Architecture Layers Explained

| Layer | What It Does | Key Technologies | Why This Choice |
|-------|-------------|-----------------|-----------------|
| **Data** | Ingests tick-level market data from exchanges | Airflow, S3, DVC | Airflow handles complex DAGs; S3 is cheapest for petabyte-scale storage; DVC links datasets to git commits |
| **Feature** | Computes financial indicators from raw ticks | Feast, Pandas | Feast prevents train/serve skew; Pandas is the standard for financial time-series |
| **Training** | Trains and evaluates alpha signal models | Kubeflow, PyTorch, MLflow | Kubeflow orchestrates multi-step pipelines; PyTorch for custom architectures; MLflow for experiment comparison |
| **CI/CD** | Automates testing, building, and releasing | GitHub Actions, ECR | GitHub Actions integrates with repo; ECR is native to AWS EKS |
| **Serving** | Serves model predictions at low latency | KServe, Istio | KServe handles GPU inference natively; Istio enables traffic splitting for canary/shadow |
| **Monitoring** | Tracks model performance and system health | Prometheus, Grafana, OpenSearch | Prometheus is the K8s monitoring standard; OpenSearch provides 7-year log retention for compliance |

---

## 🔄 Data Flow: End-to-End

This sequence diagram shows exactly how data flows through the system from raw market data to a live trading signal:

```mermaid
sequenceDiagram
    participant EX as 🏦 Exchange
    participant AF as ⚙️ Airflow
    participant S3 as 📦 S3 Data Lake
    participant DVC as 🔖 DVC
    participant FS as 🗄️ Feature Store
    participant KF as 🔬 Kubeflow
    participant GPU as 🎮 GPU (EKS)
    participant ML as 📊 MLflow
    participant GH as 🔧 GitHub Actions
    participant ECR as 📦 ECR
    participant AG as 🔄 ArgoCD
    participant KS as ⚡ KServe
    participant TE as 💰 Trading Engine
    participant PM as 📈 PnL Monitor

    Note over EX,PM: 📊 Phase 1: Data Collection (Every 15 min during market hours)
    EX->>AF: Tick-level market data (FIX/WebSocket)
    AF->>AF: Validate schema, check for gaps
    AF->>S3: Store raw ticks (Parquet, partitioned by date/symbol)
    AF->>DVC: Track dataset version in git

    Note over EX,PM: 🧮 Phase 2: Feature Engineering (Daily after market close)
    S3->>AF: Load day's OHLCV data
    AF->>AF: Compute VWAP, Momentum, RSI, OBI, Volatility
    AF->>FS: Write features to offline + online store

    Note over EX,PM: 🧠 Phase 3: Model Training (Weekly or on-demand)
    FS->>KF: Fetch historical features (point-in-time correct)
    KF->>GPU: Launch distributed training (4x A10G GPUs)
    GPU->>ML: Log metrics: Sharpe=1.8, IC=0.06, HitRate=54%
    ML->>ML: Register as "alpha-transformer v2.2"

    Note over EX,PM: 🚀 Phase 4: Deployment (Triggered by model registration)
    ML->>GH: Trigger CI/CD pipeline
    GH->>GH: Run unit tests + financial validation gate
    GH->>ECR: Build & push GPU Docker image
    GH->>AG: Update Kustomize image tag
    AG->>KS: Deploy to EKS (shadow mode first)

    Note over EX,PM: ⚡ Phase 5: Live Inference (Real-time during market hours)
    EX->>KS: Market tick arrives
    KS->>FS: Fetch latest features from online store
    KS->>KS: Model predicts alpha signal
    KS->>TE: Return signal: {alpha: 0.34, direction: LONG}

    Note over EX,PM: 📈 Phase 6: Monitoring (Continuous)
    TE->>PM: Report trade PnL
    PM-->>KS: Circuit breaker if daily loss > $50K
```

---

## 🏗️ Component Deep Dive

### 1. Infrastructure Layer (AWS + Terraform)

Everything runs on AWS, provisioned as Infrastructure-as-Code using Terraform:

| Component | AWS Service | Spec | Purpose |
|-----------|-------------|------|---------|
| **Networking** | VPC with 3 AZs | 10.0.0.0/16 CIDR | Multi-AZ for high availability |
| **Compute (CPU)** | EKS + m5.xlarge | 3-10 nodes | Airflow, MLflow, Prometheus, ArgoCD |
| **Compute (GPU)** | EKS + g5.12xlarge | 0-8 nodes (auto) | Model training (4x NVIDIA A10G per node) |
| **Inference GPU** | EKS + g5.xlarge | 2-20 nodes | Low-latency model serving (1x A10G) |
| **Object Storage** | S3 (3 buckets) | Petabyte-scale | Data lake, model artifacts, audit logs |
| **Container Registry** | ECR | 3 repos | Training images, serving images, transformer |
| **Identity** | IAM + IRSA | Pod-level | Fine-grained permissions per workload |

> **Why EKS over SageMaker?** EKS gives us full control over the GPU scheduler, networking, and deployment strategy. SageMaker abstracts too much for a trading system where sub-millisecond latency matters and we need custom serving logic (feature fetching from Feast during inference).

### 2. Data Layer

```
📦 S3 Data Lake Structure
├── raw/                          ← Raw tick data from exchanges
│   └── year=2024/month=03/day=15/symbol=AAPL/
│       └── ticks_20240315_0930.parquet
├── features/                     ← Computed alpha features
│   └── year=2024/month=03/day=15/
│       └── alpha_features.parquet
├── models/                       ← Trained model artifacts
│   └── alpha-transformer/v2.2/
│       ├── model.pt
│       ├── config.yaml
│       └── metrics.json
└── audit/                        ← Prediction logs (7-year retention)
    └── 2024/03/15/
        └── predictions_20240315.jsonl
```

**Why Parquet?**
- Columnar format → 10x faster reads for analytical queries vs CSV
- Built-in compression → 80% smaller than CSV
- Schema enforcement → prevents silent data corruption

### 3. Training Layer

We support three model frameworks, used for different purposes:

| Framework | Model Architecture | Use Case | Training Time |
|-----------|-------------------|----------|---------------|
| **Scikit-learn / XGBoost** | Gradient Boosted Trees | Feature importance analysis, fast baseline | Minutes |
| **TensorFlow** | LSTM / Temporal CNN | Sequential pattern recognition in time-series | Hours (GPU) |
| **PyTorch** | Transformer (self-attention) | Multi-asset cross-sectional alpha prediction | Hours (multi-GPU) |

**Why all three?** In quantitative research, you never know which model architecture will work best for a given signal. The baseline (XGBoost) establishes a benchmark. If deep learning doesn't beat it, the signal probably doesn't exist.

#### Financial Evaluation Metrics

Standard ML metrics (MSE, R²) are **nearly useless** for trading models. We evaluate using financial metrics:

| Metric | What It Measures | Minimum Threshold | Why It Matters |
|--------|-----------------|-------------------|----------------|
| **Sharpe Ratio** | Risk-adjusted return per unit volatility | > 1.5 | A model making money with high volatility is dangerous |
| **Sortino Ratio** | Like Sharpe but only penalizes downside risk | > 2.0 | We care more about losses than gains |
| **Maximum Drawdown** | Largest peak-to-trough loss | < 15% | Capital preservation is paramount |
| **Information Coefficient (IC)** | Rank correlation of predicted vs actual returns | > 0.05 | Consistency of signal across assets |
| **Hit Rate** | % of correct directional predictions | > 52% | Even 52% is profitable with good risk management |
| **Profit Factor** | Gross profit / gross loss | > 1.3 | Must generate more than $1.30 for every $1 lost |

### 4. Serving Layer

The serving layer uses a **three-tier deployment strategy** to minimize risk:

```
            ┌─────────────────────────────────────────────────────────┐
            │                  Load Balancer (Istio)                   │
            └──────────┬────────────────┬──────────────┬──────────────┘
                       │                │              │
              ┌────────▼──────┐ ┌───────▼──────┐ ┌────▼──────────┐
              │  PRODUCTION   │ │   CANARY     │ │    SHADOW     │
              │  Model v2.1   │ │  Model v2.2  │ │   Model v3.0  │
              │               │ │              │ │               │
              │  90% traffic  │ │ 10% traffic  │ │  0% (mirror)  │
              │  Live signals │ │ Live signals │ │  Paper trade  │
              │               │ │              │ │               │
              │  Status:      │ │  Status:     │ │  Status:      │
              │  ✅ Champion  │ │ 🔬 Testing   │ │  📊 Eval      │
              └───────────────┘ └──────────────┘ └───────────────┘
```

**How a model gets promoted:**

1. **Shadow (paper trading)** — Receives mirrored traffic, predictions are logged but not used. Must show positive paper PnL for 5 consecutive days.
2. **Canary (10% live)** — Receives 10% of real trading signals. Monitored for 2 days. Sharpe must exceed production model.
3. **Production (100% live)** — Full production traffic. Continues to be monitored. PnL circuit breaker automatically halts if daily loss exceeds $50K.

### 5. Monitoring Architecture

```mermaid
graph TB
    subgraph "📊 Metrics Collection"
        A[Model Pods] -->|/metrics endpoint| B[Prometheus]
        C[GPU Nodes] -->|dcgm-exporter| B
        D[K8s Nodes] -->|node-exporter| B
        E[Istio] -->|envoy metrics| B
    end

    subgraph "📈 Visualization"
        B --> F[Grafana]
        F --> G[Trading Signal Dashboard]
        F --> H[GPU Utilization Dashboard]
        F --> I[Infrastructure Dashboard]
        F --> J[Model Comparison Dashboard]
    end

    subgraph "🚨 Alerting Pipeline"
        B --> K[AlertManager]
        K --> L[🔴 PnL Circuit Breaker]
        K --> M[🟡 Latency SLA Breach]
        K --> N[🟡 GPU OOM / Throttle]
        K --> O[🟠 Model Drift Alert]
    end

    subgraph "📋 Audit Logging"
        A -->|Every prediction| P[Fluentd / Fluent Bit]
        P --> Q[OpenSearch]
        Q --> R[Kibana / Audit Trail]
    end

    subgraph "🔍 Drift Detection"
        A -->|Feature distributions| S[Regime Monitor]
        S -->|PSI > 0.2| K
    end
```

---

## 🌍 Deployment Environments

| Environment | Purpose | Data | Capital | Promotion |
|-------------|---------|------|---------|-----------|
| **🟢 Development** | Local testing, unit tests | Synthetic / sample data | None | PR merge |
| **🟡 Staging** | Paper trading on live data | Real-time market data | No real capital | Auto on merge to main |
| **🔴 Production** | Live trading with real capital | Real-time market data | Real capital | Manual approval + financial validation |

**Promotion flow:**

```
Dev → [PR Merge] → Staging (Shadow) → [5-day Paper PnL] → Canary (10%) → [2-day Live] → Production (100%)
```

---

## 🔒 Security Architecture

```
  ┌──────────────────────────────────────────────────────────────────┐
  │                      Security Boundary                           │
  │                                                                  │
  │  ┌──────────────┐  ┌──────────────┐  ┌───────────────────────┐ │
  │  │   AWS IAM     │  │  K8s RBAC    │  │  OPA / Gatekeeper    │ │
  │  │   (IRSA)      │  │  Namespaces  │  │  Policy Enforcement  │ │
  │  │               │  │              │  │                       │ │
  │  │  Per-pod      │  │  Per-team    │  │  No root pods        │ │
  │  │  credentials  │  │  isolation   │  │  No privileged mode  │ │
  │  └──────────────┘  └──────────────┘  └───────────────────────┘ │
  │                                                                  │
  │  ┌──────────────┐  ┌──────────────┐  ┌───────────────────────┐ │
  │  │  Secrets Mgr  │  │  Trivy       │  │  Audit Logging       │ │
  │  │  (Rotation)   │  │  (CVE Scan)  │  │  (MiFID II / SOX)    │ │
  │  │               │  │              │  │                       │ │
  │  │  API keys     │  │  Every image │  │  7-year retention    │ │
  │  │  DB creds     │  │  on every    │  │  Every prediction    │ │
  │  │  90-day rotate│  │  push        │  │  logged              │ │
  │  └──────────────┘  └──────────────┘  └───────────────────────┘ │
  │                                                                  │
  │  ┌──────────────┐  ┌──────────────┐  ┌───────────────────────┐ │
  │  │  VPC Private  │  │  mTLS        │  │  Network Policies    │ │
  │  │  Subnets      │  │  (Istio)     │  │  (Pod Isolation)     │ │
  │  └──────────────┘  └──────────────┘  └───────────────────────┘ │
  └──────────────────────────────────────────────────────────────────┘
```

---

## 🧪 Advanced: Multi-Region Architecture

For production hedge funds that trade across multiple exchanges (US + EU + Asia):

```mermaid
graph TB
    subgraph "🇺🇸 US-East-1 (Primary)"
        A[NYSE/NASDAQ Feed] --> B[Data Pipeline]
        B --> C[EKS Cluster]
        C --> D[KServe Serving]
    end

    subgraph "🇪🇺 EU-West-1 (Secondary)"
        E[LSE/Euronext Feed] --> F[Data Pipeline]
        F --> G[EKS Cluster]
        G --> H[KServe Serving]
    end

    subgraph "🌐 Global"
        I[S3 Cross-Region Replication]
        J[Route53 Latency-Based Routing]
        K[Global MLflow Registry]
    end

    D <-->|Model Sync| K
    H <-->|Model Sync| K
    C -->|Replicate| I
    G -->|Replicate| I
```

---

## 📚 Key Concepts Glossary

| Term | Definition |
|------|-----------|
| **Alpha** | Excess return above a benchmark. Positive alpha means outperforming the market. |
| **Tick data** | Trade-by-trade market data (price, volume, bid, ask at every transaction) |
| **VWAP** | Volume-Weighted Average Price — the average price weighted by trading volume |
| **OBI** | Order-Book Imbalance — ratio of buy vs sell pressure (predicts short-term price pressure) |
| **Sharpe Ratio** | Return divided by volatility. Sharpe > 1 is good, > 2 is excellent |
| **IC** | Information Coefficient — correlation between predicted and realized returns |
| **Circuit Breaker** | Auto-halt mechanism that shuts down trading when losses exceed a threshold |
| **IRSA** | IAM Roles for Service Accounts — gives Kubernetes pods fine-grained AWS permissions |
| **KServe** | Kubernetes-native model serving framework that handles autoscaling and GPU inference |
| **DVC** | Data Version Control — tracks large datasets alongside git commits |

---

## ➡️ Next Chapter

→ [Chapter 2: Infrastructure Setup](02-infrastructure.md) — Provision the entire AWS infrastructure using Terraform modules.
