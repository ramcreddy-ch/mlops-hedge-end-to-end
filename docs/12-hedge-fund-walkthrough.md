# 🏦 Chapter 12: Hedge Fund Walkthrough

> Step-by-step walkthrough of running an alpha signal from raw market data to live trading — the complete journey through the platform.

---

## 🎯 Scenario

**Fund:** QuantVista Capital Management (fictional)
**Strategy:** Short-term directional alpha on S&P 500 equities
**Capital deployed:** $10M allocated to the ML-driven strategy
**Target:** Sharpe ratio > 2.0, max drawdown < 10%

---

## 📅 Day-by-Day Walkthrough

### Day 1 (Monday): Data Ingestion & Feature Engineering

```
9:15 AM  → Airflow scales up worker pods (pre-market prep)
9:30 AM  → Market opens — DAG 1 begins ingesting tick data every 15 min
           Exchange API → Raw ticks → Validate → OHLCV → S3 Parquet
           Processing: ~2K ticks/sec per symbol, 500 symbols
4:00 PM  → Market closes — DAG 1 final run
5:00 PM  → DAG 2: Feature Engineering begins
           Load day's OHLCV → Compute 10 alpha features per symbol
           VWAP, momentum, RSI, OBI, volatility, spread, MACD, Bollinger
           Write to S3 feature store + materialize to Feast online store
6:00 PM  → DVC tracks new dataset version
           `dvc add` → `git commit -m "data: 2026-03-09 features (v312)"`
```

### Day 2-3: Quant Research & Model Training

```
Quant researcher (Jupyter on EKS):
1. Explore features:
   - Load training data: 2 years × 500 symbols × 10 features
   - Visualize feature distributions, check for seasonality
   - Run correlation analysis between features and future returns

2. Experiment with model variants:
   Experiment 1: Transformer (d=128, L=4, h=8) → Sharpe 1.65
   Experiment 2: Transformer (d=256, L=6, h=8) → Sharpe 1.82 ✅
   Experiment 3: LSTM (hidden=256, layers=2)    → Sharpe 1.41
   Experiment 4: XGBoost (baseline)             → Sharpe 1.28

   All experiments tracked in MLflow:
   - Hyperparameters, training curves, GPU utilization
   - Financial metrics: Sharpe, IC, hit rate, drawdown

3. Select best model:
   Experiment 2 wins → Register as "alpha-transformer v2.2"
```

```python
# Training launch command
torchrun --nproc_per_node=4 \
  training/src/train_pytorch.py \
  --config configs/hyperparams.yaml \
  --distributed

# MLflow records:
# Sharpe: 1.82, IC: 0.062, Hit Rate: 54.1%, Max Drawdown: 8.3%
```

### Day 4: CI/CD & Shadow Deployment

```
10:00 AM → Researcher submits PR with model code changes
           GitHub Actions trigger:
           ✅ lint-and-format (flake8, black, isort)
           ✅ unit-tests (pytest, 47/47 pass)
           ✅ alpha-factor-validation (9/9 pass)

11:00 AM → PR merged to main
           GitHub Actions build-push:
           ✅ Build CPU Docker image → ECR
           ✅ Build GPU Docker image → ECR
           ✅ Trivy scan → 0 critical, 2 low CVEs

2:00 PM  → Platform engineer triggers deploy-model workflow:
           Mode: shadow (paper trading)
           Financial validation gate:
           ✅ Sharpe 1.82 > 1.5 minimum
           ✅ Max Drawdown 8.3% < 15% limit
           ✅ IC 0.062 > 0.05 minimum

           ArgoCD deploys to shadow mode:
           - KServe InferenceService with Istio traffic mirroring
           - 100% of production traffic mirrored, responses discarded
           - Shadow predictions logged to separate monitoring
```

### Day 5-9: Paper Trading Validation (5 Business Days)

```
Shadow model receives mirrored production traffic:
- Processes ~50K predictions per day
- Paper PnL tracked against actual market movements

Paper Trading Results:
  Day 5:  +$3,200  (shadow) vs +$2,800  (production)  ✅
  Day 6:  -$1,100  (shadow) vs -$1,500  (production)  ✅
  Day 7:  +$5,400  (shadow) vs +$4,100  (production)  ✅
  Day 8:  +$2,100  (shadow) vs +$1,800  (production)  ✅
  Day 9:  +$1,600  (shadow) vs +$900   (production)   ✅

  5-Day Summary:
  Shadow  PnL: +$11,200  Sharpe: 2.1
  Prod    PnL: +$8,100   Sharpe: 1.7
  Shadow outperforms by 38% → PROMOTE ✅
```

### Day 10: Canary Deployment (10% Live Traffic)

```
Platform engineer promotes model:
1. Trigger deploy-model workflow → mode: canary
2. Production approval required (CTO + quant lead sign off)
3. ArgoCD applies canary config: 10% traffic to new model

Canary monitoring (2 business days):
  Hour 1:  Canary latency p99: 2.1ms ✅ (SLA: <10ms)
  Hour 4:  Canary PnL: +$420 vs Production: +$3,200 (proportional ✅)
  Day 1:   Canary Sharpe: 2.0 vs Production: 1.7  ✅
  Day 2:   No circuit breaker triggered ✅
```

### Day 12: Full Production Rollout

```
All canary checks pass → Full promotion:
1. ArgoCD updates production overlay: 100% traffic to v2.2
2. Old model archived (kept for 30 days in case of rollback)
3. Monitoring continues:
   - PnL circuit breaker active ($50K daily limit)
   - Drift detection monitoring feature distributions
   - Shadow slot now free for next challenger model

Production dashboard shows:
  Alpha signal model: v2.2
  Daily PnL: +$4,200 average
  Sharpe (30-day rolling): 2.1
  Hit rate: 54.2%
  p99 latency: 1.9ms
  GPU utilization: 72%
```

---

## 🔄 Ongoing Operations

### Weekly Tasks

| Task | Automation | Owner |
|------|-----------|-------|
| Retrain model on latest week's data | Kubeflow schedule or manual | Quant researcher |
| Review drift detection alerts | Automated PSI monitoring | Quant team |
| GPU cost review | Spot savings report | Platform team |
| Capacity planning | HPA metrics review | Platform team |

### Monthly Tasks

| Task | Process |
|------|---------|
| Strategy review | Compare realized vs backtested Sharpe |
| Capital reallocation | Adjust allocation based on strategy performance |
| Compliance audit | Review 1-month prediction logs |
| Infrastructure cost report | Review GPU spend, optimize underutilized resources |

---

## ➡️ Next Chapter

→ [Chapter 13: GPU Management on EKS](13-gpu-management-eks.md) — Deep dive into GPU provisioning, time-slicing, monitoring, and cost optimization.
