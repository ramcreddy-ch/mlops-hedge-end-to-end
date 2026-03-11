# 📐 Chapter 10: Scaling & Production Readiness

> Scale GPU workloads, handle tick-level data at scale, implement distributed training, and prepare for production trading.

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | What is autoscaling, horizontal vs vertical scaling, replicas |
| 🟡 **Intermediate** | HPA configuration, market-hours scaling, distributed GPU training |
| 🔴 **Advanced** | Multi-node DDP, Spark on K8s, performance benchmarks, production checklist |

---

## 🟢 Beginner: Scaling Concepts

### Horizontal vs Vertical Scaling

| Type | What It Means | Example | When |
|------|-------------|---------|------|
| **Vertical** | Bigger machine | g5.xlarge → g5.12xlarge | Model needs more GPU memory |
| **Horizontal** | More machines | 3 pods → 20 pods | More requests during market hours |

### Autoscaling on EKS

```
                    ┌─────────────────────────────────────────┐
                    │        Autoscaling Layers                │
                    │                                          │
                    │  HPA (Pod Level)                         │
                    │  ┌────┐ ┌────┐ ┌────┐  → ┌────┐ ┌────┐ │
                    │  │Pod1│ │Pod2│ │Pod3│    │Pod4│ │Pod5│  │
                    │  └────┘ └────┘ └────┘    └────┘ └────┘  │
                    │                                          │
                    │  Cluster Autoscaler (Node Level)         │
                    │  ┌──────┐ ┌──────┐  → ┌──────┐         │
                    │  │Node 1│ │Node 2│    │Node 3│          │
                    │  │ GPU  │ │ GPU  │    │ GPU  │          │
                    │  └──────┘ └──────┘    └──────┘          │
                    └─────────────────────────────────────────┘
```

---

## 🟡 Intermediate: HPA Configuration

### Market-Hours Autoscaling

GPU serving scales up before market open and scales down after close:

```yaml
# HPA for model serving pods
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: alpha-signal-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: alpha-signal-predictor
  minReplicas: 3                    # Always 3 for HA
  maxReplicas: 50                   # Peak during market hours
  metrics:
    - type: Pods
      pods:
        metric:
          name: inference_requests_per_second
        target:
          type: AverageValue
          averageValue: "100"
  behavior:
    scaleUp:
      stabilizationWindowSeconds: 30    # React fast during market hours
      policies:
        - type: Pods
          value: 5                      # Add 5 pods at a time
          periodSeconds: 60
    scaleDown:
      stabilizationWindowSeconds: 300   # Slow scale-down to avoid thrashing
```

### Pre-Market Scale-Up

```yaml
# CronJob: Scale up GPU pods 15 min before market open
apiVersion: batch/v1
kind: CronJob
metadata:
  name: market-open-scaler
spec:
  schedule: "15 9 * * 1-5"    # 9:15 AM ET, Mon-Fri
  jobTemplate:
    spec:
      template:
        spec:
          containers:
            - name: scaler
              image: bitnami/kubectl
              command: [kubectl, scale, deployment/alpha-signal-predictor, --replicas=20]
```

---

## 🔴 Advanced: Distributed GPU Training

### Multi-Node Setup

| Config | Nodes | GPUs per Node | Total GPUs | Samples/sec |
|--------|-------|---------------|------------|-------------|
| Single GPU | 1 | 1x A10G | 1 | ~4K |
| Single node multi-GPU | 1 | 4x A10G | 4 | ~15K |
| **Multi-node** | 4 | 4x A10G | **16** | **~55K** |

### PyTorch DDP (Distributed Data Parallel)

```python
# Each GPU processes a unique portion of the dataset
# Gradients are synchronized across all GPUs every training step

def train_distributed(config):
    dist.init_process_group(backend="nccl")    # NVIDIA GPU communication
    local_rank = int(os.environ["LOCAL_RANK"])
    torch.cuda.set_device(local_rank)

    model = AlphaTransformer(**config["model"]).cuda(local_rank)
    model = DDP(model, device_ids=[local_rank])

    # Each GPU gets unique data via DistributedSampler
    sampler = DistributedSampler(train_dataset)
    train_loader = DataLoader(
        train_dataset, batch_size=512,
        sampler=sampler, pin_memory=True,
    )

    # Mixed precision: 2x throughput on Tensor Cores
    scaler = torch.cuda.amp.GradScaler()
    for epoch in range(100):
        sampler.set_epoch(epoch)
        for batch in train_loader:
            with torch.cuda.amp.autocast():
                loss = model(batch)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
```

### Data Scaling Guide

| Data Volume | Processing Method | Infrastructure |
|-------------|------------------|---------------|
| < 10 GB | Pandas (single node) | Airflow worker |
| 10-500 GB | Dask / Modin (multi-core) | Large Airflow worker |
| > 500 GB | Spark on Kubernetes | SparkOperator on EKS |

### Performance Benchmarks

| Workload | Instance | GPUs | Throughput | Cost/Hour |
|----------|----------|------|-----------|-----------|
| **Training (Transformer)** | g5.12xlarge | 4x A10G | 15K samples/sec | $5.67 |
| **Training (Distributed)** | 4x g5.12xlarge | 16x A10G | 55K samples/sec | $22.68 |
| **Inference** | g5.xlarge | 1x A10G | 5K req/sec | $1.01 |
| **Inference (batch)** | g5.2xlarge | 1x A10G | 20K req/sec | $1.21 |

---

## ✅ Production Readiness Checklist

| Category | Check | Status |
|----------|-------|--------|
| **Reliability** | All services have resource requests and limits | ☐ |
| **Reliability** | Pod Disruption Budgets configured | ☐ |
| **Reliability** | Liveness and readiness probes on all deployments | ☐ |
| **Security** | Network policies restrict pod-to-pod traffic | ☐ |
| **Security** | Secrets rotated within 90-day window | ☐ |
| **Security** | Image scanning blocks critical CVEs | ☐ |
| **Data** | Backup/restore tested for MLflow metadata DB | ☐ |
| **Data** | Multi-region S3 replication for disaster recovery | ☐ |
| **Performance** | Load tested: sustained 10K req/s without degradation | ☐ |
| **Monitoring** | PnL circuit breaker tested and verified | ☐ |
| **Operations** | Runbook documentation for oncall scenarios | ☐ |
| **Compliance** | 7-year audit retention verified | ☐ |

---

## ➡️ Next Chapter

→ [Chapter 11: Advanced Architecture](11-advanced-architecture.md) — Feature stores, champion/challenger, and enterprise patterns from top quant firms.
