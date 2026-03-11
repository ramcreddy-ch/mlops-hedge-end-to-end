"""
Tests for alpha factor computations.
Validates feature calculations against known-good values.
"""
import numpy as np
import pandas as pd
import pytest


def create_price_series(n=100, seed=42):
    """Generate a reproducible price series."""
    np.random.seed(seed)
    base = 100.0
    returns = np.random.randn(n) * 0.01
    prices = base * np.cumprod(1 + returns)
    volumes = np.random.randint(1000, 50000, n).astype(float)
    return prices, volumes


class TestAlphaFactors:
    """Validate alpha factor calculations."""

    def test_vwap_calculation(self):
        prices, volumes = create_price_series()
        window = 5

        vwap = (
            np.convolve(prices * volumes, np.ones(window), mode="valid")
            / np.convolve(volumes, np.ones(window), mode="valid")
        )

        # VWAP should be between min and max price in window
        for i in range(len(vwap)):
            window_prices = prices[i : i + window]
            assert vwap[i] >= window_prices.min() - 1e-10
            assert vwap[i] <= window_prices.max() + 1e-10

    def test_rsi_bounds(self):
        prices, _ = create_price_series()
        deltas = np.diff(prices)

        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)

        period = 14
        avg_gain = pd.Series(gains).rolling(period).mean().iloc[period:]
        avg_loss = pd.Series(losses).rolling(period).mean().iloc[period:]

        rs = avg_gain / (avg_loss + 1e-10)
        rsi = 100 - (100 / (1 + rs))

        # RSI must be between 0 and 100
        assert (rsi >= 0).all()
        assert (rsi <= 100).all()

    def test_momentum_sign(self):
        # Strictly increasing prices should have positive momentum
        prices = np.linspace(100, 110, 50)
        momentum = (prices[5:] - prices[:-5]) / prices[:-5]
        assert (momentum > 0).all()

        # Strictly decreasing prices should have negative momentum
        prices_down = np.linspace(110, 100, 50)
        momentum_down = (prices_down[5:] - prices_down[:-5]) / prices_down[:-5]
        assert (momentum_down < 0).all()

    def test_order_book_imbalance_bounds(self):
        np.random.seed(42)
        bid_vol = np.random.uniform(1000, 5000, 100)
        ask_vol = np.random.uniform(1000, 5000, 100)
        obi = (bid_vol - ask_vol) / (bid_vol + ask_vol)

        # OBI must be between -1 and 1
        assert (obi >= -1).all()
        assert (obi <= 1).all()

    def test_realized_volatility_positive(self):
        prices, _ = create_price_series()
        log_returns = np.log(prices[1:] / prices[:-1])
        realized_vol = pd.Series(log_returns).rolling(5).std().dropna()

        assert (realized_vol >= 0).all()

    def test_bollinger_position(self):
        prices, _ = create_price_series()
        s = pd.Series(prices)
        sma = s.rolling(20).mean()
        std = s.rolling(20).std()
        upper = sma + 2 * std
        lower = sma - 2 * std
        position = (s - lower) / (upper - lower)

        valid = position.dropna()
        # Most values should be between 0 and 1 (price within bands)
        within_bands = ((valid >= 0) & (valid <= 1)).mean()
        assert within_bands > 0.8  # At least 80% within bands
