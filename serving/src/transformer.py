"""
KServe Transformer for market data pre/post-processing.
Fetches real-time features from Feast online store.
"""
import kserve
import numpy as np
import logging

logger = logging.getLogger(__name__)


class MarketDataTransformer(kserve.Model):
    """Pre-processes raw market ticks into model-ready feature vectors."""

    def __init__(self, name: str):
        super().__init__(name)
        self.ready = False
        self.feature_names = [
            "vwap_5m", "vwap_15m", "momentum_1h", "rsi_14",
            "order_book_imbalance", "realized_volatility_5m",
            "realized_volatility_15m", "bid_ask_spread",
            "macd", "bollinger_position",
        ]

    def load(self):
        """Initialize feature store connection."""
        try:
            from feast import FeatureStore
            self.feature_store = FeatureStore(repo_path="/feature_repo")
        except Exception:
            logger.warning("Feast not available, using passthrough mode")
            self.feature_store = None
        self.ready = True

    def preprocess(self, inputs: dict, headers: dict = None) -> dict:
        """Fetch features and build input tensor."""
        if "instances" in inputs:
            return inputs

        symbol = inputs.get("symbol", "AAPL")
        timestamp = inputs.get("timestamp")

        if self.feature_store:
            features = self.feature_store.get_online_features(
                features=[f"market_features:{f}" for f in self.feature_names],
                entity_rows=[{"symbol": symbol, "timestamp": timestamp}],
            ).to_dict()

            feature_vector = np.array(
                [features[f"market_features__{f}"][0] for f in self.feature_names]
            ).reshape(1, 1, -1)
        else:
            feature_vector = np.zeros((1, 1, len(self.feature_names)))

        return {"instances": feature_vector.tolist()}

    def postprocess(self, response: dict, headers: dict = None) -> dict:
        """Convert model output to trading signal."""
        prediction = response.get("predictions", [[0.0]])[0]
        alpha = float(prediction) if isinstance(prediction, (int, float)) else float(prediction[0])

        return {
            "alpha_signal": alpha,
            "direction": "LONG" if alpha > 0.05 else ("SHORT" if alpha < -0.05 else "NEUTRAL"),
            "confidence": round(abs(alpha), 4),
            "model_version": response.get("model_version", "unknown"),
        }


if __name__ == "__main__":
    transformer = MarketDataTransformer("market-data-transformer")
    kserve.ModelServer().start([transformer])
