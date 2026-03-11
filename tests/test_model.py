"""
Tests for model training and inference.
"""
import numpy as np
import torch
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "training"))


class TestAlphaTransformer:
    """Test the AlphaTransformer model."""

    def test_model_output_shape(self):
        from src.train_pytorch import AlphaTransformer

        model = AlphaTransformer(d_features=10, d_model=64, nhead=4, num_layers=2)
        x = torch.randn(8, 60, 10)  # batch=8, seq_len=60, features=10
        output = model(x)
        assert output.shape == (8, 1)

    def test_output_range(self):
        from src.train_pytorch import AlphaTransformer

        model = AlphaTransformer(d_features=10, d_model=64, nhead=4, num_layers=2)
        x = torch.randn(32, 60, 10)
        output = model(x)

        # Output should be in [-1, 1] due to tanh
        assert output.min() >= -1.0
        assert output.max() <= 1.0

    def test_model_deterministic(self):
        from src.train_pytorch import AlphaTransformer

        model = AlphaTransformer(d_features=10, d_model=64, nhead=4, num_layers=2)
        model.eval()

        x = torch.randn(4, 60, 10)
        with torch.no_grad():
            out1 = model(x)
            out2 = model(x)
        assert torch.allclose(out1, out2)

    def test_gradient_flow(self):
        from src.train_pytorch import AlphaTransformer

        model = AlphaTransformer(d_features=10, d_model=64, nhead=4, num_layers=2)
        x = torch.randn(4, 60, 10)
        y = torch.randn(4, 1)

        output = model(x)
        loss = torch.nn.MSELoss()(output, y)
        loss.backward()

        # Check gradients exist and are not zero
        for name, param in model.named_parameters():
            if param.requires_grad:
                assert param.grad is not None, f"No gradient for {name}"


class TestFinancialMetrics:
    """Test financial evaluation metrics."""

    def test_sharpe_ratio(self):
        from src.train_pytorch import calculate_sharpe_ratio

        # Positive returns should give positive Sharpe
        returns = np.array([0.01, 0.02, 0.01, 0.03, 0.01])
        assert calculate_sharpe_ratio(returns, annualize=False) > 0

        # Negative returns should give negative Sharpe
        returns_neg = np.array([-0.01, -0.02, -0.01, -0.03, -0.01])
        assert calculate_sharpe_ratio(returns_neg, annualize=False) < 0

    def test_max_drawdown(self):
        from src.train_pytorch import calculate_max_drawdown

        cumulative = np.array([100, 110, 105, 95, 108, 115])
        mdd = calculate_max_drawdown(cumulative)
        assert mdd < 0  # Drawdown should be negative
        assert mdd >= -1.0  # Cannot lose more than 100%

    def test_hit_rate(self):
        from src.train_pytorch import calculate_hit_rate

        predicted = np.array([0.1, -0.2, 0.3, -0.1, 0.5])
        actual = np.array([0.05, -0.1, 0.2, 0.1, 0.3])
        hit_rate = calculate_hit_rate(predicted, actual)

        assert 0 <= hit_rate <= 1
        # 4 out of 5 correct directions
        assert hit_rate == 0.8

    def test_information_coefficient(self):
        from src.train_pytorch import calculate_information_coefficient

        # Perfect correlation
        predicted = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        actual = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        ic = calculate_information_coefficient(predicted, actual)
        assert abs(ic - 1.0) < 0.01

        # No correlation
        np.random.seed(42)
        random_pred = np.random.randn(1000)
        random_actual = np.random.randn(1000)
        ic_random = calculate_information_coefficient(random_pred, random_actual)
        assert abs(ic_random) < 0.1  # Should be near zero
