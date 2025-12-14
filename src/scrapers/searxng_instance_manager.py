"""
SearXNG Instance Manager.

Dynamically manages a pool of public SearXNG instances from searx.space.
Provides instance rotation and health filtering for resilient search operations.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional
from dataclasses import dataclass
from datetime import datetime

import requests

logger = logging.getLogger(__name__)

# Cache configuration
INSTANCE_CACHE_TTL_SECONDS = 300  # Refresh instance list every 5 minutes
SEARX_SPACE_API_URL = "https://searx.space/data/instances.json"

# Health thresholds for filtering instances (relaxed for better availability)
MIN_UPTIME_DAY = 70.0  # Minimum 70% uptime in the last day
MIN_UPTIME_WEEK = 80.0  # Minimum 80% uptime in the last week
MIN_SUCCESS_RATE = 50.0  # Minimum 50% success rate
REQUIRED_ENGINES = {"yahoo", "bing", "google", "brave", "duckduckgo", "qwant"}  # At least one should be available


@dataclass
class SearXNGInstance:
    """Represents a SearXNG instance with health metrics."""

    url: str
    uptime_day: float
    uptime_week: float
    uptime_month: float
    success_rate: float
    status_code: int
    tls_grade: str
    engines: List[str]
    error_rate: float
    network_type: str = "normal"

    @property
    def health_score(self) -> float:
        """
        Calculate a health score (0-100) for this instance.
        Higher is better.
        """
        score = 0.0

        # Uptime contributes 40 points
        score += (self.uptime_day / 100.0) * 20.0
        score += (self.uptime_week / 100.0) * 20.0

        # Success rate contributes 30 points
        score += (self.success_rate / 100.0) * 30.0

        # Error rate penalty (0-20 points)
        error_penalty = min(self.error_rate, 20.0)
        score += (20.0 - error_penalty)

        # Status code bonus (10 points)
        if self.status_code == 200:
            score += 10.0

        # TLS grade bonus (10 points)
        if self.tls_grade in ("A+", "A"):
            score += 10.0
        elif self.tls_grade in ("B", "B+"):
            score += 5.0

        return min(score, 100.0)

    def __repr__(self) -> str:
        return f"SearXNGInstance(url={self.url}, health={self.health_score:.1f})"


class SearXNGInstanceManager:
    """
    Manages a pool of public SearXNG instances.

    Fetches instance metadata from searx.space, filters for healthy instances,
    and provides instance rotation for resilient searching.
    """

    def __init__(self):
        self._instances: List[SearXNGInstance] = []
        self._current_index = 0
        self._last_fetch: Optional[datetime] = None
        self._instance_failure_counts: Dict[str, int] = {}

    def _fetch_instances_from_api(self) -> List[SearXNGInstance]:
        """Fetch and parse instance list from searx.space API."""
        try:
            logger.info(f"Fetching SearXNG instances from {SEARX_SPACE_API_URL}")
            response = requests.get(SEARX_SPACE_API_URL, timeout=10)
            response.raise_for_status()
            data = response.json()

            instances_data = data.get("instances", {})
            if not instances_data:
                logger.warning("No instances found in searx.space API response")
                return []

            instances = []
            for url, metadata in instances_data.items():
                try:
                    # Parse instance metadata
                    http_info = metadata.get("http", {})
                    uptime_info = metadata.get("uptime", {})  # FIX: uptime is at root level
                    timing_info = metadata.get("timing", {}).get("initial", {})
                    metadata.get("tls", {})
                    engines_info = metadata.get("engines", {})
                    metadata.get("network", {})

                    # Extract health metrics
                    uptime_day = uptime_info.get("uptimeDay", 0.0)
                    uptime_week = uptime_info.get("uptimeWeek", 0.0)
                    uptime_month = uptime_info.get("uptimeMonth", 0.0)
                    success_rate = timing_info.get("success_percentage", 0.0)
                    status_code = http_info.get("status_code", 0)
                    tls_grade = http_info.get("grade", "")
                    network_type = metadata.get("network_type", "normal")

                    # Extract available engines
                    available_engines = []
                    total_error_rate = 0.0
                    engine_count = 0

                    for engine_name, engine_data in engines_info.items():
                        if isinstance(engine_data, dict):
                            # Check if engine is available (low error rate)
                            error_rate = engine_data.get("error_rate", 0.0)
                            if error_rate < 50.0:  # Less than 50% errors
                                available_engines.append(engine_name.lower())
                            total_error_rate += error_rate
                            engine_count += 1

                    avg_error_rate = total_error_rate / engine_count if engine_count > 0 else 100.0

                    # Only include Tor instances if explicitly enabled
                    if network_type == "tor":
                        logger.debug(f"Skipping Tor instance: {url}")
                        continue

                    instance = SearXNGInstance(
                        url=url.rstrip("/"),
                        uptime_day=uptime_day,
                        uptime_week=uptime_week,
                        uptime_month=uptime_month,
                        success_rate=success_rate,
                        status_code=status_code,
                        tls_grade=tls_grade,
                        engines=available_engines,
                        error_rate=avg_error_rate,
                        network_type=network_type,
                    )

                    instances.append(instance)

                    # Log first few instances for debugging
                    if len(instances) <= 3:
                        logger.debug(
                            f"Instance {len(instances)}: {url} - "
                            f"uptime_day={uptime_day:.1f}%, uptime_week={uptime_week:.1f}%, "
                            f"success={success_rate:.1f}%, status={status_code}, "
                            f"engines={len(available_engines)}"
                        )

                except Exception as e:
                    logger.debug(f"Failed to parse instance {url}: {e}")
                    continue

            logger.info(f"Parsed {len(instances)} instances from searx.space")
            return instances

        except Exception as e:
            logger.error(f"Failed to fetch instances from searx.space: {e}")
            return []

    def _filter_healthy_instances(
        self, instances: List[SearXNGInstance]
    ) -> List[SearXNGInstance]:
        """Filter instances based on health criteria."""
        healthy = []
        stats = {
            "low_uptime_day": 0,
            "low_uptime_week": 0,
            "low_success_rate": 0,
            "bad_status": 0,
            "no_engines": 0,
            "passed": 0,
        }

        for instance in instances:
            # Check uptime thresholds
            if instance.uptime_day < MIN_UPTIME_DAY:
                stats["low_uptime_day"] += 1
                logger.debug(f"Skipping {instance.url}: low daily uptime ({instance.uptime_day:.1f}%)")
                continue

            if instance.uptime_week < MIN_UPTIME_WEEK:
                stats["low_uptime_week"] += 1
                logger.debug(f"Skipping {instance.url}: low weekly uptime ({instance.uptime_week:.1f}%)")
                continue

            # Check success rate
            if instance.success_rate < MIN_SUCCESS_RATE:
                stats["low_success_rate"] += 1
                logger.debug(f"Skipping {instance.url}: low success rate ({instance.success_rate:.1f}%)")
                continue

            # Check status code
            if instance.status_code != 200:
                stats["bad_status"] += 1
                logger.debug(f"Skipping {instance.url}: bad status code ({instance.status_code})")
                continue

            # Check if at least one required engine is available
            if not any(engine in instance.engines for engine in REQUIRED_ENGINES):
                stats["no_engines"] += 1
                logger.debug(f"Skipping {instance.url}: no required engines (has: {instance.engines[:5]})")
                continue

            stats["passed"] += 1
            healthy.append(instance)

        # Sort by health score (highest first)
        healthy.sort(key=lambda x: x.health_score, reverse=True)

        logger.info(f"Filtered to {len(healthy)} healthy instances")
        logger.info(f"Filter stats: {stats}")
        if healthy:
            logger.info("Top 5 instances by health score:")
            for i, instance in enumerate(healthy[:5], 1):
                logger.info(f"  {i}. {instance.url} (score: {instance.health_score:.1f})")

        return healthy

    def refresh_instances(self, force: bool = False) -> bool:
        """
        Refresh the instance list from searx.space.

        Args:
            force: Force refresh even if cache is still valid

        Returns:
            True if instances were refreshed successfully
        """
        # Check cache TTL
        if not force and self._last_fetch:
            age = (datetime.now() - self._last_fetch).total_seconds()
            if age < INSTANCE_CACHE_TTL_SECONDS:
                logger.debug(f"Instance cache still valid ({age:.0f}s old)")
                return True

        # Fetch and filter instances
        all_instances = self._fetch_instances_from_api()
        if not all_instances:
            logger.error("Failed to fetch any instances from searx.space")
            return False

        healthy_instances = self._filter_healthy_instances(all_instances)
        if not healthy_instances:
            logger.error("No healthy instances found after filtering")
            return False

        self._instances = healthy_instances
        self._last_fetch = datetime.now()
        self._current_index = 0  # Reset rotation

        logger.info(f"Instance pool refreshed: {len(self._instances)} healthy instances available")
        return True

    def get_instance(self) -> Optional[str]:
        """
        Get the current instance URL.

        Returns:
            Instance URL or None if no instances available
        """
        # Refresh if needed
        if not self._instances or not self._last_fetch:
            if not self.refresh_instances():
                return None

        # Check if cache expired
        age = (datetime.now() - self._last_fetch).total_seconds()
        if age >= INSTANCE_CACHE_TTL_SECONDS:
            self.refresh_instances()

        if not self._instances:
            return None

        # Get current instance
        instance = self._instances[self._current_index % len(self._instances)]
        logger.debug(
            f"Using instance {self._current_index % len(self._instances) + 1}/{len(self._instances)}: "
            f"{instance.url} (health: {instance.health_score:.1f})"
        )
        return instance.url

    def rotate_instance(self) -> Optional[str]:
        """
        Rotate to the next available instance.

        Returns:
            New instance URL or None if no instances available
        """
        if not self._instances:
            logger.warning("Cannot rotate: no instances available")
            return None

        # Mark current instance as failed
        if self._instances:
            current_url = self._instances[self._current_index % len(self._instances)].url
            self._instance_failure_counts[current_url] = (
                self._instance_failure_counts.get(current_url, 0) + 1
            )

        # Rotate to next
        self._current_index += 1
        new_url = self.get_instance()

        logger.info(f"Rotated to instance: {new_url}")
        return new_url

    def get_all_instances(self) -> List[SearXNGInstance]:
        """Get all available instances (sorted by health score)."""
        if not self._instances:
            self.refresh_instances()
        return self._instances.copy()

    def get_failure_stats(self) -> Dict[str, int]:
        """Get failure counts for all instances."""
        return self._instance_failure_counts.copy()


# Global singleton instance manager
_instance_manager: Optional[SearXNGInstanceManager] = None


def get_instance_manager() -> SearXNGInstanceManager:
    """Get the global SearXNG instance manager."""
    global _instance_manager
    if _instance_manager is None:
        _instance_manager = SearXNGInstanceManager()
    return _instance_manager
