"""
Market Data Ingestion DAG
Runs every 15 minutes during market hours to pull tick data from exchange APIs,
validate, normalize to OHLCV, and store in S3 data lake (Parquet format).
"""
from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.providers.amazon.aws.hooks.s3 import S3Hook

default_args = {
    "owner": "quant-platform",
    "depends_on_past": False,
    "email_on_failure": True,
    "email": ["alerts@platform.internal"],
    "retries": 3,
    "retry_delay": timedelta(minutes=2),
}

dag = DAG(
    dag_id="market_data_ingestion",
    default_args=default_args,
    description="Ingest tick-level market data from exchanges",
    schedule_interval="*/15 9-16 * * 1-5",  # Every 15 min, market hours, Mon-Fri
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["data", "market", "ingestion"],
)


def extract_tick_data(**context):
    """Pull raw tick data from exchange API."""
    import requests
    import json

    symbols = ["AAPL", "GOOGL", "MSFT", "AMZN", "META"]
    execution_date = context["execution_date"]

    all_ticks = []
    for symbol in symbols:
        # In production: replace with actual exchange API (FIX protocol / WebSocket)
        response = requests.get(
            f"https://api.exchange.example/v1/ticks",
            params={
                "symbol": symbol,
                "start": execution_date.isoformat(),
                "end": (execution_date + timedelta(minutes=15)).isoformat(),
            },
            headers={"Authorization": f"Bearer {context['var']['value']['EXCHANGE_API_KEY']}"},
            timeout=30,
        )
        response.raise_for_status()
        ticks = response.json()["data"]
        all_ticks.extend(ticks)

    context["ti"].xcom_push(key="raw_ticks", value=json.dumps(all_ticks))
    return len(all_ticks)


def validate_ticks(**context):
    """Schema validation, null checks, timestamp ordering."""
    import json
    import pandas as pd

    raw_ticks = json.loads(context["ti"].xcom_pull(key="raw_ticks"))
    df = pd.DataFrame(raw_ticks)

    # Schema validation
    required_columns = ["symbol", "timestamp", "price", "volume", "bid", "ask"]
    missing = set(required_columns) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    # Null check
    null_pct = df[required_columns].isnull().mean()
    if (null_pct > 0.001).any():
        raise ValueError(f"High null rate detected: {null_pct[null_pct > 0.001].to_dict()}")

    # Price outlier check (> 5 sigma)
    for symbol in df["symbol"].unique():
        mask = df["symbol"] == symbol
        prices = df.loc[mask, "price"]
        mean, std = prices.mean(), prices.std()
        outliers = ((prices - mean).abs() > 5 * std).sum()
        if outliers > 0:
            print(f"WARNING: {outliers} price outliers for {symbol}")

    # Timestamp ordering
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values(["symbol", "timestamp"])

    context["ti"].xcom_push(key="validated_ticks", value=df.to_json())
    return f"Validated {len(df)} ticks"


def transform_to_ohlcv(**context):
    """Aggregate ticks into OHLCV bars."""
    import pandas as pd

    df = pd.read_json(context["ti"].xcom_pull(key="validated_ticks"))
    df["timestamp"] = pd.to_datetime(df["timestamp"])

    ohlcv = (
        df.groupby(["symbol", pd.Grouper(key="timestamp", freq="1min")])
        .agg(
            open=("price", "first"),
            high=("price", "max"),
            low=("price", "min"),
            close=("price", "last"),
            volume=("volume", "sum"),
            vwap=("price", lambda x: (x * df.loc[x.index, "volume"]).sum() / df.loc[x.index, "volume"].sum()),
            tick_count=("price", "count"),
            avg_spread=("bid", lambda x: (df.loc[x.index, "ask"] - x).mean()),
        )
        .reset_index()
    )

    context["ti"].xcom_push(key="ohlcv_data", value=ohlcv.to_json())
    return f"Generated {len(ohlcv)} OHLCV bars"


def store_to_s3(**context):
    """Write Parquet to S3, partitioned by date/symbol."""
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq
    import io

    ohlcv = pd.read_json(context["ti"].xcom_pull(key="ohlcv_data"))
    execution_date = context["execution_date"]

    s3_hook = S3Hook(aws_conn_id="aws_default")

    for symbol in ohlcv["symbol"].unique():
        symbol_data = ohlcv[ohlcv["symbol"] == symbol]
        table = pa.Table.from_pandas(symbol_data)

        buffer = io.BytesIO()
        pq.write_table(table, buffer)
        buffer.seek(0)

        s3_key = (
            f"raw/year={execution_date.year}"
            f"/month={execution_date.month:02d}"
            f"/day={execution_date.day:02d}"
            f"/symbol={symbol}"
            f"/ticks_{execution_date.strftime('%Y%m%d_%H%M')}.parquet"
        )

        s3_hook.load_bytes(
            buffer.getvalue(),
            key=s3_key,
            bucket_name="mlops-data-lake",
            replace=True,
        )

    return f"Stored {len(ohlcv)} records to S3"


# ── DAG Tasks ────────────────────────────────────────────────

extract = PythonOperator(task_id="extract_tick_data", python_callable=extract_tick_data, dag=dag)
validate = PythonOperator(task_id="validate_ticks", python_callable=validate_ticks, dag=dag)
transform = PythonOperator(task_id="transform_to_ohlcv", python_callable=transform_to_ohlcv, dag=dag)
store = PythonOperator(task_id="store_to_s3", python_callable=store_to_s3, dag=dag)

extract >> validate >> transform >> store
