"""
Search API Cost Tracker for OptoLeads.

Tracks search API usage and costs, storing results in MongoDB.
"""

from typing import Dict, Any, Optional
from datetime import datetime
from db.connection import get_db


# Cost per API call (as of Dec 2024)
SEARCH_API_COSTS = {
    # Google Custom Search Engine
    "google_cse": {
        "free_quota": 100,  # queries per day
        "cost_per_query": 0.005,  # $5 per 1,000 queries after free tier
        "max_daily": 10000,  # max queries per day (with payment)
    },

    # Tavily Search API
    "tavily": {
        "free_quota": 1000,  # queries per month
        "cost_per_query": 0.0049,  # Pro plan: $49/month for 10,000 queries
        "max_monthly": 10000,  # Pro plan limit
    },

    # SearXNG (self-hosted)
    "searxng": {
        "free_quota": None,  # unlimited
        "cost_per_query": 0.0,  # free (self-hosted)
        "max_daily": None,  # no limit
    },
}


class SearchCostTracker:
    """
    Tracks search API usage and costs.

    Logs each search API call to MongoDB with:
    - Provider (google_cse, tavily, searxng)
    - Query and result count
    - Estimated cost in USD
    - Timestamp
    - Context (what the search was for)

    Example:
        >>> tracker = SearchCostTracker()
        >>> tracker.track_search(
        ...     provider="google_cse",
        ...     query="optogenetics researcher",
        ...     result_count=10,
        ...     context="linkedin_profile_search"
        ... )
    """

    def __init__(self, db=None):
        """
        Initialize search cost tracker.

        Args:
            db: MongoDB database (if None, uses get_db())
        """
        self.db = db if db is not None else get_db()
        self.collection = self.db.search_usage

    def get_cost_info(self, provider: str) -> Dict[str, Any]:
        """
        Get cost information for a provider.

        Args:
            provider: Search provider name

        Returns:
            Dict with cost info (free_quota, cost_per_query, etc.)

        Example:
            >>> tracker = SearchCostTracker()
            >>> info = tracker.get_cost_info("google_cse")
            >>> print(info["cost_per_query"])  # 0.005
        """
        return SEARCH_API_COSTS.get(provider, {
            "free_quota": 0,
            "cost_per_query": 0.0,
            "max_daily": None,
        })

    def calculate_cost(
        self,
        provider: str,
        query_count: int = 1
    ) -> float:
        """
        Calculate cost for queries.

        Args:
            provider: Search provider name
            query_count: Number of queries (default: 1)

        Returns:
            Estimated cost in USD

        Note:
            This is a simplified estimate that doesn't account for
            free tier quotas. For accurate costs, check usage stats.

        Example:
            >>> tracker = SearchCostTracker()
            >>> cost = tracker.calculate_cost("google_cse", 100)
            >>> print(f"${cost:.2f}")  # $0.50
        """
        cost_info = self.get_cost_info(provider)
        return query_count * cost_info["cost_per_query"]

    def track_search(
        self,
        provider: str,
        query: str,
        result_count: int,
        context: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        success: bool = True,
        error_message: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Track a search API call.

        Args:
            provider: Search provider (google_cse, tavily, searxng)
            query: Search query string
            result_count: Number of results returned
            context: Context of the search (e.g., "linkedin_profile_search", "lab_website_discovery")
            metadata: Additional metadata to store
            success: Whether the search succeeded
            error_message: Error message if search failed

        Returns:
            Dict with tracking information

        Example:
            >>> tracker = SearchCostTracker()
            >>> result = tracker.track_search(
            ...     provider="google_cse",
            ...     query='"John Doe" site:linkedin.com/in',
            ...     result_count=5,
            ...     context="linkedin_profile_search"
            ... )
            >>> print(f"Cost: ${result['cost_usd']:.6f}")
        """
        # Calculate cost
        cost_usd = self.calculate_cost(provider, query_count=1)

        # Build document
        doc = {
            "timestamp": datetime.utcnow(),
            "provider": provider,
            "query": query,
            "query_length": len(query),
            "result_count": result_count,
            "context": context,
            "cost_usd": cost_usd,
            "success": success,
        }

        # Add error info if applicable
        if error_message:
            doc["error_message"] = error_message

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
        context: Optional[str] = None,
        success_only: bool = False
    ) -> Dict[str, Any]:
        """
        Get usage statistics.

        Args:
            start_date: Start date filter (optional)
            end_date: End date filter (optional)
            provider: Provider filter (optional)
            context: Context filter (optional)
            success_only: Only count successful searches

        Returns:
            Dict with usage statistics

        Example:
            >>> tracker = SearchCostTracker()
            >>> stats = tracker.get_usage_stats(provider="google_cse")
            >>> print(f"Total cost: ${stats['total_cost_usd']:.2f}")
            >>> print(f"Total searches: {stats['total_searches']}")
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
        if success_only:
            query["success"] = True

        # Aggregate statistics
        pipeline = [
            {"$match": query},
            {
                "$group": {
                    "_id": None,
                    "total_searches": {"$sum": 1},
                    "total_results": {"$sum": "$result_count"},
                    "total_cost_usd": {"$sum": "$cost_usd"},
                    "successful_searches": {
                        "$sum": {"$cond": [{"$eq": ["$success", True]}, 1, 0]}
                    },
                    "failed_searches": {
                        "$sum": {"$cond": [{"$eq": ["$success", False]}, 1, 0]}
                    },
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
                "total_searches": 0,
                "total_results": 0,
                "total_cost_usd": 0.0,
                "successful_searches": 0,
                "failed_searches": 0,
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
            >>> tracker = SearchCostTracker()
            >>> stats = tracker.get_usage_by_provider()
            >>> for provider, data in stats.items():
            ...     print(f"{provider}: {data['total_searches']} searches, ${data['total_cost_usd']:.2f}")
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
                    "total_searches": {"$sum": 1},
                    "total_results": {"$sum": "$result_count"},
                    "total_cost_usd": {"$sum": "$cost_usd"},
                    "successful_searches": {
                        "$sum": {"$cond": [{"$eq": ["$success", True]}, 1, 0]}
                    },
                    "failed_searches": {
                        "$sum": {"$cond": [{"$eq": ["$success", False]}, 1, 0]}
                    },
                }
            }
        ]

        results = list(self.collection.aggregate(pipeline))

        return {
            result["_id"]: {
                "total_searches": result["total_searches"],
                "total_results": result["total_results"],
                "total_cost_usd": result["total_cost_usd"],
                "successful_searches": result["successful_searches"],
                "failed_searches": result["failed_searches"],
            }
            for result in results
        }

    def get_quota_status(
        self,
        provider: str,
        period: str = "daily"
    ) -> Dict[str, Any]:
        """
        Get quota status for a provider.

        Args:
            provider: Search provider name
            period: "daily" or "monthly"

        Returns:
            Dict with quota information

        Example:
            >>> tracker = SearchCostTracker()
            >>> quota = tracker.get_quota_status("google_cse", "daily")
            >>> print(f"Used: {quota['used']}/{quota['limit']}")
            >>> print(f"Remaining: {quota['remaining']}")
        """
        cost_info = self.get_cost_info(provider)

        # Determine time window
        now = datetime.utcnow()
        if period == "daily":
            start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        else:  # monthly
            start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        # Get usage for period
        stats = self.get_usage_stats(
            start_date=start_date,
            provider=provider,
            success_only=True
        )

        used = stats["total_searches"]
        limit = cost_info.get("free_quota") if period == "daily" else cost_info.get("max_monthly")

        return {
            "provider": provider,
            "period": period,
            "used": used,
            "limit": limit if limit else "unlimited",
            "remaining": (limit - used) if limit else "unlimited",
            "cost_usd": stats["total_cost_usd"],
        }


# Global tracker instance
_tracker: Optional[SearchCostTracker] = None


def get_search_cost_tracker() -> SearchCostTracker:
    """
    Get global search cost tracker instance (singleton).

    Returns:
        SearchCostTracker instance

    Example:
        >>> tracker = get_search_cost_tracker()
        >>> tracker.track_search(...)
    """
    global _tracker
    if _tracker is None:
        _tracker = SearchCostTracker()
    return _tracker
