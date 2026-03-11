# 🔒 Chapter 9: Security & Compliance

> Secure a hedge fund MLOps platform — regulatory compliance (MiFID II / SOX), secrets management, least-privilege IAM, container scanning, and network isolation.

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | Why security matters for trading, basic IAM concepts, secrets |
| 🟡 **Intermediate** | IRSA, Network Policies, container scanning, OPA Gatekeeper |
| 🔴 **Advanced** | MiFID II / SOX compliance, audit trail design, cost optimization |

---

## 🟢 Beginner: Why Security Matters in Finance

A security breach at a hedge fund isn't just an annoyance — it's potentially:
- **Financial loss** — Stolen API keys = unauthorized trades = real money lost
- **Regulatory violation** — MiFID II fines can be €5M+ or 10% of annual revenue
- **Reputation destruction** — Clients withdraw capital, fund shuts down

### Security Layers

```
    ┌──────────────────────────────────────────────────────────────┐
    │                    SECURITY LAYERS                           │
    │                                                              │
    │  Layer 1: Identity & Access                                  │
    │  ┌──────────┐  ┌──────────┐  ┌────────────────┐            │
    │  │ AWS IAM  │  │ K8s RBAC │  │ OPA Gatekeeper │            │
    │  │ (IRSA)   │  │ Namespace│  │ Policy Engine  │            │
    │  │          │  │ Isolation│  │                │            │
    │  │ Per-pod  │  │ Per-team │  │ No root pods   │            │
    │  │ creds    │  │ access   │  │ enforced       │            │
    │  └──────────┘  └──────────┘  └────────────────┘            │
    │                                                              │
    │  Layer 2: Secrets & Images                                   │
    │  ┌──────────┐  ┌──────────┐  ┌────────────────┐            │
    │  │ Secrets  │  │ Trivy    │  │ Image Signing  │            │
    │  │ Manager  │  │ CVE Scan │  │ (Cosign)       │            │
    │  │          │  │          │  │                │            │
    │  │ 90-day   │  │ Block on │  │ Verify before  │            │
    │  │ rotation │  │ CRITICAL │  │ deploy         │            │
    │  └──────────┘  └──────────┘  └────────────────┘            │
    │                                                              │
    │  Layer 3: Network & Audit                                    │
    │  ┌──────────┐  ┌──────────┐  ┌────────────────┐            │
    │  │ VPC      │  │ mTLS     │  │ Audit Log      │            │
    │  │ Private  │  │ (Istio)  │  │ (7-yr WORM)    │            │
    │  │ Subnets  │  │ Service  │  │ MiFID II / SOX │            │
    │  │          │  │ Mesh     │  │                │            │
    │  └──────────┘  └──────────┘  └────────────────┘            │
    └──────────────────────────────────────────────────────────────┘
```

---

## 🟡 IAM: Least Privilege

### Role Separation Matrix

| Role | S3 Data | S3 Models | S3 Audit | ECR | CloudWatch | Scope |
|------|---------|-----------|----------|-----|------------|-------|
| **Training Pod** | Read ✅ | Read/Write ✅ | — | Pull ✅ | Write ✅ | ml-training namespace |
| **Serving Pod** | — | Read ✅ | — | Pull ✅ | Write ✅ | ml-serving namespace |
| **Monitoring** | — | — | Read ✅ | — | Read/Write ✅ | monitoring namespace |
| **Audit System** | — | — | Write ✅ | — | Read ✅ | audit namespace |
| **Platform Admin** | Full ✅ | Full ✅ | Full ✅ | Full ✅ | Full ✅ | All namespaces |

> **Key principle:** No pod should ever have more permissions than it absolutely needs. Training pods can't access audit logs. Serving pods can't write models. This limits blast radius if a pod is compromised.

### Secrets Management

| Secret | Storage | Rotation | Access |
|--------|---------|----------|--------|
| Exchange API keys | AWS Secrets Manager | 90 days | Data pipeline pods |
| MLflow DB credentials | AWS Secrets Manager | 90 days | MLflow server |
| S3 encryption keys | AWS KMS (managed) | Never (KMS-managed) | All pods via IRSA |
| Grafana admin password | AWS Secrets Manager | 30 days | Platform admins |
| ArgoCD admin token | AWS Secrets Manager | 180 days | CI/CD pipeline |

### Container Security

```dockerfile
# SECURE Dockerfile practices:
# 1. Multi-stage build (smaller attack surface)
FROM python:3.10-slim AS builder
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.10-slim
# 2. Non-root user (prevent privilege escalation)
RUN groupadd -r mlops && useradd -r -g mlops mlops
USER mlops
# 3. Read-only filesystem where possible
# 4. No shell access in production
```

---

## 🔴 Regulatory Compliance

### MiFID II Requirements (EU Financial Regulation)

| Requirement | Our Implementation |
|-------------|-------------------|
| **Transaction reporting** | Every prediction logged to OpenSearch |
| **Complete audit trail** | Git commits for all model/config changes |
| **Data retention** | 7-year S3 WORM (Object Lock Compliance) |
| **Best execution** | Input → Model → Signal → Trade fully traceable |
| **Risk management** | PnL circuit breaker, max position limits |

### SOX Compliance (US Financial Regulation)

| Control | Implementation |
|---------|---------------|
| **Change management** | All changes via PR + approval before deploy |
| **Access control** | IRSA + RBAC + namespace isolation |
| **Audit logging** | CloudTrail + VPC Flow Logs + prediction logs |
| **Segregation of duties** | Researchers cannot deploy to production |

### Network Isolation

```yaml
# Serving pods can ONLY talk to feature store and S3
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: serving-network-policy
spec:
  podSelector:
    matchLabels: { app: alpha-signal-serving }
  policyTypes: [Ingress, Egress]
  ingress:
    - from:
        - namespaceSelector:
            matchLabels: { name: istio-system }
  egress:
    - to:
        - namespaceSelector:
            matchLabels: { name: ml-serving }
      ports:
        - port: 6566    # Feast feature store only
```

---

## 💰 Cost Optimization (Advanced)

| Strategy | Annual Savings | Implementation |
|----------|---------------|----------------|
| **GPU Spot Instances** | ~$150K | 70/30 Spot/On-Demand for training |
| **Cluster Autoscaler** | ~$80K | GPU nodes scale to 0 overnight |
| **S3 Intelligent Tiering** | ~$20K | Auto-move cold tick data |
| **Reserved Instances** | ~$60K | 1-year RI for GPU serving nodes |
| **right-sizing** | ~$30K | g5.xlarge (inference) vs g5.12xlarge (training) |

---

## ➡️ Next Chapter

→ [Chapter 10: Scaling & Production Readiness](10-scaling.md) — Scale GPU training, model serving, and data processing.
