"""
LLM Controller for Rate Limiting and Cost Management.

Provides:
- Concurrent request limiting via semaphores
- Cost budget tracking and enforcement
- Per-provider rate limiting
- Cost alert thresholds
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
from dataclasses import dataclass
from threading import Semaphore
from db.connection import get_db

logger = logging.getLogger(__name__)


@dataclass
class RateLimitConfig:
    """Configuration for LLM rate limiting."""

    max_concurrent_requests: int = 5  # Max concurrent LLM calls across all providers
    max_requests_per_provider: Dict[str, int] = None  # Per-provider limits

    def __post_init__(self):
        if self.max_requests_per_provider is None:
            self.max_requests_per_provider = {
                "gemini": 10,
                "openrouter": 5,
                "lm_studio": 3,
            }


@dataclass
class CostBudgetConfig:
    """Configuration for cost budgets and alerts."""

    daily_budget_usd: float = 10.0  # Daily spending limit
    hourly_budget_usd: float = 2.0  # Hourly spending limit
    alert_threshold_pct: float = 80.0  # Alert when reaching X% of budget
    hard_limit_enabled: bool = True  # Enforce hard stop at budget

    # Alert configurations
    warn_at_percentage: float = 50.0  # First warning
    alert_at_percentage: float = 80.0  # Urgent alert


class CostBudgetExceededError(Exception):
    """Raised when cost budget is exceeded."""
    pass


class LLMController:
    """
    Central controller for LLM rate limiting and cost management.

    Features:
    - Rate limiting via semaphores (global + per-provider)
    - Cost budget tracking (hourly/daily)
    - Budget enforcement with alerts
    - Usage statistics and reporting

    Example:
        >>> controller = LLMController()
        >>> with controller.acquire_slot("gemini"):
        ...     # Make LLM call here
        ...     controller.track_cost("gemini", "gemini-1.5-flash", 0.001)
    """

    _instance: Optional['LLMController'] = None

    def __new__(cls):
        """Singleton pattern for global rate limiting."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(
        self,
        rate_config: Optional[RateLimitConfig] = None,
        budget_config: Optional[CostBudgetConfig] = None,
        db=None
    ):
        """
        Initialize LLM controller.

        Args:
            rate_config: Rate limiting configuration
            budget_config: Budget configuration
            db: MongoDB database (if None, uses get_db())
        """
        # Only initialize once (singleton)
        if hasattr(self, '_initialized'):
            return

        self.rate_config = rate_config or RateLimitConfig()
        self.budget_config = budget_config or CostBudgetConfig()
        self.db = db if db is not None else get_db()

        # Global semaphore for all LLM calls
        self.global_semaphore = Semaphore(self.rate_config.max_concurrent_requests)

        # Per-provider semaphores
        self.provider_semaphores = {
            provider: Semaphore(max_requests)
            for provider, max_requests in self.rate_config.max_requests_per_provider.items()
        }

        # Cost tracking
        self._hourly_cost = 0.0
        self._daily_cost = 0.0
        self._last_hour_reset = datetime.utcnow()
        self._last_day_reset = datetime.utcnow()
        self._warned_hourly = False
        self._warned_daily = False

        self._initialized = True
        logger.info(
            f"LLM Controller initialized: "
            f"max_concurrent={self.rate_config.max_concurrent_requests}, "
            f"daily_budget=${self.budget_config.daily_budget_usd}"
        )

    def acquire_slot(self, provider: str = "gemini"):
        """
        Context manager to acquire an LLM call slot.

        Enforces both global and per-provider rate limits.

        Args:
            provider: LLM provider name

        Returns:
            Context manager that acquires/releases semaphores

        Example:
            >>> controller = LLMController()
            >>> with controller.acquire_slot("gemini"):
            ...     # Your LLM call here
            ...     pass
        """
        return _LLMSlotContext(self, provider)

    def check_budget(self, estimated_cost: float = 0.0) -> bool:
        """
        Check if budget allows for a new request.

        Args:
            estimated_cost: Estimated cost of the upcoming request (USD)

        Returns:
            True if budget allows, False otherwise

        Raises:
            CostBudgetExceededError: If hard limit is enabled and budget exceeded
        """
        self._reset_budgets_if_needed()

        # Check hourly budget
        if self._hourly_cost + estimated_cost > self.budget_config.hourly_budget_usd:
            msg = (
                f"Hourly budget exceeded: "
                f"${self._hourly_cost:.4f} + ${estimated_cost:.4f} "
                f"> ${self.budget_config.hourly_budget_usd}"
            )
            if self.budget_config.hard_limit_enabled:
                logger.error(msg)
                raise CostBudgetExceededError(msg)
            else:
                logger.warning(msg)
                return False

        # Check daily budget
        if self._daily_cost + estimated_cost > self.budget_config.daily_budget_usd:
            msg = (
                f"Daily budget exceeded: "
                f"${self._daily_cost:.4f} + ${estimated_cost:.4f} "
                f"> ${self.budget_config.daily_budget_usd}"
            )
            if self.budget_config.hard_limit_enabled:
                logger.error(msg)
                raise CostBudgetExceededError(msg)
            else:
                logger.warning(msg)
                return False

        return True

    def track_cost(
        self,
        provider: str,
        model: str,
        cost: float,
        context: Optional[str] = None
    ):
        """
        Track cost of an LLM call.

        Updates hourly/daily budgets and triggers alerts if needed.

        Args:
            provider: LLM provider
            model: Model name
            cost: Cost in USD
            context: Optional context label
        """
        self._reset_budgets_if_needed()

        self._hourly_cost += cost
        self._daily_cost += cost

        # Check alert thresholds
        self._check_budget_alerts()

        logger.debug(
            f"Tracked cost: ${cost:.4f} | "
            f"Hourly: ${self._hourly_cost:.4f}/{self.budget_config.hourly_budget_usd} | "
            f"Daily: ${self._daily_cost:.4f}/{self.budget_config.daily_budget_usd}"
        )

    def _reset_budgets_if_needed(self):
        """Reset hourly/daily budgets if time window has passed."""
        now = datetime.utcnow()

        # Reset hourly budget
        if (now - self._last_hour_reset) > timedelta(hours=1):
            logger.info(
                f"Hourly budget reset: ${self._hourly_cost:.4f} spent in last hour"
            )
            self._hourly_cost = 0.0
            self._last_hour_reset = now
            self._warned_hourly = False

        # Reset daily budget
        if (now - self._last_day_reset) > timedelta(days=1):
            logger.info(
                f"Daily budget reset: ${self._daily_cost:.4f} spent in last day"
            )
            self._daily_cost = 0.0
            self._last_day_reset = now
            self._warned_daily = False

    def _check_budget_alerts(self):
        """Check if budget alerts should be triggered."""
        # Hourly alerts
        hourly_pct = (self._hourly_cost / self.budget_config.hourly_budget_usd) * 100
        if hourly_pct >= self.budget_config.warn_at_percentage and not self._warned_hourly:
            logger.warning(
                f"⚠️  Hourly budget warning: ${self._hourly_cost:.4f} "
                f"({hourly_pct:.1f}% of ${self.budget_config.hourly_budget_usd})"
            )
            self._warned_hourly = True

        # Daily alerts
        daily_pct = (self._daily_cost / self.budget_config.daily_budget_usd) * 100
        if daily_pct >= self.budget_config.alert_at_percentage and not self._warned_daily:
            logger.error(
                f"🚨 Daily budget alert: ${self._daily_cost:.4f} "
                f"({daily_pct:.1f}% of ${self.budget_config.daily_budget_usd})"
            )
            self._warned_daily = True

    def get_stats(self) -> Dict[str, Any]:
        """
        Get current usage statistics.

        Returns:
            Dict with usage stats and budget info
        """
        self._reset_budgets_if_needed()

        return {
            "hourly": {
                "spent": self._hourly_cost,
                "budget": self.budget_config.hourly_budget_usd,
                "percentage": (self._hourly_cost / self.budget_config.hourly_budget_usd) * 100,
                "remaining": self.budget_config.hourly_budget_usd - self._hourly_cost,
            },
            "daily": {
                "spent": self._daily_cost,
                "budget": self.budget_config.daily_budget_usd,
                "percentage": (self._daily_cost / self.budget_config.daily_budget_usd) * 100,
                "remaining": self.budget_config.daily_budget_usd - self._daily_cost,
            },
            "rate_limits": {
                "max_concurrent": self.rate_config.max_concurrent_requests,
                "per_provider": self.rate_config.max_requests_per_provider,
            },
        }


class _LLMSlotContext:
    """Context manager for acquiring LLM call slots."""

    def __init__(self, controller: LLMController, provider: str):
        self.controller = controller
        self.provider = provider
        self.acquired_global = False
        self.acquired_provider = False

    def __enter__(self):
        """Acquire semaphores for LLM call."""
        # Acquire global semaphore
        self.controller.global_semaphore.acquire()
        self.acquired_global = True

        # Acquire provider-specific semaphore if configured
        if self.provider in self.controller.provider_semaphores:
            self.controller.provider_semaphores[self.provider].acquire()
            self.acquired_provider = True

        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Release semaphores."""
        if self.acquired_provider:
            self.controller.provider_semaphores[self.provider].release()

        if self.acquired_global:
            self.controller.global_semaphore.release()


# Global instance
def get_llm_controller() -> LLMController:
    """Get the global LLM controller instance."""
    return LLMController()
