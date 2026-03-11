# 🎮 Chapter 13: GPU Management on EKS

> Deep dive into GPU provisioning, NVIDIA device plugin, time-slicing, CUDA optimization, monitoring, and cost strategies for ML workloads on Kubernetes.

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | What is a GPU, CPU vs GPU, why ML needs GPUs, NVIDIA basics |
| 🟡 **Intermediate** | EKS GPU nodes, device plugin, CUDA Docker images, resource allocation |
| 🔴 **Advanced** | Time-slicing, MIG, multi-GPU DDP, DCGM monitoring, cost optimization |

---

## 🟢 Beginner: Why GPUs for Machine Learning?

### CPU vs GPU

| Property | CPU | GPU |
|----------|-----|-----|
| **Cores** | 4-96 powerful cores | 5,000-16,000 small cores |
| **Design** | Sequential — great at complex logic | Parallel — great at matrix math |
| **Best for** | Web servers, databases, orchestration | ML training, inference, rendering |
| **Analogy** | A Ferrari (fast, one lane) | A 100-lane highway (less speed, massive throughput) |

### ML Is Matrix Math

Neural network operations are fundamentally matrix multiplications:

```
Input (batch=512, features=10) × Weight (10, 128) = Output (512, 128)

CPU:  Process 512 samples sequentially → 200ms
GPU:  Process 512 samples in parallel  → 2ms  (100x faster)
```

### NVIDIA GPU Hierarchy

| Component | What It Is | Example |
|-----------|----------|---------|
| **GPU** | The physical hardware card | NVIDIA A10G |
| **CUDA** | Programming framework for GPU code | CUDA 12.2 |
| **cuDNN** | Optimized neural network library | cuDNN 8.x |
| **Tensor Cores** | Specialized hardware for mixed precision ML | FP16 → 2x throughput |
| **NVLink** | High-speed GPU-to-GPU communication | 600 GB/s (vs PCIe 32 GB/s) |

---

## 🟡 Intermediate: GPU Nodes on EKS

### NVIDIA Device Plugin

The NVIDIA device plugin is a **DaemonSet** that runs on every GPU node and tells Kubernetes about available GPUs:

```yaml
# gpu/nvidia-device-plugin.yaml
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: nvidia-device-plugin-daemonset
  namespace: kube-system
spec:
  template:
    spec:
      tolerations:
        - key: nvidia.com/gpu
          operator: Exists          # Only runs on GPU-tainted nodes
      nodeSelector:
        nvidia.com/gpu.present: "true"
      containers:
        - name: nvidia-device-plugin
          image: nvcr.io/nvidia/k8s-device-plugin:v0.14.3
          securityContext:
            allowPrivilegeEscalation: false
```

After installation, GPUs appear as a schedulable resource:

```bash
$ kubectl describe node ip-10-0-102-42.ec2.internal
Allocatable:
  nvidia.com/gpu: 4       # This node has 4 GPUs available
```

### Requesting GPUs in Pods

```yaml
# Pod requesting 1 GPU
resources:
  requests:
    nvidia.com/gpu: "1"    # Request 1 GPU
  limits:
    nvidia.com/gpu: "1"    # Cannot use more than 1

# ⚠️ GPU requests must equal limits (no overcommit)
```

### GPU Instance Selection

| Instance | GPUs | GPU Type | Memory | Use Case | Hourly Cost |
|----------|------|----------|--------|----------|-------------|
| **g5.xlarge** | 1× | A10G | 24 GB | Single model inference | $1.01 |
| **g5.2xlarge** | 1× | A10G | 24 GB | Batch inference | $1.21 |
| **g5.12xlarge** | 4× | A10G | 96 GB | **Distributed training** | $5.67 |
| **g5.48xlarge** | 8× | A10G | 192 GB | Large model training | $16.29 |
| **p3.2xlarge** | 1× | V100 | 16 GB | Research | $3.06 |
| **p3.16xlarge** | 8× | V100 | 128 GB | Production training | $24.48 |
| **p4d.24xlarge** | 8× | A100 | 320 GB | Foundation model training | $32.77 |

> **Recommendation:** Use **g5.12xlarge** for training (best $/performance) and **g5.xlarge** for inference (cheapest GPU option with A10G).

---

## 🔴 Advanced: GPU Optimization

### Time-Slicing (Multi-Tenancy)

**Problem:** Inference pods only use 10-30% of a GPU. Paying $1.01/hr for 30% utilization is wasteful.

**Solution:** GPU time-slicing creates virtual GPU "slices" that share a single physical GPU:

```yaml
# gpu/time-slicing-config.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: nvidia-device-plugin-config
  namespace: kube-system
data:
  config.yaml: |
    sharing:
      timeSlicing:
        resources:
          - name: nvidia.com/gpu
            replicas: 4           # 4 virtual GPUs per physical GPU
```

**Result:** One g5.xlarge node now schedules 4 inference pods instead of 1:
- Cost per pod: $1.01/4 = **$0.25/hr** instead of $1.01/hr
- ⚠️ Trade-off: GPU memory is shared, not isolated. OOM possible if pods exceed 6GB each.

### CUDA-Optimized Docker Image

```dockerfile
# training/Dockerfile.gpu — Multi-stage build for minimal size
FROM nvidia/cuda:12.2.2-cudnn8-devel-ubuntu22.04 AS builder

# Install CUDA-aware PyTorch
RUN pip3 install torch==2.2.0+cu122 \
    --index-url https://download.pytorch.org/whl/cu122

# Production image — runtime only (no compiler, smaller)
FROM nvidia/cuda:12.2.2-cudnn8-runtime-ubuntu22.04
# Builder stage: ~8 GB → Runtime stage: ~3 GB
```

**Image sizes:**
| Stage | Size | Contains |
|-------|------|----------|
| Builder (devel) | ~8 GB | CUDA compiler, headers, dev tools |
| Runtime | ~3 GB | CUDA runtime + cuDNN only |
| CPU image | ~800 MB | Python + dependencies (no CUDA) |

### Mixed Precision Training

**Tensor Cores** on A10G/V100/A100 GPUs can do mathemtics in FP16 (16-bit floating point) at 2x the speed of FP32:

```python
# PyTorch mixed precision
scaler = torch.cuda.amp.GradScaler()

for batch in train_loader:
    optimizer.zero_grad()

    with torch.cuda.amp.autocast():     # Forward pass in FP16
        output = model(batch["features"])
        loss = criterion(output, batch["target"])

    scaler.scale(loss).backward()       # Backward pass in FP16
    scaler.step(optimizer)              # Weight update in FP32
    scaler.update()
```

**Impact:** 1.5-2x faster training, ~30% less GPU memory usage, no accuracy loss.

### DCGM GPU Monitoring

**DCGM** (Data Center GPU Manager) exports GPU metrics to Prometheus:

```yaml
# gpu/dcgm-exporter.yaml
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: dcgm-exporter
spec:
  template:
    metadata:
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "9400"
    spec:
      containers:
        - name: dcgm-exporter
          image: nvcr.io/nvidia/k8s/dcgm-exporter:3.3.0-3.4.0-ubuntu22.04
```

**Key Metrics:**

| Metric | What It Measures | Alert Threshold |
|--------|-----------------|-----------------|
| `DCGM_FI_DEV_GPU_UTIL` | GPU compute utilization | < 30% = underutilized |
| `DCGM_FI_DEV_FB_USED` | GPU memory used | > 90% = OOM risk |
| `DCGM_FI_DEV_GPU_TEMP` | Temperature (°C) | > 85° = throttling |
| `DCGM_FI_PROF_PIPE_TENSOR_ACTIVE` | Tensor Core utilization | < 20% = not using mixed precision |
| `DCGM_FI_DEV_POWER_USAGE` | Watts consumed | Informational |
| `DCGM_FI_DEV_ECC_SBE_VOL_TOTAL` | Single-bit errors | > 10 = hardware degradation |

---

## 💰 GPU Cost Optimization

| Strategy | Savings | Implementation |
|----------|---------|---------------|
| **Spot Instances** | ~70% | Training jobs checkpoint + resume on interruption |
| **Scale to Zero** | ~40% | GPU training nodes scale to 0 when idle (nights/weekends) |
| **Time-Slicing** | ~75% | 4 inference pods share 1 GPU |
| **Mixed Precision** | ~50% | 2x throughput = half the GPU-hours needed |
| **Right-sizing** | ~30% | g5.xlarge ($1.01/hr) for inference, g5.12xlarge ($5.67/hr) for training |
| **Reserved Instances** | ~40% | 1-year RI for always-on inference nodes |

### Cost Example (Monthly)

| Workload | Without Optimization | With Optimization |
|----------|---------------------|-------------------|
| Training (40 hrs/month) | $226 (On-Demand) | $68 (Spot) |
| Inference (730 hrs/month) | $737 (1 GPU per pod) | $184 (time-slicing) |
| **Total** | **$963** | **$252** (74% savings) |

---

## 🧪 Troubleshooting GPU Issues

| Symptom | Likely Cause | Solution |
|---------|-------------|----------|
| `nvidia.com/gpu: 0` in node | Device plugin not installed | `kubectl apply -f gpu/nvidia-device-plugin.yaml` |
| Pod stuck in `Pending` | No GPU nodes available | Check Cluster Autoscaler, scale up GPU node group |
| `CUDA out of memory` | Model too large for GPU | Reduce batch size, enable mixed precision, or use larger GPU |
| Low `DCGM_FI_PROF_PIPE_TENSOR_ACTIVE` | Not using mixed precision | Enable `torch.cuda.amp.autocast()` |
| Training slower than expected | CPU bottleneck (data loading) | Increase `num_workers` in DataLoader, use `pin_memory=True` |

---

## 📚 End of Documentation

Congratulations! You've completed all 13 chapters of the Enterprise MLOps Platform guide.

### Quick Reference

| Chapter | Topic | Key Technology |
|---------|-------|---------------|
| [Chapter 1](01-architecture.md) | System Architecture | Mermaid diagrams, layer design |
| [Chapter 2](02-infrastructure.md) | Infrastructure Setup | Terraform, AWS, EKS |
| [Chapter 3](03-data-pipeline.md) | Data Pipeline | Airflow, Pandas, DVC |
| [Chapter 4](04-model-training.md) | Model Training | PyTorch, MLflow, Kubeflow |
| [Chapter 5](05-cicd-pipeline.md) | CI/CD Pipeline | GitHub Actions, Trivy |
| [Chapter 6](06-gitops-deployment.md) | GitOps Deployment | ArgoCD, Kustomize |
| [Chapter 7](07-model-serving.md) | Model Serving | KServe, Istio |
| [Chapter 8](08-monitoring.md) | Monitoring | Prometheus, Grafana |
| [Chapter 9](09-security.md) | Security & Compliance | IAM, MiFID II, SOX |
| [Chapter 10](10-scaling.md) | Scaling | HPA, DDP, Autoscaler |
| [Chapter 11](11-advanced-architecture.md) | Advanced Patterns | Feature Store, Ensembles |
| [Chapter 12](12-hedge-fund-walkthrough.md) | Hedge Fund Walkthrough | End-to-end scenario |
| [Chapter 13](13-gpu-management-eks.md) | GPU Management | NVIDIA, CUDA, DCGM |
