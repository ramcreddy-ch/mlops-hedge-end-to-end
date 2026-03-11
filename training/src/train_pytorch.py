"""
PyTorch Transformer for Alpha Signal Prediction
Multi-GPU distributed training with DDP, mixed precision, and MLflow tracking.
Evaluates using financial metrics (Sharpe ratio, IC, max drawdown).
"""
import os
import argparse
import yaml
import numpy as np
import torch
import torch.nn as nn
import torch.distributed as dist
from torch.nn.parallel import DistributedDataParallel as DDP
from torch.utils.data import DataLoader, TensorDataset
from torch.utils.data.distributed import DistributedSampler
import mlflow
import mlflow.pytorch


# ── Model Architecture ───────────────────────────────────────

class PositionalEncoding(nn.Module):
    """Sinusoidal positional encoding for time-series."""

    def __init__(self, d_model: int, max_len: int = 500):
        super().__init__()
        pe = torch.zeros(max_len, d_model)
        position = torch.arange(0, max_len, dtype=torch.float).unsqueeze(1)
        div_term = torch.exp(torch.arange(0, d_model, 2).float() * (-np.log(10000.0) / d_model))
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term)
        self.register_buffer("pe", pe.unsqueeze(0))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.pe[:, : x.size(1), :]


class AlphaTransformer(nn.Module):
    """
    Transformer encoder for alpha signal prediction.
    Input: (batch, seq_len, n_features)
    Output: (batch, 1) — alpha signal in [-1, 1]
    """

    def __init__(self, d_features: int, d_model: int = 128, nhead: int = 8,
                 num_layers: int = 4, d_ff: int = 512, dropout: float = 0.1):
        super().__init__()
        self.input_proj = nn.Linear(d_features, d_model)
        self.pos_enc = PositionalEncoding(d_model)
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=nhead, dim_feedforward=d_ff,
            dropout=dropout, batch_first=True, activation="gelu",
        )
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)
        self.layer_norm = nn.LayerNorm(d_model)
        self.head = nn.Sequential(
            nn.Linear(d_model, d_model // 2),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(d_model // 2, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.input_proj(x)
        x = self.pos_enc(x)
        x = self.encoder(x)
        x = self.layer_norm(x[:, -1, :])  # Last timestep
        return torch.tanh(self.head(x))


# ── Financial Metrics ────────────────────────────────────────

def calculate_sharpe_ratio(returns: np.ndarray, annualize: bool = True) -> float:
    """Sharpe ratio: risk-adjusted return."""
    if returns.std() == 0:
        return 0.0
    sharpe = returns.mean() / returns.std()
    if annualize:
        sharpe *= np.sqrt(252)
    return float(sharpe)


def calculate_max_drawdown(cumulative_returns: np.ndarray) -> float:
    """Maximum peak-to-trough drawdown."""
    peak = np.maximum.accumulate(cumulative_returns)
    drawdown = (cumulative_returns - peak) / (peak + 1e-8)
    return float(drawdown.min())


def calculate_information_coefficient(predicted: np.ndarray, actual: np.ndarray) -> float:
    """IC: rank correlation between predicted and actual returns."""
    from scipy.stats import spearmanr
    ic, _ = spearmanr(predicted, actual)
    return float(ic) if not np.isnan(ic) else 0.0


def calculate_hit_rate(predicted: np.ndarray, actual: np.ndarray) -> float:
    """Percentage of correct directional predictions."""
    correct = np.sign(predicted) == np.sign(actual)
    return float(correct.mean())


# ── Training Loop ────────────────────────────────────────────

def train(config: dict):
    """Main training function with optional DDP."""
    distributed = config.get("gpu", {}).get("distributed", False)
    local_rank = 0

    if distributed:
        dist.init_process_group(backend="nccl")
        local_rank = int(os.environ.get("LOCAL_RANK", 0))
        torch.cuda.set_device(local_rank)

    device = torch.device(f"cuda:{local_rank}" if torch.cuda.is_available() else "cpu")

    # ── Load data (synthetic for demo — replace with S3 feature store) ──
    n_samples = 50000
    seq_len = config["training"]["sequence_length"]
    n_features = len(config["data"]["features"])

    X = torch.randn(n_samples, seq_len, n_features)
    y = torch.tanh(X[:, -1, :3].mean(dim=1, keepdim=True) + 0.1 * torch.randn(n_samples, 1))

    split1 = int(n_samples * config["data"]["train_split"])
    split2 = int(n_samples * (config["data"]["train_split"] + config["data"]["val_split"]))

    train_ds = TensorDataset(X[:split1], y[:split1])
    val_ds = TensorDataset(X[split1:split2], y[split1:split2])
    test_ds = TensorDataset(X[split2:], y[split2:])

    train_sampler = DistributedSampler(train_ds) if distributed else None
    train_loader = DataLoader(
        train_ds, batch_size=config["training"]["batch_size"],
        sampler=train_sampler, shuffle=(train_sampler is None),
        num_workers=4, pin_memory=True,
    )
    val_loader = DataLoader(val_ds, batch_size=config["training"]["batch_size"])
    test_loader = DataLoader(test_ds, batch_size=config["training"]["batch_size"])

    # ── Model ──
    model = AlphaTransformer(
        d_features=n_features,
        d_model=config["model"]["d_model"],
        nhead=config["model"]["nhead"],
        num_layers=config["model"]["num_layers"],
        dropout=config["model"]["dropout"],
    ).to(device)

    if distributed:
        model = DDP(model, device_ids=[local_rank])

    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=config["training"]["learning_rate"],
        weight_decay=config["training"]["weight_decay"],
    )
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=config["training"]["epochs"]
    )
    criterion = nn.MSELoss()
    scaler = torch.cuda.amp.GradScaler() if config["gpu"].get("mixed_precision", False) else None

    # ── MLflow Tracking ──
    if local_rank == 0:
        mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5000"))
        mlflow.set_experiment("alpha-signal-prediction")
        mlflow.start_run(run_name=f"transformer-{config['model']['d_model']}d-{config['model']['num_layers']}L")
        mlflow.log_params({
            "model_type": "transformer",
            "d_model": config["model"]["d_model"],
            "nhead": config["model"]["nhead"],
            "num_layers": config["model"]["num_layers"],
            "batch_size": config["training"]["batch_size"],
            "learning_rate": config["training"]["learning_rate"],
            "sequence_length": config["training"]["sequence_length"],
            "num_gpus": config["gpu"].get("num_gpus", 1),
            "mixed_precision": config["gpu"].get("mixed_precision", False),
        })

    # ── Training ──
    best_val_loss = float("inf")
    patience_counter = 0

    for epoch in range(config["training"]["epochs"]):
        if distributed:
            train_sampler.set_epoch(epoch)

        model.train()
        train_loss = 0.0
        for X_batch, y_batch in train_loader:
            X_batch, y_batch = X_batch.to(device), y_batch.to(device)
            optimizer.zero_grad()

            if scaler:
                with torch.cuda.amp.autocast():
                    pred = model(X_batch)
                    loss = criterion(pred, y_batch)
                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), config["training"]["gradient_clip"])
                scaler.step(optimizer)
                scaler.update()
            else:
                pred = model(X_batch)
                loss = criterion(pred, y_batch)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), config["training"]["gradient_clip"])
                optimizer.step()

            train_loss += loss.item()

        scheduler.step()

        # ── Validation ──
        model.eval()
        val_loss = 0.0
        with torch.no_grad():
            for X_batch, y_batch in val_loader:
                X_batch, y_batch = X_batch.to(device), y_batch.to(device)
                pred = model(X_batch)
                val_loss += criterion(pred, y_batch).item()

        val_loss /= len(val_loader)

        if local_rank == 0:
            mlflow.log_metrics({"train_loss": train_loss / len(train_loader), "val_loss": val_loss}, step=epoch)
            print(f"Epoch {epoch+1}/{config['training']['epochs']} — Train: {train_loss/len(train_loader):.6f}, Val: {val_loss:.6f}")

        # Early stopping
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            patience_counter = 0
            if local_rank == 0:
                torch.save(model.state_dict(), "/tmp/best_model.pt")
        else:
            patience_counter += 1
            if patience_counter >= config["training"]["early_stopping_patience"]:
                print(f"Early stopping at epoch {epoch+1}")
                break

    # ── Evaluation on test set ──
    if local_rank == 0:
        model.load_state_dict(torch.load("/tmp/best_model.pt"))
        model.eval()

        all_preds, all_targets = [], []
        with torch.no_grad():
            for X_batch, y_batch in test_loader:
                X_batch = X_batch.to(device)
                preds = model(X_batch).cpu().numpy()
                all_preds.append(preds)
                all_targets.append(y_batch.numpy())

        predictions = np.concatenate(all_preds).flatten()
        actuals = np.concatenate(all_targets).flatten()

        # Simulate returns
        returns = predictions * actuals
        cumulative = np.cumsum(returns)

        # Financial metrics
        metrics = {
            "sharpe_ratio": calculate_sharpe_ratio(returns),
            "max_drawdown": abs(calculate_max_drawdown(cumulative)),
            "information_coefficient": calculate_information_coefficient(predictions, actuals),
            "hit_rate": calculate_hit_rate(predictions, actuals),
            "test_loss": best_val_loss,
        }

        mlflow.log_metrics(metrics)
        mlflow.pytorch.log_model(model, "model")
        mlflow.end_run()

        print(f"\n{'=' * 50}")
        print(f"  EVALUATION RESULTS")
        print(f"{'=' * 50}")
        for k, v in metrics.items():
            print(f"  {k:30s}: {v:.4f}")

    if distributed:
        dist.destroy_process_group()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=str, default="configs/hyperparams.yaml")
    parser.add_argument("--distributed", action="store_true")
    args = parser.parse_args()

    with open(args.config, "r") as f:
        config = yaml.safe_load(f)

    if args.distributed:
        config.setdefault("gpu", {})["distributed"] = True

    train(config)
