"""
LLM Model Manager with Rate Limit Handling and Automatic Rotation.

This module manages multiple LLM models with automatic failover when rate limits are hit.
Supports free models with cooldown periods and paid fallback models.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class ModelTier(Enum):
    """Model tier for prioritization."""
    LOCAL = "local"  # Local models (LM Studio) - highest priority
    FREE = "free"  # Free models with rate limits
    PAID = "paid"  # Paid models as fallback


@dataclass
class ModelConfig:
    """Configuration for a single model."""

    name: str
    tier: ModelTier
    rate_limit_cooldown_minutes: int = 60  # How long to wait after rate limit
    max_retries: int = 2
    priority: int = 0  # Lower = higher priority

    # Runtime state
    last_rate_limit_at: Optional[datetime] = None
    consecutive_failures: int = 0
    total_calls: int = 0
    total_successes: int = 0
    total_rate_limits: int = 0

    def is_available(self) -> bool:
        """Check if model is available (not in cooldown)."""
        if self.last_rate_limit_at is None:
            return True

        cooldown_until = self.last_rate_limit_at + timedelta(
            minutes=self.rate_limit_cooldown_minutes
        )
        return datetime.now() >= cooldown_until

    def mark_rate_limited(self):
        """Mark model as rate limited."""
        self.last_rate_limit_at = datetime.now()
        self.total_rate_limits += 1
        self.consecutive_failures += 1
        logger.info(
            f"Model {self.name} rate limited. "
            f"Cooldown until {self.last_rate_limit_at + timedelta(minutes=self.rate_limit_cooldown_minutes)}"
        )

    def mark_success(self):
        """Mark successful call."""
        self.total_calls += 1
        self.total_successes += 1
        self.consecutive_failures = 0

    def mark_failure(self):
        """Mark failed call (non-rate-limit)."""
        self.total_calls += 1
        self.consecutive_failures += 1

    def get_stats(self) -> Dict[str, any]:
        """Get model statistics."""
        success_rate = (
            self.total_successes / self.total_calls
            if self.total_calls > 0
            else 0
        )
        return {
            "name": self.name,
            "tier": self.tier.value,
            "total_calls": self.total_calls,
            "total_successes": self.total_successes,
            "total_rate_limits": self.total_rate_limits,
            "success_rate": f"{success_rate:.1%}",
            "consecutive_failures": self.consecutive_failures,
            "is_available": self.is_available(),
            "cooldown_remaining": self._get_cooldown_remaining(),
        }

    def _get_cooldown_remaining(self) -> Optional[str]:
        """Get remaining cooldown time."""
        if not self.last_rate_limit_at or self.is_available():
            return None

        cooldown_until = self.last_rate_limit_at + timedelta(
            minutes=self.rate_limit_cooldown_minutes
        )
        remaining = cooldown_until - datetime.now()
        minutes = int(remaining.total_seconds() / 60)
        return f"{minutes} minutes"


@dataclass
class TaskModelPool:
    """Pool of models for a specific task."""

    task_name: str
    models: List[ModelConfig] = field(default_factory=list)
    current_model_index: int = 0

    def add_model(self, model: ModelConfig):
        """Add model to pool."""
        self.models.append(model)
        # Sort by priority (lower = higher priority) and tier (local first, then free, then paid)
        tier_priority = {"local": 0, "free": 1, "paid": 2}
        self.models.sort(key=lambda m: (tier_priority.get(m.tier.value, 3), m.priority))

    def peek_next_available_model(self) -> Optional[ModelConfig]:
        """Peek at the next available model WITHOUT advancing the rotation index.

        Use this for display/logging purposes where you don't want to affect the rotation.
        """
        if not self.models:
            return None

        # Try all models starting from current index
        attempts = 0
        index = self.current_model_index
        while attempts < len(self.models):
            model = self.models[index]
            index = (index + 1) % len(self.models)
            attempts += 1

            if model.is_available() and model.consecutive_failures < model.max_retries:
                return model

        # No available models - return least recently rate-limited
        return min(
            self.models,
            key=lambda m: m.last_rate_limit_at or datetime.min
        )

    def get_next_available_model(self) -> Optional[ModelConfig]:
        """Get next available model from the priority-ordered pool.

        Always tries to use the highest-priority available model. Only advances
        to lower-priority models if higher-priority ones are unavailable.

        This ADVANCES the rotation index when skipping unavailable models.
        Use peek_next_available_model() if you just want to check which model
        will be used without affecting rotation.
        """
        if not self.models:
            return None

        # Always start from highest priority (index 0) to prefer local/free models
        # The current_model_index tracks where we left off after failures,
        # but we reset to 0 here to always prefer high-priority models when they become available
        start_index = 0

        # Try all models starting from highest priority
        attempts = 0
        index = start_index
        while attempts < len(self.models):
            model = self.models[index]
            next_index = (index + 1) % len(self.models)
            attempts += 1

            # Log why a model is being skipped (use DEBUG level - verbose output handles display)
            if not model.is_available():
                logger.debug(
                    f"[{self.task_name}] ⏭️  Skipping {model.name} - in cooldown (consecutive_failures={model.consecutive_failures})"
                )
                index = next_index
            elif model.consecutive_failures >= model.max_retries:
                logger.debug(
                    f"[{self.task_name}] ⏭️  Skipping {model.name} - too many failures ({model.consecutive_failures}/{model.max_retries})"
                )
                index = next_index
            else:
                # Found an available model - don't update current_model_index
                # so we'll try this same high-priority model again next time
                return model

        # No available models - return least recently rate-limited
        logger.debug(f"No available models for {self.task_name}, using least recently rate-limited")
        return min(
            self.models,
            key=lambda m: m.last_rate_limit_at or datetime.min
        )

    def get_model_by_name(self, name: str) -> Optional[ModelConfig]:
        """Get specific model by name."""
        return next((m for m in self.models if m.name == name), None)

    def wait_for_available_model_free_only(self) -> Optional[ModelConfig]:
        """Wait for a free/local model to become available (for free-only mode).

        Returns the first available model, waiting for cooldowns if necessary.
        Skips paid models entirely.
        """
        import time

        # Filter to only free and local models
        free_local_models = [m for m in self.models if m.tier in (ModelTier.FREE, ModelTier.LOCAL)]

        if not free_local_models:
            logger.error(f"No free or local models available for {self.task_name}")
            return None

        # Keep trying until we find an available model
        while True:
            for model in free_local_models:
                if model.is_available() and model.consecutive_failures < model.max_retries:
                    return model

            # All models are in cooldown - find the one that will be available soonest
            soonest_available = min(
                free_local_models,
                key=lambda m: m.last_rate_limit_at or datetime.min
            )

            if soonest_available.last_rate_limit_at:
                cooldown_until = soonest_available.last_rate_limit_at + timedelta(
                    minutes=soonest_available.rate_limit_cooldown_minutes
                )
                wait_seconds = (cooldown_until - datetime.now()).total_seconds()

                if wait_seconds > 0:
                    logger.info(
                        f"[Free-only mode] All models rate-limited. "
                        f"Waiting {int(wait_seconds)}s for {soonest_available.name} to become available..."
                    )
                    time.sleep(wait_seconds + 1)  # Add 1 second buffer
                    continue

            # Model should be available now
            return soonest_available


class LLMModelManager:
    """Manages LLM models with automatic rotation and rate limit handling."""

    def __init__(self, config: Dict = None):
        """
        Initialize model manager.

        Args:
            config: Configuration dictionary with model definitions
        """
        self.task_pools: Dict[str, TaskModelPool] = {}
        self._initialize_from_config(config or {})

    def _initialize_from_config(self, config: Dict):
        """Initialize models from configuration."""
        llm_config = config.get("llm", {})

        # Get LM Studio config
        lm_studio_enabled = llm_config.get("lm_studio_enabled", False)
        lm_studio_model = llm_config.get("lm_studio_model_name", "mistralai/ministral-3-14b-reasoning")

        # Get free-only mode flag
        self.free_only_mode = llm_config.get("free_only_mode", False)

        # Get free models from config
        free_models = llm_config.get("openrouter_preferred_free_models", [])

        # Get process-specific model mappings
        process_models = llm_config.get("process_models", {})

        # Default fallback models (paid)
        default_paid_model = llm_config.get("openrouter_model_name", "qwen/qwen3-30b-a3b")

        # Create pools for each task
        for task_name, preferred_model in process_models.items():
            pool = TaskModelPool(task_name=task_name)

            # Add LM Studio model first (highest priority) if enabled
            if lm_studio_enabled:
                pool.add_model(ModelConfig(
                    name=f"lm-studio:{lm_studio_model}",
                    tier=ModelTier.LOCAL,
                    priority=0,
                    rate_limit_cooldown_minutes=1,  # Very short cooldown - local model rarely fails
                    max_retries=2,
                ))

            # Add free models second (they have priority over paid)
            for i, free_model in enumerate(free_models):
                pool.add_model(ModelConfig(
                    name=free_model,
                    tier=ModelTier.FREE,
                    priority=i,
                    rate_limit_cooldown_minutes=60,
                    max_retries=1,  # Don't retry free models much
                ))

            # Add task-specific preferred model (skip in free-only mode)
            if not self.free_only_mode and preferred_model:
                pool.add_model(ModelConfig(
                    name=preferred_model,
                    tier=ModelTier.PAID,
                    priority=len(free_models),  # After free models
                    rate_limit_cooldown_minutes=5,  # Shorter cooldown for paid
                    max_retries=3,
                ))

            # Add default fallback (skip in free-only mode)
            if not self.free_only_mode and preferred_model != default_paid_model:
                pool.add_model(ModelConfig(
                    name=default_paid_model,
                    tier=ModelTier.PAID,
                    priority=len(free_models) + 1,
                    rate_limit_cooldown_minutes=5,
                    max_retries=3,
                ))

            self.task_pools[task_name] = pool

        logger.info(f"Initialized model manager with {len(self.task_pools)} task pools")
        if lm_studio_enabled:
            logger.info(f"LM Studio enabled with model: {lm_studio_model}")
        if self.free_only_mode:
            logger.info("Free-only mode enabled - will only use local and free models")

    def get_model_for_task(self, task_name: str, model_override: Optional[str] = None) -> str:
        """
        Get the best available model for a task.

        Args:
            task_name: Name of the task (e.g., "personnel_extraction", "lab_discovery")
            model_override: Optional specific model to use (skips rotation)

        Returns:
            Model name to use
        """
        if model_override:
            return model_override

        pool = self.task_pools.get(task_name)
        if not pool:
            logger.warning(f"No model pool for task {task_name}, using default")
            # Create default pool on the fly
            from shared.config import config
            return config.app.llm.openrouter_model_name

        model = pool.get_next_available_model()
        if not model:
            logger.error(f"No models available for {task_name}")
            from shared.config import config
            return config.app.llm.openrouter_model_name

        return model.name

    def mark_rate_limit(self, task_name: str, model_name: str):
        """
        Mark a model as rate limited.

        Args:
            task_name: Task name
            model_name: Model that was rate limited
        """
        pool = self.task_pools.get(task_name)
        if not pool:
            return

        model = pool.get_model_by_name(model_name)
        if model:
            model.mark_rate_limited()
            logger.info(f"Marked {model_name} as rate limited for {task_name}")

    def mark_success(self, task_name: str, model_name: str):
        """
        Mark a successful model call.

        Args:
            task_name: Task name
            model_name: Model that succeeded
        """
        pool = self.task_pools.get(task_name)
        if not pool:
            return

        model = pool.get_model_by_name(model_name)
        if model:
            model.mark_success()

    def mark_failure(self, task_name: str, model_name: str):
        """
        Mark a failed model call (non-rate-limit).

        Args:
            task_name: Task name
            model_name: Model that failed
        """
        pool = self.task_pools.get(task_name)
        if not pool:
            return

        model = pool.get_model_by_name(model_name)
        if model:
            model.mark_failure()

    def get_all_stats(self) -> Dict[str, List[Dict]]:
        """Get statistics for all models."""
        stats = {}
        for task_name, pool in self.task_pools.items():
            stats[task_name] = [model.get_stats() for model in pool.models]
        return stats

    def get_task_stats(self, task_name: str) -> Optional[List[Dict]]:
        """Get statistics for a specific task."""
        pool = self.task_pools.get(task_name)
        if not pool:
            return None
        return [model.get_stats() for model in pool.models]

    def reset_model_failures(self, task_name: Optional[str] = None, model_name: Optional[str] = None):
        """Reset failure counts for models.

        Args:
            task_name: If provided, only reset models for this task. Otherwise, reset all.
            model_name: If provided, only reset this specific model. Otherwise, reset all models in task(s).
        """
        pools_to_reset = []
        if task_name:
            pool = self.task_pools.get(task_name)
            if pool:
                pools_to_reset.append((task_name, pool))
        else:
            pools_to_reset = list(self.task_pools.items())

        for task, pool in pools_to_reset:
            for model in pool.models:
                if model_name is None or model.name == model_name:
                    model.consecutive_failures = 0
                    model.last_rate_limit_at = None
                    logger.info(f"Reset failure stats for {model.name} in {task}")

    def reset_all_statistics(self):
        """Reset all statistics for all models."""
        for pool in self.task_pools.values():
            for model in pool.models:
                model.consecutive_failures = 0
                model.total_calls = 0
                model.total_successes = 0
                model.total_rate_limits = 0
                model.last_rate_limit_at = None
        logger.info("Reset all model statistics")


# Global instance
_model_manager: Optional[LLMModelManager] = None


def get_model_manager() -> LLMModelManager:
    """Get the global model manager instance."""
    global _model_manager
    if _model_manager is None:
        from shared.config import config
        _model_manager = LLMModelManager(config.raw)
    return _model_manager


def reset_model_manager():
    """Reset the global model manager (useful for testing)."""
    global _model_manager
    _model_manager = None
