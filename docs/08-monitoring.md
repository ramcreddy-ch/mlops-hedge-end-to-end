# 📈 Chapter 8: Monitoring & Observability

> Monitor everything: model predictions, PnL, GPU utilization, market regime drift, and infrastructure health — with automated circuit breakers.

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | What is observability, Prometheus basics, Grafana dashboards |
| 🟡 **Intermediate** | Alert rules, GPU monitoring (DCGM), PnL tracking, prediction logging |
| 🔴 **Advanced** | Market regime drift detection (PSI), circuit breakers, 7-year audit compliance |

---

## 🟢 Beginner: Why Monitoring Matters for ML

### ML Models Degrade Over Time

Unlike traditional software, ML models **silently become wrong**:

| Software Bug | ML Model Decay |
|-------------|---------------|
| Crashes visibly | Silently returns bad predictions |
| Caught by tests | Passes all tests (model still runs) |
| Fixed once | Requires ongoing retraining |
| Same behavior over time | Performance degrades as data distribution shifts |

> **Real-world example:** A momentum model trained on 2023 bull market data will generate BUY signals during a 2024 bear market — losing real money while appearing to work perfectly.

### The Three Pillars of Observability

| Pillar | What | Tool | Finance Example |
|--------|------|------|----------------|
| **Metrics** | Numerical measurements over time | Prometheus + Grafana | Latency p99, GPU utilization, PnL |
| **Logs** | Detailed event records | OpenSearch (ELK) | Every prediction with full context |
| **Traces** | Request path through services | Jaeger / Istio | How long each step took for one prediction |

---

## 🟡 Monitoring Architecture

```mermaid
graph TB
    subgraph "📊 Metrics Sources"
        A[⚡ Model Pods] -->|/metrics endpoint| P[Prometheus]
        B[🎮 GPU Nodes] -->|dcgm-exporter| P
        C[🖥️ K8s Nodes] -->|node-exporter| P
        D[🌐 Istio] -->|envoy metrics| P
    end

    subgraph "📈 Dashboards"
        P --> G[Grafana]
        G --> G1[💰 Trading Signal Dashboard]
        G --> G2[🎮 GPU Utilization Dashboard]
        G --> G3[🏗️ Infrastructure Dashboard]
        G --> G4[🔬 Model Comparison Dashboard]
    end

    subgraph "🚨 Alerting"
        P --> AM[AlertManager]
        AM --> S1[🔴 PnL Circuit Breaker - CRITICAL]
        AM --> S2[🟡 Latency SLA Breach - WARNING]
        AM --> S3[🟡 GPU OOM - WARNING]
        AM --> S4[🟠 Model Drift - INFO]
    end

    subgraph "📋 Logging"
        A -->|Every prediction| F[Fluentd]
        F --> ES[OpenSearch]
        ES --> K[Kibana - Audit Trail]
    end

    subgraph "🔍 Drift Detection"
        A -->|Feature distributions| DR[Regime Monitor]
        DR -->|PSI > 0.2| AM
    end
```

---

## 🚨 Alert Rules

### 🔴 PnL Circuit Breaker (Critical)

The most important alert — automatically halts trading when losses exceed threshold:

```yaml
# When daily loss exceeds $50,000
- alert: DailyLossExceeded
  expr: |
    sum(increase(model_prediction_pnl_total{
      environment="production"
    }[24h])) < -50000
  for: 5m
  labels:
    severity: critical
  annotations:
    summary: "Daily PnL loss exceeds $50,000 — CIRCUIT BREAKER TRIGGERED"
    action: "Halt all model-driven trading signals immediately"
```

### Why $50K?

| Threshold | Rationale |
|-----------|-----------|
| **$50K daily loss** | Represents ~5% of a typical $1M model allocation |
| **15% hourly drawdown** | Captures sudden regime changes (flash crash) |
| **5-day shadow PnL > 0** | Minimum proof before any live deployment |

### 🟡 Latency Alert (Warning)

```yaml
# p99 inference latency above 10ms
- alert: HighInferenceLatency
  expr: |
    histogram_quantile(0.99,
      rate(inference_request_duration_seconds_bucket[5m])
    ) > 0.010
  for: 5m
  annotations:
    summary: "p99 latency exceeds 10ms SLA — stale signals risk"
```

### 🟡 GPU Health Alerts

```yaml
# GPU memory near full (OOM crash imminent)
- alert: GPUMemoryNearFull
  expr: DCGM_FI_DEV_FB_USED / DCGM_FI_DEV_FB_FREE > 0.90
  annotations:
    summary: "GPU memory above 90% — reduce batch size or scale up"

# GPU overheating (thermal throttling)
- alert: GPUThermalThrottle
  expr: DCGM_FI_DEV_GPU_TEMP > 85
  annotations:
    summary: "GPU temperature 85°C+ — performance degradation"
```

---

## 📊 Grafana Dashboards

### 💰 Trading Signal Dashboard

Real-time view of model performance and PnL:

| Panel | Metric | Visualization | Why |
|-------|--------|---------------|-----|
| **Cumulative PnL** | `model_prediction_pnl_total` | Time series | Is the model making money? |
| **Signal Distribution** | `model_prediction_signal` | Histogram | Are signals well-distributed or clustered? |
| **Hit Rate (1h rolling)** | Correct / Total predictions | Gauge (🟢>52%, 🟡>50%, 🔴<50%) | Directional accuracy |
| **Sharpe (24h rolling)** | Returns / Volatility | Stat panel | Risk-adjusted performance |
| **Production vs Shadow PnL** | Both models on same axis | Dual time series | Should we promote shadow? |
| **Prediction Latency** | `inference_request_duration` | p50 + p99 lines | SLA compliance |

### 🎮 GPU Utilization Dashboard

| Panel | Metric | Source | Alert Threshold |
|-------|--------|--------|-----------------|
| **GPU Utilization %** | `DCGM_FI_DEV_GPU_UTIL` | dcgm-exporter | < 30% = underutilized |
| **GPU Memory Used** | `DCGM_FI_DEV_FB_USED` | dcgm-exporter | > 90% = near OOM |
| **GPU Temperature** | `DCGM_FI_DEV_GPU_TEMP` | dcgm-exporter | > 85°C = throttling |
| **Tensor Core Activity** | `DCGM_FI_PROF_PIPE_TENSOR_ACTIVE` | dcgm-exporter | < 20% = not using mixed precision |
| **Power Usage** | `DCGM_FI_DEV_POWER_USAGE` | dcgm-exporter | Informational |

---

## 🔍 Market Regime Drift Detection

### What is Regime Drift?

**Market regimes** are distinct market behavior patterns:

| Regime | Characteristics | Model Impact |
|--------|----------------|-------------|
| **Bull market** | Rising prices, low volatility, positive momentum | Momentum models work well |
| **Bear market** | Falling prices, high volatility, negative momentum | Momentum models generate wrong signals |
| **High volatility** | Large price swings, wide spreads | Volatility models excel, trend models fail |
| **Low volatility** | Small price changes, tight spreads | Mean-reversion models work |
| **Regime transition** | Shift from one regime to another | All models temporarily degrade |

### Detecting Drift with PSI (Population Stability Index)

```python
def calculate_psi(expected, actual, bins=10):
    """
    PSI measures how much a distribution has shifted.

    PSI < 0.1  → No significant change (safe)
    PSI 0.1-0.2 → Moderate shift (monitor closely)
    PSI > 0.2  → Significant regime change (consider retraining)
    PSI > 0.25 → Major shift (trigger automatic retraining)

    Example:
    - Training data volatility: normally distributed, mean=0.15
    - Current data volatility: mean=0.35 (market crash)
    - PSI = 0.42 → RETRAIN immediately
    """
    expected_hist, bin_edges = np.histogram(expected, bins=bins)
    actual_hist, _ = np.histogram(actual, bins=bin_edges)

    # Add smoothing to avoid division by zero
    expected_pct = (expected_hist + 1) / (len(expected) + bins)
    actual_pct = (actual_hist + 1) / (len(actual) + bins)

    psi = np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct))
    return float(psi)
```

### Automated Response

| PSI Range | Action | Automation |
|-----------|--------|-----------|
| **< 0.1** | No action | Continue normal operations |
| **0.1 - 0.2** | Monitor closely | Send Slack notification to quant team |
| **0.2 - 0.25** | Consider retraining | Create Jira ticket + alert |
| **> 0.25** | Retrain immediately | Auto-trigger Kubeflow training pipeline |

---

## 📋 Audit Logging (Regulatory Compliance)

Every single model prediction is logged for regulatory compliance:

```json
{
  "timestamp": "2026-03-11T14:30:00.123Z",
  "model_name": "alpha-transformer",
  "model_version": "v2.1",
  "deployment": "production",
  "symbol": "AAPL",
  "input_features": {
    "vwap_5m": 178.23,
    "momentum_1h": 0.0042,
    "rsi_14": 62.4,
    "order_book_imbalance": 0.15
  },
  "alpha_signal": 0.34,
  "direction": "LONG",
  "confidence": 0.34,
  "inference_latency_ms": 1.8,
  "gpu_id": "GPU-abc123",
  "pod_name": "alpha-signal-predictor-prod-7f8d9-abc12",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736"
}
```

**Retention:** 7 years (MiFID II / SOX requirement)
**Storage:** S3 audit bucket with WORM (Write Once Read Many) compliance lock

---

## ➡️ Next Chapter

→ [Chapter 9: Security & Compliance](09-security.md) — Secure the platform for financial regulatory requirements.
