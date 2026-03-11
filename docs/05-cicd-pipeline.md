# ⚙️ Chapter 5: CI/CD Pipeline

> Automate testing, image building, vulnerability scanning, and model deployment with GitHub Actions — including financial validation gates unique to hedge fund systems.

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | What is CI/CD, GitHub Actions basics, YAML workflow syntax |
| 🟡 **Intermediate** | Multi-job pipelines, Docker builds, ECR push, Trivy scanning |
| 🔴 **Advanced** | Financial validation gates, environment protection rules, deployment strategies |

---

## 🟢 Beginner: What is CI/CD?

**CI** (Continuous Integration) = Automatically test every code change.
**CD** (Continuous Delivery) = Automatically deploy tested code to environments.

```mermaid
graph LR
    A[Developer pushes code] -->|Trigger| B[CI: Run Tests]
    B -->|Pass| C[CI: Build Docker Image]
    C -->|Pass| D[CI: Scan for Vulnerabilities]
    D -->|Pass| E[CD: Deploy to Staging]
    E -->|Pass 5-day paper trading| F[CD: Deploy to Production]
```

### Why CI/CD for ML?

| Without CI/CD | With CI/CD |
|--------------|------------|
| "Does this model still pass tests?" — run manually | Automated on every PR |
| "Did someone break the feature pipeline?" — find out in production | Tests catch it before merge |
| "Let me build and push this Docker image by hand" | Automated build + push on merge |
| "Is this image safe?" — nobody checks | Trivy scans every image for CVEs |
| "Let's deploy the model — what could go wrong?" | Financial validation gate blocks bad models |

---

## 🟡 Pipeline Architecture

### Three Workflows

```
┌─────────────────────────────────────────────────────────────────────┐
│                     GitHub Actions Workflows                        │
│                                                                     │
│  ┌─────────────────┐  ┌──────────────────┐  ┌───────────────────┐ │
│  │  ci-test.yaml   │  │ build-push.yaml  │  │ deploy-model.yaml │ │
│  │                 │  │                  │  │                   │ │
│  │  Trigger: PR    │  │  Trigger: merge  │  │  Trigger: manual  │ │
│  │                 │  │  to main         │  │  (workflow_dispatch│ │
│  │  Jobs:          │  │                  │  │                   │ │
│  │  1. Lint/Format │  │  Jobs:           │  │  Jobs:            │ │
│  │  2. Unit Tests  │  │  1. Build CPU    │  │  1. Validate      │ │
│  │  3. Alpha       │  │  2. Build GPU    │  │     Financial     │ │
│  │     Validation  │  │  3. Trivy Scan   │  │     Metrics       │ │
│  │                 │  │  4. Push ECR     │  │  2. Deploy        │ │
│  │  ✅ Must pass   │  │                  │  │     (shadow/      │ │
│  │  before merge   │  │  ✅ Auto on      │  │      canary/prod) │ │
│  │                 │  │  merge to main   │  │                   │ │
│  └─────────────────┘  └──────────────────┘  └───────────────────┘ │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 📋 Workflow 1: CI Testing (`ci-test.yaml`)

Runs on every Pull Request. **Must pass before merge is allowed.**

```yaml
name: CI - Test & Validate
on:
  pull_request:
    branches: [main, develop]
    paths:
      - 'training/**'
      - 'data-pipeline/**'
      - 'serving/**'
      - 'tests/**'

jobs:
  # Job 1: Code quality checks
  lint-and-format:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.10'
      - run: pip install flake8 black isort mypy
      - name: Check code formatting (Black)
        run: black --check training/src/ data-pipeline/ tests/
      - name: Check import ordering (isort)
        run: isort --check-only training/src/ data-pipeline/ tests/
      - name: Lint for errors (flake8)
        run: flake8 training/src/ data-pipeline/ tests/ --max-line-length 120
      - name: Type checking (mypy)
        run: mypy training/src/ --ignore-missing-imports

  # Job 2: Run all unit tests with coverage
  unit-tests:
    runs-on: ubuntu-latest
    needs: lint-and-format       # Only runs after lint passes
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.10'
      - run: pip install -r training/requirements.txt
      - run: pip install pytest pytest-cov
      - name: Run tests with coverage
        run: pytest tests/ -v --cov=training/src --cov-report=xml --cov-report=term
      - name: Upload coverage to Codecov
        uses: codecov/codecov-action@v3
        with:
          file: coverage.xml

  # Job 3: Validate alpha factor calculations
  alpha-factor-validation:
    runs-on: ubuntu-latest
    needs: unit-tests
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.10'
      - run: pip install -r training/requirements.txt pytest
      - name: Validate financial calculations
        run: pytest tests/test_alpha_factors.py tests/test_model.py -v
```

### What Gets Tested

| Test Suite | What It Validates | File |
|-----------|-------------------|------|
| **test_preprocess.py** | Tick normalization, OHLCV aggregation, data quality | `tests/test_preprocess.py` |
| **test_alpha_factors.py** | VWAP bounds, RSI 0-100, momentum signs, OBI range | `tests/test_alpha_factors.py` |
| **test_model.py** | Output shape, tanh bounds, gradient flow, Sharpe/IC calculation | `tests/test_model.py` |

---

## 🐳 Workflow 2: Build & Push (`build-push.yaml`)

Triggered automatically when code is merged to `main`.

```yaml
name: Build & Push to ECR
on:
  push:
    branches: [main]
    paths: ['training/**', 'serving/**']

jobs:
  build-cpu:
    runs-on: ubuntu-latest
    permissions:
      id-token: write      # Required for OIDC authentication to AWS
      contents: read
    steps:
      - uses: actions/checkout@v4

      - name: Configure AWS credentials (OIDC — no stored keys!)
        uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: ${{ secrets.AWS_ROLE_ARN }}
          aws-region: us-east-1

      - name: Login to Amazon ECR
        uses: aws-actions/amazon-ecr-login@v2

      - name: Build and push CPU training image
        run: |
          docker build \
            -t $ECR_REPO/mlops-training:cpu-${{ github.sha }} \
            -f training/Dockerfile training/
          docker push $ECR_REPO/mlops-training:cpu-${{ github.sha }}

  build-gpu:
    runs-on: ubuntu-latest
    steps:
      # Similar to CPU but uses training/Dockerfile.gpu
      # Builds CUDA 12.2 image with PyTorch GPU support
      - name: Build GPU image
        run: |
          docker build \
            -t $ECR_REPO/mlops-training:gpu-${{ github.sha }} \
            -f training/Dockerfile.gpu training/

  scan-images:
    runs-on: ubuntu-latest
    needs: [build-cpu, build-gpu]    # Scan AFTER build
    steps:
      - name: Scan for vulnerabilities (Trivy)
        uses: aquasecurity/trivy-action@master
        with:
          image-ref: '${{ env.ECR_REPO }}/mlops-training:cpu-${{ github.sha }}'
          format: 'sarif'
          severity: 'CRITICAL,HIGH'
          exit-code: '1'             # Block deployment on critical CVEs
```

### Security: Why OIDC Instead of Access Keys?

```
❌ Old way: Store AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY in GitHub Secrets
   Problem: Long-lived credentials that could be leaked

✅ Our way: GitHub OpenID Connect (OIDC) → AWS STS AssumeRoleWithWebIdentity
   Benefit: No stored credentials. GitHub proves its identity, AWS issues
           15-minute temporary credentials.
```

---

## 🚀 Workflow 3: Deploy Model (`deploy-model.yaml`)

Triggered **manually** — quant researcher or platform engineer initiates deployment.

```yaml
name: Deploy Model
on:
  workflow_dispatch:
    inputs:
      model_name:
        description: 'MLflow model name'
        required: true
        default: 'alpha-transformer'
      model_version:
        description: 'Model version to deploy'
        required: true
      deployment_mode:
        description: 'Target mode: shadow | canary | production'
        required: true
        default: 'shadow'

jobs:
  # Financial validation gate — UNIQUE to trading systems
  validate-model:
    runs-on: ubuntu-latest
    steps:
      - name: Fetch model metrics from MLflow
        run: |
          SHARPE=$(python -c "import mlflow; print(mlflow.get_run('$RUN_ID').data.metrics['sharpe_ratio'])")
          DRAWDOWN=$(python -c "import mlflow; print(mlflow.get_run('$RUN_ID').data.metrics['max_drawdown'])")
          IC=$(python -c "import mlflow; print(mlflow.get_run('$RUN_ID').data.metrics['information_coefficient'])")

          echo "Sharpe Ratio: $SHARPE (minimum: 1.5)"
          echo "Max Drawdown: $DRAWDOWN (maximum: 0.15)"
          echo "IC: $IC (minimum: 0.05)"

          # Fail deployment if financial metrics don't meet thresholds
          python -c "
          assert $SHARPE > 1.5, f'Sharpe {$SHARPE} below 1.5 threshold'
          assert $DRAWDOWN < 0.15, f'Drawdown {$DRAWDOWN} exceeds 15%'
          assert $IC > 0.05, f'IC {$IC} below 0.05 threshold'
          print('✅ All financial validation gates passed')
          "

  deploy:
    needs: validate-model
    # Production deployments require manual approval from platform team
    environment: ${{ inputs.deployment_mode == 'production' && 'production' || 'staging' }}
    steps:
      - name: Deploy to EKS via kubectl
        run: |
          aws eks update-kubeconfig --name mlops-platform --region us-east-1
          kubectl apply -f serving/kserve/${{ inputs.deployment_mode }}.yaml
```

### Environment Protection Rules

| Environment | Approval Required | Who Can Approve |
|-------------|------------------|-----------------|
| **shadow** (paper trading) | ❌ No | Auto-deploy |
| **canary** (10% live traffic) | ✅ Yes | Quant lead or Platform lead |
| **production** (100% live) | ✅ Yes | Platform lead + CTO |

---

## 🔴 Advanced: Full Pipeline Flow

```mermaid
sequenceDiagram
    participant Dev as 👨‍💻 Quant Researcher
    participant GH as 🔧 GitHub
    participant CI as ⚙️ CI (Tests)
    participant ECR as 🐳 ECR
    participant Val as 📊 Financial Gate
    participant EKS as ☸️ EKS

    Dev->>GH: Push PR (new model code)
    GH->>CI: Trigger ci-test.yaml
    CI->>CI: Lint, unit tests, alpha validation
    CI-->>GH: ✅ All tests pass
    Dev->>GH: Merge PR to main
    GH->>ECR: Build CPU + GPU images
    ECR->>ECR: Trivy vulnerability scan
    ECR-->>GH: ✅ No critical CVEs

    Note over Dev,EKS: Deployment (Manual Trigger)
    Dev->>GH: Trigger deploy-model (shadow mode)
    GH->>Val: Check Sharpe > 1.5, Drawdown < 15%
    Val-->>GH: ✅ Financial gates pass
    GH->>EKS: Deploy to shadow (paper trading)

    Note over Dev,EKS: 5 days of paper trading...
    EKS-->>Dev: Paper PnL: +$17,600 ✅

    Dev->>GH: Trigger deploy-model (canary 10%)
    GH->>EKS: Deploy canary with 10% traffic
    Note over Dev,EKS: 2 days of live canary...
    Dev->>GH: Trigger deploy-model (production)
    GH->>EKS: Full production rollout
```

---

## ➡️ Next Chapter

→ [Chapter 6: GitOps Deployment](06-gitops-deployment.md) — Manage deployments with ArgoCD and Kustomize overlays.
