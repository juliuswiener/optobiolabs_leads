"""
Model Pricing Service

Fetches and caches model pricing information from the local API endpoint.
Calculates costs based on token usage.
"""

import logging
import requests
from typing import Dict, Optional, Any
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class ModelPricingService:
    """Service for fetching model pricing and calculating costs."""

    def __init__(self, api_url: str = "http://localhost:5000/api/models/enriched"):
        self.api_url = api_url
        self._pricing_cache: Dict[str, Dict[str, Any]] = {}
        self._cache_timestamp: Optional[datetime] = None
        self._cache_ttl = timedelta(hours=24)  # Cache pricing for 24 hours

    def _fetch_pricing_data(self) -> bool:
        """Fetch pricing data from the API.

        Returns:
            True if successful, False otherwise
        """
        try:
            response = requests.get(self.api_url, timeout=5)
            response.raise_for_status()
            data = response.json()

            # Clear old cache
            self._pricing_cache.clear()

            # Process the data
            if "data" in data and isinstance(data["data"], list):
                for model_info in data["data"]:
                    model_id = model_info.get("id")
                    if model_id:
                        self._pricing_cache[model_id] = {
                            "name": model_info.get("name", ""),
                            "pricing_1m": model_info.get("pricing_1m", {}),
                            "pricing": model_info.get("pricing", {}),
                            "context_length": model_info.get("context_length", 0),
                        }

            self._cache_timestamp = datetime.now()
            logger.info(f"Loaded pricing data for {len(self._pricing_cache)} models")
            return True

        except Exception as e:
            logger.error(f"Failed to fetch model pricing data: {e}")
            return False

    def _ensure_cache(self) -> bool:
        """Ensure pricing cache is loaded and fresh.

        Returns:
            True if cache is available, False otherwise
        """
        # Check if cache needs refresh
        if not self._pricing_cache or not self._cache_timestamp:
            return self._fetch_pricing_data()

        # Check if cache is stale
        if datetime.now() - self._cache_timestamp > self._cache_ttl:
            logger.info("Pricing cache is stale, refreshing...")
            return self._fetch_pricing_data()

        return True

    def get_model_pricing(self, model_name: str) -> Optional[Dict[str, Any]]:
        """Get pricing information for a specific model.

        Args:
            model_name: Model identifier (e.g., "qwen/qwen3-30b-a3b")

        Returns:
            Dictionary with pricing info, or None if not found
        """
        self._ensure_cache()
        return self._pricing_cache.get(model_name)

    def calculate_cost(
        self,
        model_name: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        cached_tokens: int = 0,
    ) -> Dict[str, float]:
        """Calculate cost for a model call.

        Args:
            model_name: Model identifier
            prompt_tokens: Number of input/prompt tokens
            completion_tokens: Number of output/completion tokens
            cached_tokens: Number of cached tokens (if applicable)

        Returns:
            Dictionary with cost breakdown:
            {
                "prompt_cost": float,
                "completion_cost": float,
                "cache_cost": float,
                "total_cost": float,
                "per_million": {"prompt": float, "completion": float}
            }
        """
        pricing = self.get_model_pricing(model_name)

        if not pricing:
            logger.warning(f"No pricing data found for model: {model_name}")
            return {
                "prompt_cost": 0.0,
                "completion_cost": 0.0,
                "cache_cost": 0.0,
                "total_cost": 0.0,
                "per_million": {"prompt": 0.0, "completion": 0.0},
            }

        # Get pricing per million tokens (or per token if using pricing dict)
        pricing_1m = pricing.get("pricing_1m", {})
        pricing_per_token = pricing.get("pricing", {})

        # Try pricing_1m first (more common format)
        prompt_price_per_1m = float(pricing_1m.get("prompt", 0))
        completion_price_per_1m = float(pricing_1m.get("completion", 0))

        # Fallback to per-token pricing if pricing_1m is not available
        if prompt_price_per_1m == 0 and "prompt" in pricing_per_token:
            prompt_price_per_1m = float(pricing_per_token["prompt"]) * 1_000_000

        if completion_price_per_1m == 0 and "completion" in pricing_per_token:
            completion_price_per_1m = float(pricing_per_token["completion"]) * 1_000_000

        # Calculate costs
        prompt_cost = (prompt_tokens / 1_000_000) * prompt_price_per_1m
        completion_cost = (completion_tokens / 1_000_000) * completion_price_per_1m

        # Cache tokens are usually cheaper (or free)
        cache_price_per_1m = float(pricing_per_token.get("input_cache_read", 0)) * 1_000_000
        cache_cost = (cached_tokens / 1_000_000) * cache_price_per_1m

        total_cost = prompt_cost + completion_cost + cache_cost

        return {
            "prompt_cost": round(prompt_cost, 6),
            "completion_cost": round(completion_cost, 6),
            "cache_cost": round(cache_cost, 6),
            "total_cost": round(total_cost, 6),
            "per_million": {
                "prompt": prompt_price_per_1m,
                "completion": completion_price_per_1m,
            },
        }

    def get_all_models(self) -> Dict[str, Dict[str, Any]]:
        """Get all available models with pricing.

        Returns:
            Dictionary of model_id -> pricing info
        """
        self._ensure_cache()
        return self._pricing_cache.copy()


# Global instance
_pricing_service: Optional[ModelPricingService] = None


def get_pricing_service() -> ModelPricingService:
    """Get the global pricing service instance."""
    global _pricing_service
    if _pricing_service is None:
        _pricing_service = ModelPricingService()
    return _pricing_service
