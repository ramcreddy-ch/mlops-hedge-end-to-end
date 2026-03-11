"""
Tests for data preprocessing and tick normalization.
"""
import numpy as np
import pandas as pd
import pytest


def create_sample_ticks(n=1000):
    """Generate sample tick data for testing."""
    np.random.seed(42)
    timestamps = pd.date_range("2024-01-15 09:30", periods=n, freq="1s")
    base_price = 150.0
    prices = base_price + np.cumsum(np.random.randn(n) * 0.01)

    return pd.DataFrame({
        "symbol": "AAPL",
        "timestamp": timestamps,
        "price": prices,
        "volume": np.random.randint(100, 10000, n),
        "bid": prices - np.random.uniform(0.01, 0.05, n),
        "ask": prices + np.random.uniform(0.01, 0.05, n),
    })


class TestTickNormalization:
    """Tests for tick data preprocessing."""

    def test_no_missing_values(self):
        df = create_sample_ticks()
        assert df.isnull().sum().sum() == 0

    def test_price_positive(self):
        df = create_sample_ticks()
        assert (df["price"] > 0).all()

    def test_bid_less_than_ask(self):
        df = create_sample_ticks()
        assert (df["bid"] < df["ask"]).all()

    def test_volume_positive(self):
        df = create_sample_ticks()
        assert (df["volume"] > 0).all()

    def test_timestamps_sorted(self):
        df = create_sample_ticks()
        df = df.sort_values("timestamp")
        assert df["timestamp"].is_monotonic_increasing

    def test_ohlcv_aggregation(self):
        df = create_sample_ticks()
        df["timestamp"] = pd.to_datetime(df["timestamp"])

        ohlcv = df.groupby(pd.Grouper(key="timestamp", freq="1min")).agg(
            open=("price", "first"),
            high=("price", "max"),
            low=("price", "min"),
            close=("price", "last"),
            volume=("volume", "sum"),
        ).dropna()

        assert (ohlcv["high"] >= ohlcv["low"]).all()
        assert (ohlcv["high"] >= ohlcv["open"]).all()
        assert (ohlcv["high"] >= ohlcv["close"]).all()
        assert (ohlcv["volume"] > 0).all()
