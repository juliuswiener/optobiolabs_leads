"""
LLM Cost Tracker for OptoLeads.

Tracks token usage and costs for LLM API calls, storing results in MongoDB.
"""

from typing import Dict, Any, Optional
from datetime import datetime
import tiktoken
from db.connection import get_db


# Cost per 1M tokens (as of Dec 2024)
# Source: https://openrouter.ai/docs#models
MODEL_COSTS = {
    # Gemini models (input/output per 1M tokens)
    "gemini-1.5-flash-latest": {"input": 0.075, "output": 0.30},
    "gemini-1.5-flash": {"input": 0.075, "output": 0.30},
    "gemini-1.5-pro-latest": {"input": 1.25, "output": 5.00},
    "gemini-1.5-pro": {"input": 1.25, "output": 5.00},
    "gemini-pro": {"input": 0.50, "output": 1.50},

    # OpenRouter models (approximate costs)
    "qwen/qwen3-30b-a3b": {"input": 0.10, "output": 0.30},
    "qwen/qwen3-235b-a22b:free": {"input": 0.0, "output": 0.0},
    "google/gemma-3-27b-it:free": {"input": 0.0, "output": 0.0},
    "openai/gpt-oss-120b:free": {"input": 0.0, "output": 0.0},
    "z-ai/glm-4.5-air:free": {"input": 0.0, "output": 0.0},
    "meta-llama/llama-3.3-70b-instruct": {"input": 0.35, "output": 0.40},
    "mistralai/ministral-14b-2512": {"input": 0.10, "output": 0.10},

    # LM Studio (local, no cost)
    "local-model": {"input": 0.0, "output": 0.0},
}

# Default costs for unknown models
DEFAULT_COST = {"input": 0.50, "output": 1.50}


class LLMCostTracker:
    """
    Tracks LLM usage and costs.

    Logs each LLM call to MongoDB with:
    - Provider and model
    - Input/output token counts
    - Estimated cost in USD
    - Timestamp
    - Context (what the call was for)

    Example:
        >>> tracker = LLMCostTracker()
        >>> tracker.track_call(
        ...     provider="gemini",
        ...     model="gemini-1.5-flash-latest",
        ...     input_text="What is optogenetics?",
        ...     output_text="Optogenetics is...",
        ...     context="article_evaluation"
        ... )
    """

    def __init__(self, db=None):
        """
        Initialize cost tracker.

        Args:
            db: MongoDB database (if None, uses get_db())
        """
        self.db = db if db is not None else get_db()
        self.collection = self.db.llm_usage

    def count_tokens(self, text: str, model: str) -> int:
        """
        Count tokens in text using tiktoken.

        Args:
            text: Text to count tokens for
            model: Model name (used to select encoding)

        Returns:
            Number of tokens

        Example:
            >>> tracker = LLMCostTracker()
            >>> tokens = tracker.count_tokens("Hello world", "gpt-4")
            >>> print(tokens)  # 2
        """
        try:
            # Try to get model-specific encoding
            if "gpt-4" in model.lower():
                encoding = tiktoken.encoding_for_model("gpt-4")
            elif "gpt-3.5" in model.lower():
                encoding = tiktoken.encoding_for_model("gpt-3.5-turbo")
            else:
                # Use cl100k_base for most modern models (GPT-4, GPT-3.5, Gemini, etc.)
                encoding = tiktoken.get_encoding("cl100k_base")

            return len(encoding.encode(text))
        except Exception:
            # Fallback: rough estimate (1 token ≈ 4 characters)
            return len(text) // 4

    def get_model_cost(self, model: str) -> Dict[str, float]:
        """
        Get cost per 1M tokens for model.

        Args:
            model: Model name

        Returns:
            Dict with 'input' and 'output' costs per 1M tokens

        Example:
            >>> tracker = LLMCostTracker()
            >>> cost = tracker.get_model_cost("gemini-1.5-flash-latest")
            >>> print(cost)  # {'input': 0.075, 'output': 0.30}
        """
        return MODEL_COSTS.get(model, DEFAULT_COST)

    def calculate_cost(
        self,
        input_tokens: int,
        output_tokens: int,
        model: str
    ) -> float:
        """
        Calculate cost for token usage.

        Args:
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens
            model: Model name

        Returns:
            Total cost in USD

        Example:
            >>> tracker = LLMCostTracker()
            >>> cost = tracker.calculate_cost(1000, 500, "gemini-1.5-flash-latest")
            >>> print(f"${cost:.6f}")  # $0.000225
        """
        costs = self.get_model_cost(model)

        input_cost = (input_tokens / 1_000_000) * costs["input"]
        output_cost = (output_tokens / 1_000_000) * costs["output"]

        return input_cost + output_cost

    def track_call(
        self,
        provider: str,
        model: str,
        input_text: str,
        output_text: str,
        context: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Track an LLM call.

        Args:
            provider: LLM provider (gemini, openrouter, lm_studio)
            model: Model name
            input_text: Input prompt text
            output_text: Generated output text
            context: Context of the call (e.g., "article_evaluation", "personnel_extraction")
            metadata: Additional metadata to store

        Returns:
            Dict with tracking information (tokens, cost, etc.)

        Example:
            >>> tracker = LLMCostTracker()
            >>> result = tracker.track_call(
            ...     provider="gemini",
            ...     model="gemini-1.5-flash-latest",
            ...     input_text="What is optogenetics?",
            ...     output_text="Optogenetics is a technique...",
            ...     context="article_evaluation"
            ... )
            >>> print(f"Cost: ${result['cost_usd']:.6f}")
        """
        # Count tokens
        input_tokens = self.count_tokens(input_text, model)
        output_tokens = self.count_tokens(output_text, model)
        total_tokens = input_tokens + output_tokens

        # Calculate cost
        cost_usd = self.calculate_cost(input_tokens, output_tokens, model)

        # Build document
        doc = {
            "timestamp": datetime.utcnow(),
            "provider": provider,
            "model": model,
            "context": context,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "cost_usd": cost_usd,
            "input_length": len(input_text),
            "output_length": len(output_text),
        }

        # Add metadata if provided
        if metadata:
            doc["metadata"] = metadata

        # Insert into MongoDB
        result = self.collection.insert_one(doc)
        doc["_id"] = result.inserted_id

        return doc

    def get_usage_stats(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        provider: Optional[str] = None,
        context: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get usage statistics.

        Args:
            start_date: Start date filter (optional)
            end_date: End date filter (optional)
            provider: Provider filter (optional)
            context: Context filter (optional)

        Returns:
            Dict with usage statistics

        Example:
            >>> tracker = LLMCostTracker()
            >>> stats = tracker.get_usage_stats(provider="gemini")
            >>> print(f"Total cost: ${stats['total_cost_usd']:.2f}")
            >>> print(f"Total calls: {stats['total_calls']}")
        """
        # Build query
        query = {}
        if start_date:
            query.setdefault("timestamp", {})["$gte"] = start_date
        if end_date:
            query.setdefault("timestamp", {})["$lte"] = end_date
        if provider:
            query["provider"] = provider
        if context:
            query["context"] = context

        # Aggregate statistics
        pipeline = [
            {"$match": query},
            {
                "$group": {
                    "_id": None,
                    "total_calls": {"$sum": 1},
                    "total_input_tokens": {"$sum": "$input_tokens"},
                    "total_output_tokens": {"$sum": "$output_tokens"},
                    "total_tokens": {"$sum": "$total_tokens"},
                    "total_cost_usd": {"$sum": "$cost_usd"},
                }
            }
        ]

        results = list(self.collection.aggregate(pipeline))

        if results:
            stats = results[0]
            del stats["_id"]
            return stats
        else:
            return {
                "total_calls": 0,
                "total_input_tokens": 0,
                "total_output_tokens": 0,
                "total_tokens": 0,
                "total_cost_usd": 0.0,
            }

    def get_usage_by_provider(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> Dict[str, Dict[str, Any]]:
        """
        Get usage statistics grouped by provider.

        Args:
            start_date: Start date filter (optional)
            end_date: End date filter (optional)

        Returns:
            Dict mapping provider names to statistics

        Example:
            >>> tracker = LLMCostTracker()
            >>> stats = tracker.get_usage_by_provider()
            >>> for provider, data in stats.items():
            ...     print(f"{provider}: ${data['total_cost_usd']:.2f}")
        """
        # Build query
        query = {}
        if start_date:
            query.setdefault("timestamp", {})["$gte"] = start_date
        if end_date:
            query.setdefault("timestamp", {})["$lte"] = end_date

        # Aggregate by provider
        pipeline = [
            {"$match": query},
            {
                "$group": {
                    "_id": "$provider",
                    "total_calls": {"$sum": 1},
                    "total_tokens": {"$sum": "$total_tokens"},
                    "total_cost_usd": {"$sum": "$cost_usd"},
                }
            }
        ]

        results = list(self.collection.aggregate(pipeline))

        return {
            result["_id"]: {
                "total_calls": result["total_calls"],
                "total_tokens": result["total_tokens"],
                "total_cost_usd": result["total_cost_usd"],
            }
            for result in results
        }


# Global tracker instance
_tracker: Optional[LLMCostTracker] = None


def get_cost_tracker() -> LLMCostTracker:
    """
    Get global cost tracker instance (singleton).

    Returns:
        LLMCostTracker instance

    Example:
        >>> tracker = get_cost_tracker()
        >>> tracker.track_call(...)
    """
    global _tracker
    if _tracker is None:
        _tracker = LLMCostTracker()
    return _tracker
