# 🔄 Chapter 6: GitOps Deployment

> Automate model deployments to EKS using ArgoCD and Kustomize — from paper trading (staging) to live trading (production).

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | What is GitOps, ArgoCD basics, why git-driven deployments |
| 🟡 **Intermediate** | Kustomize overlays, multi-environment configs, sync policies |
| 🔴 **Advanced** | Canary promotion, automated rollback, ArgoCD ApplicationSets |

---

## 🟢 Beginner: What is GitOps?

**GitOps** = Git is the single source of truth for your infrastructure and application state. If it's not in git, it doesn't exist.

```
Traditional deployment:                 GitOps deployment:
Developer → kubectl apply → Cluster    Developer → git push → ArgoCD → Cluster
  (manual, error-prone, no audit)         (automated, auditable, reversible)
```

### Why GitOps for a Trading Platform?

| Benefit | Why It Matters for Finance |
|---------|---------------------------|
| **Complete audit trail** | Every deployment is a git commit — regulators can trace every change |
| **Instant rollback** | Bad model? `git revert` instantly rolls back to previous version |
| **Separation of duties** | Quant researchers change code, platform team controls deployments |
| **Drift detection** | ArgoCD alerts if someone manually changes the cluster (kubectl apply) |
| **Reproducibility** | Deploy the same config to a second cluster for disaster recovery |

### ArgoCD Architecture

```mermaid
graph LR
    A[👨‍💻 Developer] -->|Merge PR| B[📂 GitHub Repo]
    C[⚙️ GitHub Actions] -->|Update image tag| B
    B -->|Poll every 3 min| D[🔄 ArgoCD]
    D -->|Compare| E{Git vs Cluster}
    E -->|In Sync| F[✅ No action needed]
    E -->|Out of Sync| G[🔧 Auto-sync new state]
    G --> H[☸️ EKS Cluster]
```

**How ArgoCD works:**
1. ArgoCD continuously watches a git repository
2. It compares the desired state (in git) with the actual state (in the cluster)
3. If they differ, ArgoCD automatically applies the changes (auto-sync) or alerts (manual sync)

---

## 🟡 Intermediate: Kustomize Overlays

### What is Kustomize?

**Kustomize** lets you maintain a **base** Kubernetes configuration and apply **overlays** for different environments (staging, production) without duplicating YAML.

```
📁 deployment/kubernetes/
├── base/                           ← Common configuration
│   ├── kustomization.yaml
│   ├── namespace.yaml
│   ├── deployment.yaml
│   └── service.yaml
├── overlays/
│   ├── staging/                    ← Paper trading overrides
│   │   └── kustomization.yaml
│   └── production/                 ← Live trading overrides
│       └── kustomization.yaml
```

### Base Configuration (Shared by All Environments)

```yaml
# deployment/kubernetes/base/kustomization.yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: ml-serving

resources:
  - namespace.yaml
  - deployment.yaml
  - service.yaml

commonLabels:
  app: alpha-signal-serving
  team: quant-platform
```

### Staging Overlay (Paper Trading)

```yaml
# deployment/kubernetes/overlays/staging/kustomization.yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
bases:
  - ../../base

namePrefix: staging-              # All resources get "staging-" prefix

configMapGenerator:
  - name: serving-config
    literals:
      - ENVIRONMENT=staging
      - TRADING_MODE=paper         # ← Paper trading, no real money
      - PNL_CIRCUIT_BREAKER=disabled
```

### Production Overlay (Live Trading)

```yaml
# deployment/kubernetes/overlays/production/kustomization.yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
bases:
  - ../../base

namePrefix: prod-

configMapGenerator:
  - name: serving-config
    literals:
      - ENVIRONMENT=production
      - TRADING_MODE=live          # ← Real money trading
      - PNL_CIRCUIT_BREAKER=enabled
      - MAX_DAILY_LOSS=-50000      # ← Auto-halt at $50K loss
```

### Key Differences Between Environments

| Setting | Staging | Production |
|---------|---------|------------|
| Trading mode | Paper (simulated) | Live (real capital) |
| PnL circuit breaker | Disabled | Enabled ($50K max daily loss) |
| Min replicas | 1 | 3 |
| Auto-scaling | Limited | Aggressive (market hours) |
| Approval | Automatic | Manual + financial validation |

---

## 🔴 Advanced: ArgoCD Configuration

### Application Manifest

```yaml
# deployment/argocd/application.yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: mlops-serving
  namespace: argocd
spec:
  project: mlops-platform
  source:
    repoURL: https://github.com/ramcreddy-ch/enterprise-mlops-platform.git
    targetRevision: main
    path: deployment/kubernetes/overlays/staging  # Watch this directory
  destination:
    server: https://kubernetes.default.svc
    namespace: ml-serving
  syncPolicy:
    automated:
      prune: true        # Delete resources removed from git
      selfHeal: true     # Revert manual kubectl changes
    retry:
      limit: 3
      backoff:
        duration: 5s
        factor: 2
        maxDuration: 3m
```

### Complete Deployment Flow

```
1. Quant researcher trains new model → registers in MLflow
2. GitHub Actions validates financial metrics (Sharpe > 1.5) ✅
3. GitHub Actions builds Docker image → pushes to ECR ✅
4. GitHub Actions updates image tag in staging overlay ✅
5. ArgoCD detects change → auto-syncs staging → deploys to paper trading 🔄
6. 5-day paper trading validation (automated PnL check) 📊
7. Platform engineer approves production promotion ✅
8. ArgoCD syncs production overlay → deploys to live trading 🚀
9. Canary: new model receives 10% of signal traffic
10. Gradual rollout: 10% → 25% → 50% → 100% 📈
```

---

## ➡️ Next Chapter

→ [Chapter 7: Model Serving](07-model-serving.md) — Deploy models with KServe for low-latency alpha signal inference.
