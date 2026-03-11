"""
Market Regime Drift Detection
Monitors feature distribution changes using PSI and KS-test.
Exposes drift metrics to Prometheus for alerting.
"""
import numpy as np
from scipy import stats
from prometheus_client import Gauge, start_http_server
import logging

logger = logging.getLogger(__name__)

regime_drift_score = Gauge(
    'market_regime_drift_score',
    'Population Stability Index for feature drift',
    ['feature_name']
)


def calculate_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index — quantifies distribution shift."""
    expected_hist, bin_edges = np.histogram(expected, bins=bins)
    actual_hist, _ = np.histogram(actual, bins=bin_edges)

    expected_pct = (expected_hist + 1) / (len(expected) + bins)
    actual_pct = (actual_hist + 1) / (len(actual) + bins)

    psi = np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct))
    return float(psi)


def detect_regime_shift(
    reference_features: dict,
    current_features: dict,
    psi_threshold: float = 0.2,
) -> dict:
    """
    Compare current vs training feature distributions.
    PSI > 0.1 = moderate shift, > 0.2 = significant regime change.
    """
    alerts = {}
    for feature_name in reference_features:
        psi = calculate_psi(
            reference_features[feature_name],
            current_features[feature_name],
        )
        regime_drift_score.labels(feature_name=feature_name).set(psi)

        if psi > psi_threshold:
            ks_stat, p_value = stats.ks_2samp(
                reference_features[feature_name],
                current_features[feature_name],
            )
            alerts[feature_name] = {
                "psi": round(psi, 4),
                "ks_statistic": round(ks_stat, 4),
                "p_value": round(p_value, 6),
                "action": "RETRAIN" if psi > 0.25 else "MONITOR",
            }
            logger.warning(f"Regime shift detected on {feature_name}: PSI={psi:.4f}")

    return alerts


if __name__ == "__main__":
    # Start Prometheus metrics endpoint
    start_http_server(9090)
    logger.info("Drift detection metrics server started on :9090")
