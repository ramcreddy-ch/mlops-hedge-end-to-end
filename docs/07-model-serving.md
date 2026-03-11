# ⚡ Chapter 7: Model Serving

> Deploy alpha signal models with KServe on EKS — sub-millisecond inference, canary rollouts, and shadow/paper-trading mode.

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | What is model serving, REST APIs for predictions, latency concepts |
| 🟡 **Intermediate** | KServe InferenceService, GPU serving, custom transformers, autoscaling |
| 🔴 **Advanced** | Canary deployments, shadow/paper-trading, Istio traffic mirroring |

---

## 🟢 Beginner: What is Model Serving?

**Model serving** is making a trained ML model available as an API so it can make predictions in real-time.

```
Client Request:                              Server Response:
{                                            {
  "symbol": "AAPL",        ──→  Model  ──→    "alpha_signal": 0.34,
  "timestamp": "14:30:00"                      "direction": "LONG",
}                                              "confidence": 0.34,
                                               "latency_ms": 1.8
                                             }
```

### Why Low Latency Matters for Trading

```
Market moves in milliseconds:

  Time 0ms:    Market data arrives
  Time 1ms:    Feature store lookup
  Time 2ms:    Model inference ← Our prediction happens here
  Time 3ms:    Trading engine receives signal
  Time 5ms:    Order sent to exchange
  Time 10ms:   Order confirmed

  If our model takes 100ms instead of 2ms:
  - The price has already moved
  - Our signal is stale
  - We lose money trading on old information
```

### Latency Targets

| Metric | Target | Measurement |
|--------|--------|-------------|
| **p50 latency** | < 2ms | Feature fetch + model inference |
| **p99 latency** | < 10ms | Worst case under load |
| **Throughput** | > 5,000 req/s | Per inference pod |
| **Cold start** | < 5s | KServe scale-from-zero |

---

## 🟡 Intermediate: KServe

### What is KServe?

**KServe** (formerly KFServing) is a Kubernetes-native platform for serving ML models. It handles:
- 🏗️ **Model loading** — Downloads model from S3 automatically
- 🔄 **Autoscaling** — Scales pods up/down based on request load
- 🎮 **GPU allocation** — Assigns GPU to inference pods
- 📊 **Monitoring** — Exposes Prometheus metrics
- 🔄 **Canary releases** — Traffic splitting between model versions

### Serving Architecture

```mermaid
graph TB
    subgraph "📥 Ingress"
        A[Trading Engine] -->|Market Tick| B[Istio Gateway]
    end

    subgraph "⚡ KServe"
        B --> C[Router]
        C -->|90%| D[🏆 Production Model v2.1]
        C -->|10%| E[🔬 Canary Model v2.2]
        C -->|Mirror| F[📊 Shadow Model v3.0]
    end

    subgraph "🔄 Processing"
        G[Transformer] -->|Pre-process| D
        D -->|Alpha Signal| H[Post-process]
        H -->|[-1, 1]| A
    end

    subgraph "📈 Monitoring"
        D -->|Latency| I[Prometheus]
        D -->|Predictions| J[OpenSearch Audit Log]
        F -->|Paper PnL| K[Shadow Monitor]
    end
```

### InferenceService Configuration

```yaml
# serving/kserve/inference-service.yaml
apiVersion: serving.kserve.io/v1beta1
kind: InferenceService
metadata:
  name: alpha-signal-predictor
  namespace: ml-serving
spec:
  predictor:
    serviceAccountName: kserve-sa    # IRSA — gets S3 read permission
    minReplicas: 3                   # Always 3 pods for HA
    maxReplicas: 20                  # Scale up during market hours
    scaleTarget: 10                  # Target 10 concurrent requests per pod
    scaleMetric: concurrency
    timeout: 30                      # 30s timeout (generous for safety)
    pytorch:
      storageUri: "s3://mlops-model-artifacts/alpha-transformer/v2.1"
      runtimeVersion: "0.9.0"
      resources:
        requests:
          cpu: "2"
          memory: "4Gi"
          nvidia.com/gpu: "1"        # One A10G GPU per pod
        limits:
          cpu: "4"
          memory: "8Gi"
          nvidia.com/gpu: "1"
    tolerations:
      - key: "nvidia.com/gpu"
        operator: "Exists"
        effect: "NoSchedule"

  # Custom pre/post-processing
  transformer:
    containers:
      - name: market-data-transformer
        image: ${ECR_REPO}/mlops-transformer:latest
        env:
          - name: FEATURE_STORE_URL
            value: "http://feast-serving.ml-serving:6566"
```

### Custom Transformer (Feature Fetching)

The transformer fetches real-time features from Feast BEFORE the model makes a prediction:

```python
class MarketDataTransformer(kserve.Model):
    """
    Pre-processing: Fetch latest features from online feature store
    Post-processing: Convert model output to trading signal format
    """

    def preprocess(self, inputs: dict) -> dict:
        """
        Input: {"symbol": "AAPL", "timestamp": "2024-03-15T14:30:00"}
        Output: {"instances": [[0.23, 0.04, 65.2, ...]]}  ← Feature vector
        """
        symbol = inputs["symbol"]
        features = self.feature_store.get_online_features(
            features=["market_features:vwap_5m", "market_features:rsi_14", ...],
            entity_rows=[{"symbol": symbol}],
        ).to_dict()

        feature_vector = np.array([features[f][0] for f in self.feature_names])
        return {"instances": feature_vector.reshape(1, 1, -1).tolist()}

    def postprocess(self, response: dict) -> dict:
        """
        Input: {"predictions": [0.34]}  ← Raw model output
        Output: {"alpha_signal": 0.34, "direction": "LONG", "confidence": 0.34}
        """
        alpha = float(response["predictions"][0])
        return {
            "alpha_signal": alpha,
            "direction": "LONG" if alpha > 0.05 else "SHORT" if alpha < -0.05 else "NEUTRAL",
            "confidence": round(abs(alpha), 4),
        }
```

---

## 🔴 Advanced: Canary & Shadow Deployments

### Canary Deployment (10% Live Traffic)

```yaml
# serving/kserve/canary-deployment.yaml
apiVersion: serving.kserve.io/v1beta1
kind: InferenceService
metadata:
  name: alpha-signal-predictor
spec:
  predictor:
    canaryTrafficPercent: 10    # New model gets 10% of real traffic
    pytorch:
      storageUri: "s3://mlops-model-artifacts/alpha-transformer/v2.2"
      resources:
        requests:
          nvidia.com/gpu: "1"
```

### Shadow / Paper Trading Mode

**Shadow mode mirrors 100% of production traffic to a new model, but discards the responses.** The shadow model's predictions are only logged for PnL comparison.

```yaml
# serving/kserve/shadow-mode.yaml
apiVersion: networking.istio.io/v1alpha3
kind: VirtualService
metadata:
  name: alpha-signal-shadow
spec:
  http:
    - route:
        - destination:
            host: alpha-signal-predictor-production
          weight: 100              # Production handles all real traffic
      mirror:
        host: alpha-signal-predictor-shadow
      mirrorPercentage:
        value: 100.0               # 100% of requests mirrored to shadow
```

### Model Promotion Lifecycle

```
┌─────────────┐      ┌─────────────┐      ┌─────────────┐      ┌─────────────┐
│   SHADOW    │      │   CANARY    │      │  PRODUCTION │      │   RETIRED   │
│ (Paper Trade)│─────→│  (10% Live) │─────→│  (100% Live)│─────→│  (Archived) │
│             │      │             │      │             │      │             │
│ Criteria:   │      │ Criteria:   │      │ Monitor:    │      │             │
│ 5-day PnL>0 │      │ 2-day Sharpe│      │ PnL circuit │      │             │
│ No errors   │      │ > production│      │ breaker     │      │             │
└─────────────┘      └─────────────┘      └─────────────┘      └─────────────┘
```

---

## ➡️ Next Chapter

→ [Chapter 8: Monitoring & Observability](08-monitoring.md) — Monitor PnL, GPU utilization, market regime drift, and latency.
