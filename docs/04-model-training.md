# 🧠 Chapter 4: Model Training

> Train alpha signal models with PyTorch Transformers, TensorFlow LSTMs, and XGBoost — evaluate with financial metrics, track with MLflow, orchestrate with Kubeflow.

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | ML basics for finance, model types, train/val/test splits |
| 🟡 **Intermediate** | Custom architectures, financial metrics, MLflow tracking, GPU training |
| 🔴 **Advanced** | Distributed training (DDP), mixed precision, Kubeflow pipelines, walk-forward validation |

---

## 🟢 Beginner: ML for Trading

### The Prediction Task

We're predicting a single number: the **alpha signal** — how much a stock will move in the next 5 minutes.

```
Input:  Last 60 minutes of feature data (VWAP, momentum, RSI, etc.)
Output: Alpha signal ∈ [-1, +1]

+1.0 = "I'm very confident the price will go UP"
 0.0 = "I have no idea which direction"
-1.0 = "I'm very confident the price will go DOWN"
```

### Why Standard ML Metrics Don't Work for Trading

| Standard Metric | Why It Fails for Trading | Better Financial Metric |
|----------------|--------------------------|------------------------|
| MSE (Mean Squared Error) | A model with low MSE can still lose money | **Sharpe Ratio** (return per unit risk) |
| Accuracy | 99% accuracy with 1 catastrophic loss = bankrupt | **Maximum Drawdown** (worst-case loss) |
| R² Score | Doesn't capture whether predictions have correct directional sign | **Hit Rate** (% correct direction) |
| AUC-ROC | Ignores magnitude of correct vs incorrect trades | **Profit Factor** (gross profit / gross loss) |

### Train / Validation / Test Split

**Critical:** Time-series data must be split **chronologically**, never randomly!

```
             2023-01-01          2024-07-01       2025-04-01      2025-12-31
                │                    │                │               │
                │     TRAINING       │   VALIDATION   │    TEST       │
                │     (70%)          │     (15%)      │    (15%)      │
                ├────────────────────┼────────────────┼───────────────┤
                │  Model learns      │  Hyperparameter│  Final        │
                │  patterns here     │  tuning here   │  evaluation   │
```

> **Never randomize!** In finance, randomly splitting would leak future information into training. This is called **look-ahead bias** and is the #1 cause of backtesting failures.

---

## 🟡 Intermediate: Model Architectures

### Architecture Comparison

| Model | Architecture | Strengths | Weaknesses | Training Time | Our Use Case |
|-------|-------------|-----------|------------|---------------|-------------|
| **XGBoost** | Gradient Boosted Trees | Fast, handles tabular data well, interpretable | Can't model temporal sequences | Minutes (CPU) | Baseline + feature importance |
| **LSTM** | Recurrent Neural Network | Good at sequential patterns | Slow training, vanishing gradients | Hours (GPU) | Time-series pattern recognition |
| **Transformer** | Self-Attention | Captures long-range dependencies, parallelizable | Needs more data, complex | Hours (multi-GPU) | **Primary model** — cross-asset signals |

### AlphaTransformer Architecture (PyTorch)

Our primary model is a **Transformer encoder** — the same architecture behind ChatGPT, but applied to financial time-series instead of text:

```
Input: (batch, 60 timesteps, 10 features)
  ↓
[Linear Projection] → (batch, 60, 128)          # Project features to model dimension
  ↓
[Positional Encoding] → (batch, 60, 128)         # Add time awareness
  ↓
[Transformer Encoder × 4 layers]                  # Self-attention: each timestep
  ├── Multi-Head Attention (8 heads)              # attends to all other timesteps
  ├── Feed-Forward Network (512 dim)
  └── Layer Normalization + Dropout
  ↓
[Take last timestep] → (batch, 128)              # Only use the final representation
  ↓
[MLP Head: 128 → 64 → 1] → (batch, 1)           # Predict single alpha value
  ↓
[tanh activation] → output ∈ [-1, +1]            # Bounded alpha signal
```

```python
class AlphaTransformer(nn.Module):
    """
    Transformer encoder for alpha signal prediction.
    Why Transformer over LSTM?
    - Attention can directly look at any timestep (not sequential)
    - Parallelizable across time dimension (faster training)
    - Captures long-range dependencies (60-min lookback window)
    """

    def __init__(self, d_features=10, d_model=128, nhead=8,
                 num_layers=4, d_ff=512, dropout=0.1):
        super().__init__()
        self.input_proj = nn.Linear(d_features, d_model)
        self.pos_enc = PositionalEncoding(d_model)

        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,               # 8 attention heads
            dim_feedforward=d_ff,      # 512-dim feed-forward
            dropout=dropout,
            batch_first=True,
            activation="gelu",         # GELU is smoother than ReLU
        )
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)
        self.head = nn.Sequential(
            nn.Linear(d_model, d_model // 2),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(d_model // 2, 1),
        )

    def forward(self, x):
        # x shape: (batch, 60, 10)
        x = self.input_proj(x)      # → (batch, 60, 128)
        x = self.pos_enc(x)         # Add positional encoding
        x = self.encoder(x)         # Self-attention across time
        x = x[:, -1, :]            # Take last timestep
        return torch.tanh(self.head(x))  # Output ∈ [-1, 1]
```

---

## 📊 Financial Evaluation Metrics

### Sharpe Ratio — The Most Important Metric

The **Sharpe Ratio** measures return per unit of risk. A model that makes 10% return with 50% volatility (Sharpe = 0.2) is much worse than one making 5% with 3% volatility (Sharpe = 1.67).

```python
def calculate_sharpe_ratio(returns: np.ndarray, annualize=True) -> float:
    """
    Sharpe = Mean(returns) / Std(returns)

    Annualized: multiply by √252 (252 trading days per year)

    Interpretation:
      Sharpe < 0   → Losing money
      Sharpe 0-0.5 → Poor, below T-bill rate
      Sharpe 0.5-1 → Acceptable
      Sharpe 1-2   → Good (our minimum: 1.5)
      Sharpe 2-3   → Very good
      Sharpe > 3   → Exceptional (or something is wrong — check for bugs)
    """
    if returns.std() == 0:
        return 0.0
    sharpe = returns.mean() / returns.std()
    if annualize:
        sharpe *= np.sqrt(252)
    return float(sharpe)
```

### Maximum Drawdown — Capital Preservation

```python
def calculate_max_drawdown(cumulative_returns: np.ndarray) -> float:
    """
    Maximum peak-to-trough decline.

    If your portfolio went from $1M → $1.2M → $900K → $1.1M
    Max Drawdown = ($900K - $1.2M) / $1.2M = -25%

    Our threshold: Max Drawdown < 15%
    A 15% drawdown means losing $15,000 on a $100,000 portfolio.
    """
    peak = np.maximum.accumulate(cumulative_returns)
    drawdown = (cumulative_returns - peak) / (peak + 1e-8)
    return float(drawdown.min())
```

### Information Coefficient (IC) — Signal Consistency

```python
def calculate_information_coefficient(pred, actual) -> float:
    """
    IC = Spearman rank correlation between predicted and actual returns.

    Measures: "Does the model correctly RANK stocks by return?"

    Even IC = 0.05 is valuable in practice — consistent signal across
    500 stocks × 252 days = 126,000 opportunities per year.
    """
    from scipy.stats import spearmanr
    ic, _ = spearmanr(pred, actual)
    return float(ic)
```

### Financial Validation Gate

A model must pass ALL these checks before deployment:

| Metric | Minimum | Why This Threshold |
|--------|---------|-------------------|
| **Sharpe Ratio** | > 1.5 | Must beat risk-free rate + volatility |
| **Max Drawdown** | < 15% | Capital preservation limit |
| **IC** | > 0.05 | Must have consistent signal |
| **Hit Rate** | > 52% | Better than coin flip |
| **Profit Factor** | > 1.3 | $1.30 earned for every $1 lost |
| **Paper PnL (5 days)** | > $0 | Must show profitability in paper trading |

---

## 📋 MLflow Experiment Tracking

### What is MLflow?

MLflow is an open-source platform for managing the ML lifecycle:

```mermaid
graph LR
    A[📝 Experiment Tracking] --> B[Store metrics, params, artifacts per run]
    C[📦 Model Registry] --> D[Version models, stage transitions]
    E[🚀 Model Serving] --> F[Deploy registered models]
```

### How We Use MLflow

```python
import mlflow
import mlflow.pytorch

# Connect to MLflow tracking server (deployed on EKS)
mlflow.set_tracking_uri("http://mlflow.ml-training.svc:5000")
mlflow.set_experiment("alpha-signal-prediction")

with mlflow.start_run(run_name="transformer-128d-4L"):
    # Log hyperparameters
    mlflow.log_params({
        "model_type": "transformer",
        "d_model": 128,
        "num_layers": 4,
        "learning_rate": 0.0001,
        "batch_size": 512,
        "sequence_length": 60,
        "num_gpus": 4,
    })

    # Train the model...
    for epoch in range(100):
        train_loss = train_one_epoch(model, train_loader)
        val_loss = validate(model, val_loader)

        mlflow.log_metrics({
            "train_loss": train_loss,
            "val_loss": val_loss,
        }, step=epoch)

    # Log financial metrics on test set
    metrics = evaluate_financial(model, test_loader)
    mlflow.log_metrics({
        "sharpe_ratio": metrics["sharpe"],
        "max_drawdown": metrics["drawdown"],
        "information_coefficient": metrics["ic"],
        "hit_rate": metrics["hit_rate"],
    })

    # Save model artifact to S3 via MLflow
    mlflow.pytorch.log_model(model, "model")
```

### Model Registry Workflow

```
Training Run → MLflow logs metrics + artifact
    ↓
Quant researcher reviews in MLflow UI
    ↓
If Sharpe > 1.5 → Register model as "alpha-transformer v2.2"
    ↓
Stage: None → Staging
    ↓
Deploy to paper trading (shadow mode)
    ↓
5-day paper PnL positive → Stage: Staging → Production
```

---

## 🔴 Advanced: Distributed GPU Training

### Why Distributed?

| Dataset Size | Training Setup | Time |
|-------------|---------------|------|
| 10 GB (1 year) | Single GPU (g5.xlarge, 1x A10G) | ~4 hours |
| 50 GB (5 years) | Single GPU | ~20 hours |
| 50 GB (5 years) | **4x GPU** (g5.12xlarge, 4x A10G) | ~6 hours |
| 50 GB (5 years) | **16x GPU** (4x g5.12xlarge) | ~2 hours |

### PyTorch DDP (Distributed Data Parallel)

```python
import torch.distributed as dist
from torch.nn.parallel import DistributedDataParallel as DDP

def train_distributed(config):
    # Initialize NCCL backend (NVIDIA GPU-to-GPU communication)
    dist.init_process_group(backend="nccl")
    local_rank = int(os.environ["LOCAL_RANK"])
    torch.cuda.set_device(local_rank)

    model = AlphaTransformer(**config["model"]).cuda(local_rank)
    model = DDP(model, device_ids=[local_rank])

    # DistributedSampler ensures each GPU gets unique data
    sampler = DistributedSampler(train_dataset)
    train_loader = DataLoader(
        train_dataset,
        batch_size=config["batch_size"],
        sampler=sampler,
        pin_memory=True,      # Faster CPU → GPU transfer
    )

    # Mixed precision training — 2x throughput on A10G Tensor Cores
    scaler = torch.cuda.amp.GradScaler()

    for epoch in range(config["epochs"]):
        sampler.set_epoch(epoch)  # Reshuffle data across GPUs each epoch
        for batch in train_loader:
            with torch.cuda.amp.autocast():  # FP16 forward pass
                loss = model(batch)
            scaler.scale(loss).backward()    # FP16 backward pass
            scaler.step(optimizer)
            scaler.update()
```

### Launch Distributed Training

```bash
# Single machine, 4 GPUs
torchrun --nproc_per_node=4 \
  training/src/train_pytorch.py \
  --config configs/hyperparams.yaml \
  --distributed

# Multi-machine: 4 nodes × 4 GPUs = 16 GPUs total
torchrun --nproc_per_node=4 --nnodes=4 --node_rank=0 \
  --master_addr=10.0.1.42 --master_port=29500 \
  training/src/train_pytorch.py --distributed
```

### Walk-Forward Validation (Finance-Specific)

Standard cross-validation is **invalid** for time-series. Use walk-forward:

```
     Train          Validate    Test
├────────────────┤────────┤─────┤
Jan 2023       Jun 2024   Sep   Dec

     Retrain the model with more data:
├─────────────────────────┤────────┤─────┤
Jan 2023                Sep 2024   Dec   Mar 2025

     Keep walking forward:
├──────────────────────────────────┤────────┤─────┤
Jan 2023                         Mar 2025   Jun   Sep 2025
```

This simulates how the model would have performed in production — always trained on past data, evaluated on future data.

---

## ➡️ Next Chapter

→ [Chapter 5: CI/CD Pipeline](05-cicd-pipeline.md) — Automate testing, building, and deploying with GitHub Actions.
