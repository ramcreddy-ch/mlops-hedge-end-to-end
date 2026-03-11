"""
Alpha Feature Engineering DAG
Computes financial alpha features (VWAP, momentum, RSI, order-book imbalance,
realized volatility) from raw tick data for model training and serving.
"""
from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator

default_args = {
    "owner": "quant-platform",
    "depends_on_past": True,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

dag = DAG(
    dag_id="alpha_feature_engineering",
    default_args=default_args,
    description="Compute alpha factors from raw market data",
    schedule_interval="0 17 * * 1-5",  # Daily after market close
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["features", "alpha", "engineering"],
)


def load_daily_data(**context):
    """Load day's OHLCV data from S3."""
    import pandas as pd
    import boto3

    execution_date = context["execution_date"]
    s3 = boto3.client("s3")

    prefix = (
        f"raw/year={execution_date.year}"
        f"/month={execution_date.month:02d}"
        f"/day={execution_date.day:02d}/"
    )

    response = s3.list_objects_v2(Bucket="mlops-data-lake", Prefix=prefix)
    dfs = []
    for obj in response.get("Contents", []):
        body = s3.get_object(Bucket="mlops-data-lake", Key=obj["Key"])["Body"]
        df = pd.read_parquet(body)
        dfs.append(df)

    combined = pd.concat(dfs, ignore_index=True)
    combined["timestamp"] = pd.to_datetime(combined["timestamp"])
    combined = combined.sort_values(["symbol", "timestamp"])

    context["ti"].xcom_push(key="daily_data", value=combined.to_json())
    return f"Loaded {len(combined)} records"


def compute_alpha_features(**context):
    """Compute all alpha features using Pandas."""
    import pandas as pd
    import numpy as np

    df = pd.read_json(context["ti"].xcom_pull(key="daily_data"))
    df["timestamp"] = pd.to_datetime(df["timestamp"])

    features_list = []
    for symbol in df["symbol"].unique():
        sdf = df[df["symbol"] == symbol].copy().sort_values("timestamp")

        # VWAP (Volume-Weighted Average Price)
        sdf["vwap_5m"] = (
            (sdf["close"] * sdf["volume"]).rolling(5).sum()
            / sdf["volume"].rolling(5).sum()
        )
        sdf["vwap_15m"] = (
            (sdf["close"] * sdf["volume"]).rolling(15).sum()
            / sdf["volume"].rolling(15).sum()
        )

        # Momentum (Rate of Change)
        sdf["momentum_5m"] = sdf["close"].pct_change(5)
        sdf["momentum_30m"] = sdf["close"].pct_change(30)
        sdf["momentum_1h"] = sdf["close"].pct_change(60)

        # RSI (Relative Strength Index)
        delta = sdf["close"].diff()
        gain = delta.where(delta > 0, 0).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / loss.replace(0, np.nan)
        sdf["rsi_14"] = 100 - (100 / (1 + rs))

        # Order-Book Imbalance
        if "bid" in sdf.columns and "ask" in sdf.columns:
            bid_vol = sdf.get("bid_volume", sdf["volume"] * 0.5)
            ask_vol = sdf.get("ask_volume", sdf["volume"] * 0.5)
            sdf["order_book_imbalance"] = (bid_vol - ask_vol) / (bid_vol + ask_vol + 1e-8)

        # Realized Volatility
        log_returns = np.log(sdf["close"] / sdf["close"].shift(1))
        sdf["realized_volatility_5m"] = log_returns.rolling(5).std() * np.sqrt(252 * 390)
        sdf["realized_volatility_15m"] = log_returns.rolling(15).std() * np.sqrt(252 * 390)
        sdf["realized_volatility_1h"] = log_returns.rolling(60).std() * np.sqrt(252 * 390)

        # Bid-Ask Spread
        if "bid" in sdf.columns and "ask" in sdf.columns:
            mid = (sdf["bid"] + sdf["ask"]) / 2
            sdf["bid_ask_spread"] = ((sdf["ask"] - sdf["bid"]) / mid).rolling(5).mean()

        # MACD
        ema12 = sdf["close"].ewm(span=12).mean()
        ema26 = sdf["close"].ewm(span=26).mean()
        sdf["macd"] = ema12 - ema26
        sdf["macd_signal"] = sdf["macd"].ewm(span=9).mean()

        # Bollinger Band Position
        sma20 = sdf["close"].rolling(20).mean()
        std20 = sdf["close"].rolling(20).std()
        upper = sma20 + 2 * std20
        lower = sma20 - 2 * std20
        sdf["bollinger_position"] = (sdf["close"] - lower) / (upper - lower + 1e-8)

        features_list.append(sdf)

    features_df = pd.concat(features_list, ignore_index=True)
    features_df["event_timestamp"] = features_df["timestamp"]

    context["ti"].xcom_push(key="alpha_features", value=features_df.to_json())
    return f"Computed {len(features_df)} feature rows"


def store_features(**context):
    """Store computed features to S3 feature store."""
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq
    import boto3
    import io

    features = pd.read_json(context["ti"].xcom_pull(key="alpha_features"))
    execution_date = context["execution_date"]

    table = pa.Table.from_pandas(features)
    buffer = io.BytesIO()
    pq.write_table(table, buffer)
    buffer.seek(0)

    s3_key = (
        f"features/year={execution_date.year}"
        f"/month={execution_date.month:02d}"
        f"/day={execution_date.day:02d}"
        f"/alpha_features.parquet"
    )

    s3 = boto3.client("s3")
    s3.put_object(
        Bucket="mlops-data-lake",
        Key=s3_key,
        Body=buffer.getvalue(),
    )
    return f"Stored features to s3://mlops-data-lake/{s3_key}"


# ── DAG Tasks ────────────────────────────────────────────────

load = PythonOperator(task_id="load_daily_data", python_callable=load_daily_data, dag=dag)
compute = PythonOperator(task_id="compute_alpha_features", python_callable=compute_alpha_features, dag=dag)
store = PythonOperator(task_id="store_features", python_callable=store_features, dag=dag)

load >> compute >> store
