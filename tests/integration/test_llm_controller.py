"""
Integration tests for LLM Controller (rate limiting and cost management).
"""

import pytest
import time
from threading import Thread
from utils.llm_controller import (
    LLMController,
    RateLimitConfig,
    CostBudgetConfig,
    CostBudgetExceededError,
    get_llm_controller,
)


class TestLLMControllerRateLimiting:
    """Tests for rate limiting functionality."""

    def test_global_rate_limit(self):
        """Test that global rate limiting works."""
        config = RateLimitConfig(max_concurrent_requests=2)
        controller = LLMController(rate_config=config)

        acquired_slots = []

        def acquire_slot():
            with controller.acquire_slot("gemini"):
                acquired_slots.append(time.time())
                time.sleep(0.1)  # Hold slot briefly

        # Start 5 threads trying to acquire slots
        threads = [Thread(target=acquire_slot) for _ in range(5)]
        start_time = time.time()

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join()

        duration = time.time() - start_time

        # With max_concurrent=2, 5 tasks should take at least 0.2s
        # (2 concurrent, then 2 concurrent, then 1)
        assert duration >= 0.2
        assert len(acquired_slots) == 5

    def test_per_provider_rate_limit(self):
        """Test per-provider rate limiting."""
        config = RateLimitConfig(
            max_concurrent_requests=10,  # High global limit
            max_requests_per_provider={"gemini": 1}  # Strict provider limit
        )
        controller = LLMController(rate_config=config)

        acquired_slots = []

        def acquire_gemini_slot():
            with controller.acquire_slot("gemini"):
                acquired_slots.append(time.time())
                time.sleep(0.05)

        # Start 3 threads for same provider
        threads = [Thread(target=acquire_gemini_slot) for _ in range(3)]
        start_time = time.time()

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join()

        duration = time.time() - start_time

        # With provider limit=1, should be sequential
        assert duration >= 0.15  # 3 * 0.05
        assert len(acquired_slots) == 3


class TestLLMControllerCostManagement:
    """Tests for cost budget management."""

    def test_hourly_budget_check(self):
        """Test hourly budget checking."""
        budget_config = CostBudgetConfig(
            hourly_budget_usd=1.0,
            hard_limit_enabled=True
        )
        controller = LLMController(budget_config=budget_config)

        # Track costs within budget
        controller.track_cost("gemini", "gemini-1.5-flash", 0.30, "test")
        assert controller.check_budget(0.50)  # Should pass (0.30 + 0.50 < 1.0)

        controller.track_cost("gemini", "gemini-1.5-flash", 0.40, "test")
        # Now at 0.70 total

        # Trying to add 0.50 more should fail (0.70 + 0.50 > 1.0)
        with pytest.raises(CostBudgetExceededError):
            controller.check_budget(0.50)

    def test_daily_budget_check(self):
        """Test daily budget checking."""
        budget_config = CostBudgetConfig(
            hourly_budget_usd=10.0,  # High hourly limit
            daily_budget_usd=2.0,    # Low daily limit
            hard_limit_enabled=True
        )
        controller = LLMController(budget_config=budget_config)

        # Track costs approaching daily limit
        controller.track_cost("gemini", "gemini-1.5-flash", 1.50, "test")
        assert controller.check_budget(0.30)  # Should pass

        controller.track_cost("gemini", "gemini-1.5-flash", 0.40, "test")
        # Now at 1.90 total

        # Trying to add 0.20 more should fail (1.90 + 0.20 > 2.0)
        with pytest.raises(CostBudgetExceededError):
            controller.check_budget(0.20)

    def test_soft_limit_mode(self):
        """Test soft limit mode (warnings only, no hard stops)."""
        budget_config = CostBudgetConfig(
            hourly_budget_usd=1.0,
            hard_limit_enabled=False  # Soft limit
        )
        controller = LLMController(budget_config=budget_config)

        # Track costs exceeding budget
        controller.track_cost("gemini", "gemini-1.5-flash", 0.80, "test")

        # Should return False but not raise exception
        result = controller.check_budget(0.50)  # 0.80 + 0.50 > 1.0
        assert result is False  # Budget exceeded

        # Should still allow tracking (soft limit)
        controller.track_cost("gemini", "gemini-1.5-flash", 0.50, "test")

    def test_budget_alerts(self, caplog):
        """Test that budget alerts are triggered."""
        budget_config = CostBudgetConfig(
            hourly_budget_usd=1.0,
            warn_at_percentage=50.0,
            alert_at_percentage=80.0,
            hard_limit_enabled=False
        )
        controller = LLMController(budget_config=budget_config)

        # Track cost to trigger warning (50% of 1.0 = 0.50)
        controller.track_cost("gemini", "gemini-1.5-flash", 0.51, "test")

        # Check for warning in logs
        assert "warning" in caplog.text.lower() or "⚠️" in caplog.text

    def test_get_stats(self):
        """Test getting usage statistics."""
        budget_config = CostBudgetConfig(
            hourly_budget_usd=2.0,
            daily_budget_usd=10.0
        )
        controller = LLMController(budget_config=budget_config)

        # Track some costs
        controller.track_cost("gemini", "gemini-1.5-flash", 0.50, "test")
        controller.track_cost("openrouter", "qwen/qwen3-30b-a3b", 0.30, "test")

        stats = controller.get_stats()

        assert stats["hourly"]["spent"] == 0.80
        assert stats["hourly"]["budget"] == 2.0
        assert stats["hourly"]["percentage"] == 40.0
        assert stats["hourly"]["remaining"] == 1.20

        assert stats["daily"]["spent"] == 0.80
        assert stats["daily"]["budget"] == 10.0

        assert stats["rate_limits"]["max_concurrent"] > 0


class TestLLMControllerIntegration:
    """Integration tests with actual flow patterns."""

    def test_controller_in_task_pattern(self):
        """Test controller usage pattern in Prefect tasks."""
        controller = get_llm_controller()

        # Simulate task pattern
        controller.check_budget(0.001)

        with controller.acquire_slot("gemini"):
            # Simulate LLM call
            time.sleep(0.01)
            cost = 0.0005

        controller.track_cost("gemini", "gemini-1.5-flash", cost, "test_task")

        stats = controller.get_stats()
        assert stats["hourly"]["spent"] >= cost

    def test_multiple_providers_concurrent(self):
        """Test concurrent calls to different providers."""
        config = RateLimitConfig(
            max_concurrent_requests=10,
            max_requests_per_provider={
                "gemini": 3,
                "openrouter": 2,
            }
        )
        controller = LLMController(rate_config=config)

        results = []

        def call_provider(provider, count):
            for _ in range(count):
                with controller.acquire_slot(provider):
                    results.append((provider, time.time()))
                    time.sleep(0.02)

        # Start concurrent threads for different providers
        threads = [
            Thread(target=call_provider, args=("gemini", 5)),
            Thread(target=call_provider, args=("openrouter", 4)),
        ]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join()

        assert len(results) == 9
        assert len([r for r in results if r[0] == "gemini"]) == 5
        assert len([r for r in results if r[0] == "openrouter"]) == 4


# Fixtures
@pytest.fixture(autouse=True)
def reset_controller():
    """Reset controller singleton between tests."""
    from utils.llm_controller import LLMController
    LLMController._instance = None
    yield
    LLMController._instance = None
