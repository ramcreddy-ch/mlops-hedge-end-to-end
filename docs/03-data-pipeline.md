# 📊 Chapter 3: Data Pipeline

> Ingest tick-level market data from exchanges, engineer alpha features using Pandas, and version-control datasets with DVC.

---

## 📖 What You'll Learn

| Level | Topics |
|-------|--------|
| 🟢 **Beginner** | What is a data pipeline, ETL concepts, Parquet files, Apache Airflow basics |
| 🟡 **Intermediate** | DAG design, feature engineering, DVC versioning, data quality checks |
| 🔴 **Advanced** | Point-in-time correct features, feature stores, backfill strategies, schema evolution |

---

## 🟢 Beginner: What is a Data Pipeline?

A **data pipeline** is a series of automated steps that collect, clean, transform, and store data. In our platform:

```
Raw Market Data → Clean → Transform → Store → Version
(ticks)           (validate)  (features)  (S3)     (DVC)
```

### Key Concepts

| Concept | Definition | Our Implementation |
|---------|-----------|-------------------|
| **ETL** | Extract, Transform, Load — the pattern for moving data | Airflow DAGs orchestrate each step |
| **DAG** | Directed Acyclic Graph — a workflow with dependencies | Airflow represents pipelines as DAGs |
| **Tick data** | Every individual trade/quote from an exchange | Price, volume, bid, ask at millisecond granularity |
| **OHLCV** | Open, High, Low, Close, Volume — aggregated bars | 1-minute bars computed from raw ticks |
| **Parquet** | Columnar file format optimized for analytics | 10x faster reads and 80% smaller than CSV |
| **Partition** | Splitting data by date/symbol for fast queries | `s3://bucket/year=2024/month=03/symbol=AAPL/` |

### Why Apache Airflow?

| Feature | Why It Matters for Finance |
|---------|---------------------------|
| **Scheduler** | Runs DAGs on a cron schedule (every 15 min during market hours) |
| **Task dependencies** | Ensures features are computed AFTER data validation passes |
| **Retry logic** | Auto-retries on exchange API timeout (common during high volatility) |
| **Alerting** | Emails team if ingestion fails — you can't trade on stale data |
| **Backfill** | Can re-run historical date ranges to rebuild feature datasets |
| **Web UI** | Visual monitoring of pipeline runs and task status |

---

## 🔄 Pipeline Architecture

```mermaid
graph TB
    subgraph "📊 DAG 1: Market Data Ingestion (Every 15 min)"
        A[🏦 Exchange API] -->|REST / WebSocket| B[Extract Raw Ticks]
        B --> C[Validate Schema & Quality]
        C --> D[Transform to OHLCV]
        D --> E[Store to S3 Parquet]
        E --> F[Update DVC Tracking]
    end

    subgraph "🧮 DAG 2: Feature Engineering (Daily 5 PM)"
        G[Load Day's OHLCV from S3] --> H[Compute Alpha Features]
        H --> I[Store Features to S3]
        I --> J[Materialize to Feature Store]
    end

    subgraph "📦 Storage"
        E --> K[S3: raw/year=YYYY/month=MM/day=DD/symbol=SYM/]
        I --> L[S3: features/year=YYYY/month=MM/day=DD/]
        J --> M[Feast: Online Store - Redis/DynamoDB]
        J --> N[Feast: Offline Store - S3]
    end

    subgraph "🔖 Versioning"
        F --> O[Git + DVC]
    end
```

---

## 📥 DAG 1: Market Data Ingestion

**File:** `data-pipeline/dags/market_data_ingestion_dag.py`

**Schedule:** Every 15 minutes, Monday-Friday, 9:30 AM - 4:00 PM ET (US market hours)

### Pipeline Steps

#### Step 1: Extract — Pull Tick Data

```python
def extract_tick_data(**context):
    """
    Pull raw tick data from exchange API.

    In production environments, this would connect to:
    - FIX Protocol (Financial Information eXchange) for real-time feeds
    - WebSocket feeds from exchanges (NYSE, NASDAQ, CME)
    - Market data vendors (Bloomberg B-PIPE, Refinitiv Elektron)

    For this implementation, we use a REST API pattern.
    """
    symbols = ["AAPL", "GOOGL", "MSFT", "AMZN", "META"]
    execution_date = context["execution_date"]

    all_ticks = []
    for symbol in symbols:
        response = requests.get(
            f"https://api.exchange.example/v1/ticks",
            params={
                "symbol": symbol,
                "start": execution_date.isoformat(),
                "end": (execution_date + timedelta(minutes=15)).isoformat(),
            },
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=30,
        )
        response.raise_for_status()
        all_ticks.extend(response.json()["data"])

    return len(all_ticks)  # Airflow logs this as task output
```

#### Step 2: Validate — Quality Checks

```python
def validate_ticks(**context):
    """
    Data quality is critical in finance.
    A single bad data point can cause a model to generate
    a catastrophically wrong trading signal.
    """
    df = pd.DataFrame(raw_ticks)

    # 1. Schema validation — ensure all expected columns exist
    required_columns = ["symbol", "timestamp", "price", "volume", "bid", "ask"]
    missing = set(required_columns) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    # 2. Null check — financial data should have < 0.1% nulls
    null_pct = df[required_columns].isnull().mean()
    if (null_pct > 0.001).any():
        raise ValueError(f"Null rate too high: {null_pct[null_pct > 0.001]}")

    # 3. Price outlier detection — flag prices > 5 standard deviations
    for symbol in df["symbol"].unique():
        prices = df.loc[df["symbol"] == symbol, "price"]
        mean, std = prices.mean(), prices.std()
        outliers = ((prices - mean).abs() > 5 * std).sum()
        if outliers > 0:
            logger.warning(f"{outliers} price outliers for {symbol}")

    # 4. Timestamp ordering — ticks must be chronologically ordered
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    if not df.groupby("symbol")["timestamp"].is_monotonic_increasing.all():
        logger.warning("Timestamps not monotonically increasing — resorting")
        df = df.sort_values(["symbol", "timestamp"])

    # 5. Bid-ask validity — bid must always be less than ask
    if (df["bid"] >= df["ask"]).any():
        invalid_count = (df["bid"] >= df["ask"]).sum()
        logger.error(f"{invalid_count} records with bid >= ask — removing")
        df = df[df["bid"] < df["ask"]]

    return f"Validated {len(df)} ticks, removed {len(raw_ticks) - len(df)} invalid"
```

#### Step 3: Transform — Aggregate to OHLCV

```python
def transform_to_ohlcv(**context):
    """
    Aggregate individual ticks into 1-minute OHLCV bars.

    OHLCV = Open, High, Low, Close, Volume
    This is the standard format used by all trading systems.
    """
    ohlcv = (
        df.groupby(["symbol", pd.Grouper(key="timestamp", freq="1min")])
        .agg(
            open=("price", "first"),      # First trade price in the minute
            high=("price", "max"),        # Highest price in the minute
            low=("price", "min"),         # Lowest price in the minute
            close=("price", "last"),      # Last trade price in the minute
            volume=("volume", "sum"),     # Total shares traded
            vwap=("price", lambda x: ...), # Volume-weighted average price
            tick_count=("price", "count"), # Number of trades
            avg_spread=...,               # Average bid-ask spread
        )
        .reset_index()
    )
    return f"Generated {len(ohlcv)} OHLCV bars"
```

#### Step 4: Store — Write to S3

```python
def store_to_s3(**context):
    """
    Write Parquet files partitioned by date and symbol.

    Partitioning strategy:
    s3://mlops-data-lake/raw/year=2024/month=03/day=15/symbol=AAPL/
        ticks_20240315_0930.parquet

    This partitioning allows efficient reads:
    - Query one symbol: read only that symbol's directory
    - Query one day: read only that day's directory
    - Typical training dataset: read 3 months across 5 symbols
    """
    for symbol in ohlcv["symbol"].unique():
        s3_key = (
            f"raw/year={date.year}/month={date.month:02d}"
            f"/day={date.day:02d}/symbol={symbol}/"
            f"ticks_{date.strftime('%Y%m%d_%H%M')}.parquet"
        )
        s3_hook.load_bytes(buffer, key=s3_key, bucket_name="mlops-data-lake")
```

### DAG Task Dependencies

```python
# Tasks execute in strict order — each depends on the previous
extract >> validate >> transform >> store
```

```
[Extract Ticks] ──→ [Validate Quality] ──→ [Transform OHLCV] ──→ [Store to S3]
     15 sec              5 sec                 10 sec                3 sec
```

---

## 🧮 DAG 2: Alpha Feature Engineering

**File:** `data-pipeline/dags/alpha_feature_engineering_dag.py`

**Schedule:** Daily at 5:00 PM ET after market close

### What are Alpha Features?

**Alpha features** are numerical indicators that may predict future price movements. The word "alpha" comes from finance: alpha = return above the market benchmark.

| Feature | What It Measures | Formula (Simplified) | Why It's Predictive |
|---------|-----------------|---------------------|---------------------|
| **VWAP** | Average price weighted by volume | Σ(Price × Volume) / Σ(Volume) | Institutional traders target VWAP — prices revert toward it |
| **Momentum** | Rate of price change | (Price_now - Price_n_ago) / Price_n_ago | Trending stocks tend to continue trending (momentum effect) |
| **RSI** | Overbought/oversold indicator | 100 - 100/(1 + AvgGain/AvgLoss) | Extreme RSI values (>70, <30) often precede reversals |
| **Order Book Imbalance** | Buy vs sell pressure | (BidVol - AskVol) / (BidVol + AskVol) | More buyers than sellers → price likely to rise |
| **Realized Volatility** | Actual price movement | StdDev(log returns) × √252 | High volatility indicates uncertainty — opportunities and risk |
| **Bid-Ask Spread** | Trading cost / liquidity | (Ask - Bid) / MidPrice | Wide spreads indicate low liquidity, potential price gaps |
| **MACD** | Trend direction and momentum | EMA(12) - EMA(26) | Crossovers signal trend changes |
| **Bollinger Position** | Price relative to normal range | (Price - LowerBand) / (UpperBand - LowerBand) | Values near 0 or 1 indicate extremes |

### Feature Computation Code

```python
def compute_alpha_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute all alpha features from OHLCV data.
    Each feature is computed per-symbol to avoid cross-contamination.
    """
    features = []
    for symbol in df["symbol"].unique():
        sdf = df[df["symbol"] == symbol].copy().sort_values("timestamp")

        # === VWAP (Volume-Weighted Average Price) ===
        # Institutional benchmark — prices tend to revert toward VWAP
        sdf["vwap_5m"] = (
            (sdf["close"] * sdf["volume"]).rolling(5).sum()
            / sdf["volume"].rolling(5).sum()
        )
        sdf["vwap_15m"] = (
            (sdf["close"] * sdf["volume"]).rolling(15).sum()
            / sdf["volume"].rolling(15).sum()
        )

        # === Momentum (Rate of Change) ===
        # Measures trend strength over different windows
        sdf["momentum_5m"] = sdf["close"].pct_change(5)
        sdf["momentum_30m"] = sdf["close"].pct_change(30)
        sdf["momentum_1h"] = sdf["close"].pct_change(60)

        # === RSI (Relative Strength Index) ===
        # Oscillator between 0-100. >70 = overbought, <30 = oversold
        delta = sdf["close"].diff()
        gain = delta.where(delta > 0, 0).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / loss.replace(0, np.nan)
        sdf["rsi_14"] = 100 - (100 / (1 + rs))

        # === Order-Book Imbalance ===
        # Range: [-1, +1]. Positive = more buyers, Negative = more sellers
        sdf["order_book_imbalance"] = (
            (sdf["bid_volume"] - sdf["ask_volume"])
            / (sdf["bid_volume"] + sdf["ask_volume"] + 1e-8)
        )

        # === Realized Volatility ===
        # Annualized volatility from log returns
        log_returns = np.log(sdf["close"] / sdf["close"].shift(1))
        sdf["realized_volatility_5m"] = log_returns.rolling(5).std() * np.sqrt(252 * 390)
        sdf["realized_volatility_15m"] = log_returns.rolling(15).std() * np.sqrt(252 * 390)

        # === MACD (Moving Average Convergence Divergence) ===
        ema12 = sdf["close"].ewm(span=12).mean()
        ema26 = sdf["close"].ewm(span=26).mean()
        sdf["macd"] = ema12 - ema26
        sdf["macd_signal"] = sdf["macd"].ewm(span=9).mean()

        # === Bollinger Band Position ===
        # 0 = at lower band, 1 = at upper band
        sma20 = sdf["close"].rolling(20).mean()
        std20 = sdf["close"].rolling(20).std()
        sdf["bollinger_position"] = (
            (sdf["close"] - (sma20 - 2 * std20))
            / ((sma20 + 2 * std20) - (sma20 - 2 * std20) + 1e-8)
        )

        features.append(sdf)

    return pd.concat(features, ignore_index=True)
```

---

## 🔖 DVC — Dataset Version Control

### What is DVC?

**DVC** (Data Version Control) solves a fundamental problem: **Git can't handle large files**. A single day of tick data can be 500MB+. DVC stores the large files in S3 and tracks only a small metadata file (`.dvc`) in git.

```
Git tracks:    data/features_v2.parquet.dvc  (200 bytes)
S3 stores:     s3://mlops-data-lake/dvc-store/xxhash  (500 MB)
```

### Why DVC? (The Reproducibility Problem)

Without DVC:
> "We can't reproduce the results from model v2.1 because we overwrote the training data when we added Q2 data."

With DVC:
> "Model v2.1 was trained on dataset tagged `v2.1-training-data`. Run `git checkout v2.1 && dvc checkout` to get the exact same data."

### DVC Workflow

```bash
# Initial setup (one-time)
dvc init
dvc remote add -d s3remote s3://mlops-data-lake/dvc-store

# Track a new dataset
dvc add data/features_v2.parquet
git add data/features_v2.parquet.dvc .gitignore
git commit -m "feat: add Q1 2024 features (v2)"
dvc push                          # Upload to S3

# Reproduce a historical dataset for debugging
git checkout v1.0                 # Checkout old code
dvc checkout                      # Download matching data from S3
# Now data/ contains the exact dataset used for model v1.0
```

### DVC Configuration

```yaml
# data-pipeline/dvc/.dvc/config
[core]
    remote = s3remote
    autostage = true

[remote "s3remote"]
    url = s3://mlops-data-lake/dvc-store
    region = us-east-1
```

---

## ✅ Data Quality Checks

Automated quality gates that run on every ingestion:

| Check | Threshold | Action on Failure | Why This Matters |
|-------|-----------|-------------------|------------------|
| **Missing values** | < 0.1% per column | Fill forward, alert | Missing prices → wrong feature calculations |
| **Timestamp gaps** | < 30 seconds | Log warning | Gaps during trading hours indicate feed issues |
| **Price outliers** | > 5σ from rolling mean | Flag for review | Fat-finger trades or exchange glitches |
| **Volume spikes** | > 10x rolling median | Validate against exchange | Could be legitimate (earnings) or erroneous |
| **Schema drift** | Exact column match | Fail pipeline | New columns must be handled explicitly |
| **Bid >= Ask** | Never | Remove record | Crossed market — data corruption |
| **Duplicate timestamps** | 0 duplicates per symbol | Deduplicate | Exchange replays can cause duplicates |

---

## 🔴 Advanced: Feature Store (Feast)

### Why a Feature Store?

The **train-serve skew** problem:

| Problem | Example | Feature Store Solution |
|---------|---------|----------------------|
| **Train-serve skew** | Features computed differently in training vs serving | Single feature definition used everywhere |
| **Point-in-time leakage** | Using tomorrow's volume to predict today's price | Feast enforces temporal joins |
| **Feature duplication** | 3 teams computing VWAP differently | Central feature registry |
| **Serving latency** | Computing features at request time is too slow | Pre-materialized online store (sub-ms reads) |

### Feast Configuration

```python
from feast import Entity, Feature, FeatureView, FileSource, ValueType
from datetime import timedelta

# Entity: what we're making predictions for
symbol = Entity(
    name="symbol",
    value_type=ValueType.STRING,
    description="Trading symbol (e.g., AAPL, GOOGL)",
)

# Feature view: a group of related features with shared schema
market_features = FeatureView(
    name="market_features",
    entities=["symbol"],
    ttl=timedelta(hours=1),
    features=[
        Feature(name="vwap_5m", dtype=ValueType.FLOAT),
        Feature(name="momentum_1h", dtype=ValueType.FLOAT),
        Feature(name="rsi_14", dtype=ValueType.FLOAT),
        Feature(name="order_book_imbalance", dtype=ValueType.FLOAT),
        Feature(name="realized_volatility_15m", dtype=ValueType.FLOAT),
        # ... all 10 features
    ],
    online=True,    # Materialize to online store for real-time serving
    batch_source=FileSource(
        path="s3://mlops-data-lake/features/",
        event_timestamp_column="event_timestamp",
    ),
)
```

### Online vs Offline Feature Retrieval

```python
# TRAINING: Offline retrieval (batch, point-in-time correct)
training_df = feature_store.get_historical_features(
    entity_df=trades_df,           # DataFrame with symbol + timestamp
    features=[
        "market_features:vwap_5m",
        "market_features:momentum_1h",
        "market_features:rsi_14",
    ],
).to_df()

# SERVING: Online retrieval (real-time, sub-millisecond)
features = feature_store.get_online_features(
    features=["market_features:vwap_5m", "market_features:rsi_14"],
    entity_rows=[{"symbol": "AAPL"}],
).to_dict()
```

---

## ➡️ Next Chapter

→ [Chapter 4: Model Training](04-model-training.md) — Train alpha signal models with PyTorch, TensorFlow, XGBoost, and track experiments with MLflow.
