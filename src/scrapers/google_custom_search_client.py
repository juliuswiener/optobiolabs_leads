"""
Google Custom Search API client.

Provides a simple wrapper around Google's Custom Search JSON API for web searches.
Returns normalized results compatible with other search providers.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from tenacity import (
    Retrying,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from shared.config import config

logger = logging.getLogger(__name__)

# Google Custom Search API endpoint
GOOGLE_CSE_API_URL = "https://www.googleapis.com/customsearch/v1"

# Rate limiting: 100 queries per day free tier, can purchase more
# Recommended to use with caution to avoid quota exhaustion
DEFAULT_DAILY_QUOTA = 100


def _get_api_key() -> Optional[str]:
    """Get Google API key from config."""
    return getattr(config.env, "google_api_key", None)


def _get_cse_id() -> Optional[str]:
    """Get Google Custom Search Engine ID from config."""
    return getattr(config.env, "google_cse_id", None)


def _get_timeout() -> int:
    """Get request timeout from config."""
    try:
        return int(getattr(config.app.scrapers.shared, "requests_timeout_seconds", 15))
    except Exception:
        return 15


def search_google_cse(
    query: str,
    num_results: int = 10,
    *,
    start_index: int = 1,
    safe_search: str = "off",
    language: str = "en",
    date_restrict: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Perform a Google Custom Search and return normalized results.

    Args:
        query: Search query
        num_results: Maximum number of results to return (max 10 per request)
        start_index: Starting index for results (1-based, for pagination)
        safe_search: Safe search setting ("off", "medium", "high")
        language: Language code (e.g., "en", "es")
        date_restrict: Date restriction (e.g., "d5" for last 5 days, "m3" for last 3 months)

    Returns:
        List of dicts with keys: link, title, snippet

    Raises:
        ValueError: If API key or CSE ID not configured
    """
    api_key = _get_api_key()
    cse_id = _get_cse_id()

    if not api_key:
        raise ValueError("GOOGLE_API_KEY not configured in environment")
    if not cse_id:
        raise ValueError("GOOGLE_CSE_ID not configured in environment")

    # Google CSE API only returns max 10 results per request
    num_results = min(num_results, 10)

    params: Dict[str, Any] = {
        "key": api_key,
        "cx": cse_id,
        "q": query,
        "num": num_results,
        "start": start_index,
        "safe": safe_search,
        "lr": f"lang_{language}",
    }

    if date_restrict:
        params["dateRestrict"] = date_restrict

    try:
        for attempt in Retrying(
            stop=stop_after_attempt(
                getattr(config.app.scrapers.shared, "retry_max_attempts", 3)
            ),
            wait=wait_exponential(
                multiplier=1,
                min=getattr(config.app.scrapers.shared, "retry_wait_initial_seconds", 2),
                max=getattr(config.app.scrapers.shared, "retry_wait_max_seconds", 10),
            ),
            retry=retry_if_exception_type((requests.RequestException, ValueError)),
            reraise=True,
        ):
            with attempt:
                resp = requests.get(
                    GOOGLE_CSE_API_URL,
                    params=params,
                    timeout=_get_timeout(),
                )

                # Check for rate limiting (429) or quota exceeded (403)
                if resp.status_code == 429:
                    logger.warning("⚠️  Google CSE rate limit (HTTP 429)")
                    raise ValueError(f"HTTP {resp.status_code}")
                elif resp.status_code == 403:
                    error_data = resp.json()
                    error_msg = error_data.get("error", {}).get("message", "Unknown error")
                    if "quota" in error_msg.lower():
                        logger.error(f"⚠️  Google CSE quota exceeded: {error_msg}")
                    else:
                        logger.error(f"⚠️  Google CSE access forbidden: {error_msg}")
                    raise ValueError(f"HTTP {resp.status_code}: {error_msg}")
                elif resp.status_code != 200:
                    raise ValueError(f"HTTP {resp.status_code}")

                data = resp.json()

                # Extract search results
                items = data.get("items", [])
                results: List[Dict[str, Any]] = []

                for item in items:
                    try:
                        link = item.get("link")
                        title = item.get("title")
                        snippet = item.get("snippet")

                        if not link:
                            continue

                        results.append({
                            "link": link,
                            "title": title,
                            "snippet": snippet,
                        })

                    except Exception as e:
                        logger.debug(f"Failed to parse result item: {e}")
                        continue

                logger.debug(
                    f"Google CSE returned {len(results)} results for query '{query}'"
                )
                return results

    except Exception as e:
        logger.error(f"Google CSE search error for query '{query}': {e}")
        return []


def search_google_cse_batch(
    queries: List[str],
    *,
    num_results: int = 10,
    start_index: int = 1,
    safe_search: str = "off",
    language: str = "en",
    date_restrict: Optional[str] = None,
    max_workers: Optional[int] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Run multiple Google CSE queries concurrently.

    Args:
        queries: List of search queries
        num_results: Maximum results per query
        start_index: Starting index for pagination
        safe_search: Safe search setting
        language: Language code
        date_restrict: Date restriction
        max_workers: Max concurrent workers (default: min(5, len(queries)))

    Returns:
        Mapping from query -> results list
    """
    if not queries:
        return {}

    # Limit concurrency to avoid hammering the API
    workers = max_workers or min(5, len(queries))
    results: Dict[str, List[Dict[str, Any]]] = {}

    def _task(q: str) -> List[Dict[str, Any]]:
        return search_google_cse(
            q,
            num_results=num_results,
            start_index=start_index,
            safe_search=safe_search,
            language=language,
            date_restrict=date_restrict,
        )

    with ThreadPoolExecutor(max_workers=workers) as ex:
        future_map = {ex.submit(_task, q): q for q in queries}
        for fut in as_completed(future_map):
            q = future_map[fut]
            try:
                results[q] = fut.result()
            except Exception as e:
                logger.error(f"Google CSE batch query failed for '{q}': {e}")
                results[q] = []

    return results
