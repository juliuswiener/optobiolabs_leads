"""
SearXNG search client.

Provides a lightweight wrapper around a SearXNG instance (default: http://localhost:8080).
Returns normalized results compatible with other search providers in this project
({"link", "title", "snippet"}).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry as _UrllibRetry
from concurrent.futures import ThreadPoolExecutor, as_completed
from tenacity import (
    Retrying,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from shared.config import config
from scrapers.searxng_instance_manager import get_instance_manager

logger = logging.getLogger(__name__)


class AllEnginesExhaustedError(Exception):
    """Raised when all SearXNG engines have been tried and all are rate-limited."""
    pass


# Engine priority lists for different search contexts
# We use ONE engine at a time and rotate when hitting rate limits

# General web search engines (for lab websites, LinkedIn, etc.)
GENERAL_WEB_ENGINES = [
    "yahoo",       # No documented limits, best for general web
    "bing",        # 200 pages max, good index
    "google",      # 50 pages, best quality but CAPTCHA risk
    "brave",       # 10 pages, good privacy
    "qwant",       # 5 pages, limited but works
    "duckduckgo",  # Use sparingly, aggressive blocking
]

# Academic search engines (for research papers)
# Based on SearXNG documentation and availability
ACADEMIC_ENGINES = [
    "openalex",         # OpenAlex - comprehensive scientific database with rich metadata
    "semantic scholar", # Semantic Scholar - AI-driven, 200M+ papers
    "pubmed",          # PubMed - biomedical literature (39M+ citations)
    "arxiv",           # ArXiv - physics, math, CS preprints (2.4M+ articles)
]

# Backward compatibility - default to general web engines
ENGINE_PRIORITY = GENERAL_WEB_ENGINES

# Engine context type
ENGINE_CONTEXTS = {
    "general": GENERAL_WEB_ENGINES,
    "academic": ACADEMIC_ENGINES,
}

# Global state for engine rotation (per context)
_current_engine_index = {}  # Now a dict: context -> index
_engine_lock = None
_consecutive_failures = {}  # Now a dict: context -> failure count


def _get_available_engines(base_url: str, context: str = "general") -> Dict[str, bool]:
    """
    Check which engines are currently available (not suspended) for a given context.

    Args:
        base_url: SearXNG instance URL
        context: Engine context ("general" or "academic")

    Returns a dict mapping engine name -> is_available (True/False)
    """
    # Get engine list for this context
    engine_list = ENGINE_CONTEXTS.get(context, GENERAL_WEB_ENGINES)

    try:
        # Make a test query to see which engines are suspended
        session = _get_session()
        # Use appropriate category for context
        category = "science" if context == "academic" else "general"
        resp = session.get(
            f"{base_url}/search",
            params={"q": "test", "format": "json", "categories": category},
            timeout=10  # Increased from 5 to 10 seconds
        )
        if resp.status_code == 200:
            data = resp.json()
            unresponsive = data.get("unresponsive_engines", [])

            # Create a set of suspended engine names
            suspended = set()
            for item in unresponsive:
                if isinstance(item, list) and len(item) >= 1:
                    suspended.add(item[0].lower())

            # Check which engines in this context are available
            available = {}
            for engine in engine_list:
                available[engine] = engine.lower() not in suspended

            logger.info(f"SearXNG available {context} engines: {[e for e, avail in available.items() if avail]}")
            logger.info(f"SearXNG suspended {context} engines: {[e for e, avail in available.items() if not avail]}")

            return available
    except Exception as e:
        logger.warning(f"Could not check SearXNG engine status for {context}: {e}")

    # Default to assuming all are available
    return {engine: True for engine in engine_list}


def _get_current_engine(base_url: str, context: str = "general") -> str:
    """
    Get the current engine to use based on rotation for a given context.
    Returns ONE engine at a time, rotating through available engines.

    Args:
        base_url: SearXNG instance URL
        context: Engine context ("general" or "academic")

    Returns:
        Single engine name to use
    """
    global _current_engine_index, _engine_lock

    # Initialize lock on first call
    if _engine_lock is None:
        import threading
        _engine_lock = threading.Lock()

    with _engine_lock:
        # Initialize index for this context if needed
        if context not in _current_engine_index:
            _current_engine_index[context] = 0

        available = _get_available_engines(base_url, context)
        engine_list = ENGINE_CONTEXTS.get(context, GENERAL_WEB_ENGINES)

        # Get list of available engines in priority order
        available_engines = [e for e in engine_list if available.get(e, False)]

        if not available_engines:
            logger.warning(f"No {context} engines reported as available, using first in priority list")
            return engine_list[0]

        # Get current engine (cycling through available engines)
        idx = _current_engine_index[context]
        current = available_engines[idx % len(available_engines)]

        logger.info(f"Using {context} engine: {current} (index {idx % len(available_engines)} of {len(available_engines)} available)")

        return current


def reset_engine_failures(context: str = "general") -> None:
    """
    Reset the consecutive failure counter for a given context (called on successful response).

    Args:
        context: Engine context ("general" or "academic")
    """
    global _consecutive_failures, _engine_lock

    if _engine_lock is None:
        import threading
        _engine_lock = threading.Lock()

    with _engine_lock:
        # Initialize counter for this context if needed
        if context not in _consecutive_failures:
            _consecutive_failures[context] = 0

        if _consecutive_failures[context] > 0:
            logger.debug(f"Resetting {context} failure counter (was {_consecutive_failures[context]})")
        _consecutive_failures[context] = 0


def rotate_to_next_engine(base_url: str, context: str = "general") -> tuple[str, bool]:
    """
    Rotate to the next available engine for a given context (called when hitting rate limits).

    Args:
        base_url: SearXNG instance URL
        context: Engine context ("general" or "academic")

    Returns:
        Tuple of (engine_name, all_exhausted)
        all_exhausted is True if we've tried all available engines
    """
    global _current_engine_index, _engine_lock, _consecutive_failures

    if _engine_lock is None:
        import threading
        _engine_lock = threading.Lock()

    with _engine_lock:
        # Initialize for this context if needed
        if context not in _current_engine_index:
            _current_engine_index[context] = 0
        if context not in _consecutive_failures:
            _consecutive_failures[context] = 0

        _current_engine_index[context] += 1
        _consecutive_failures[context] += 1

        available = _get_available_engines(base_url, context)
        engine_list = ENGINE_CONTEXTS.get(context, GENERAL_WEB_ENGINES)
        available_engines = [e for e in engine_list if available.get(e, False)]

        if not available_engines:
            logger.warning(f"No {context} engines available after rotation")
            return engine_list[0], True

        # Check if we've tried all engines
        all_exhausted = _consecutive_failures[context] >= len(available_engines)

        idx = _current_engine_index[context]
        next_engine = available_engines[idx % len(available_engines)]

        if all_exhausted:
            logger.error(f"⚠️  ALL {context} SearXNG engines exhausted ({len(available_engines)} engines tried)")
        else:
            logger.warning(f"Rotating to next {context} engine: {next_engine} ({_consecutive_failures[context]}/{len(available_engines)} tried)")

        return next_engine, all_exhausted


def _get_base_url(use_dynamic_instances: bool = True) -> str:
    """
    Get the base URL for SearXNG.

    Args:
        use_dynamic_instances: If True, use dynamic instance manager (public instances)
                              If False, use configured instance from env

    Returns:
        Base URL for SearXNG instance
    """
    # If dynamic instances enabled, try to get from instance manager
    if use_dynamic_instances:
        try:
            manager = get_instance_manager()
            instance_url = manager.get_instance()
            if instance_url:
                logger.debug(f"Using dynamic instance: {instance_url}")
                return instance_url
            else:
                logger.warning("Instance manager returned no instances, falling back to configured URL")
        except Exception as e:
            logger.warning(f"Failed to get dynamic instance: {e}, falling back to configured URL")

    # Fall back to env override or local default
    base = (
        getattr(config.env, "searxng_base_url", None) or "http://localhost:8080"
    ).rstrip("/")
    return base


def _get_timeout() -> int:
    try:
        return int(getattr(config.app.scrapers.shared, "requests_timeout_seconds", 15))
    except Exception:
        return 15


_SESSION: Optional[requests.Session] = None


def _get_session() -> requests.Session:
    global _SESSION
    if _SESSION is not None:
        return _SESSION
    s = requests.Session()
    # Configure connection pooling and basic retries at HTTP layer
    retries = _UrllibRetry(
        total=0, backoff_factor=0
    )  # disable urllib3 built-in retries; handled by tenacity
    adapter = HTTPAdapter(pool_connections=32, pool_maxsize=32, max_retries=retries)
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    _SESSION = s
    return s


def search_searxng(
    query: str,
    num_results: int = 5,
    *,
    categories: Optional[str] = None,
    engines: Optional[List[str]] = None,
    language: Optional[str] = None,
    time_range: Optional[str] = None,
    pageno: int = 1,
    auto_select_engines: bool = True,
    use_dynamic_instances: bool = False,  # Disabled: public instances are rate-limited
    max_instance_retries: int = 3,  # Max instances to try before giving up
    context: str = "general",  # Engine context: "general" or "academic"
) -> List[Dict[str, Any]]:
    """
    Perform a SearXNG search and return a list of normalized results.

    Args:
        query: Search query
        num_results: Maximum number of results to return
        categories: SearXNG category (if None, auto-set based on context)
        engines: Specific engines to use (if None and auto_select_engines=True, auto-selects based on context)
        auto_select_engines: If True and engines=None, automatically select best available engines
        use_dynamic_instances: If True, use dynamic instance manager for rotation
        max_instance_retries: Maximum number of instances to try
        context: Engine context - "general" (web search) or "academic" (research papers)

    Returns list of dicts with keys: link, title, snippet, plus any passthrough fields.
    """
    # Use configured instance (dynamic instances disabled due to rate limiting)
    base_url = _get_base_url(use_dynamic_instances=use_dynamic_instances)
    url = f"{base_url}/search"

    # Auto-set category based on context if not explicitly provided
    if categories is None:
        categories = "science" if context == "academic" else "general"

    # Auto-select engine if not specified (use ONE engine at a time)
    if engines is None and auto_select_engines:
        single_engine = _get_current_engine(base_url, context=context)
        engines = [single_engine]  # Use only one engine

    params: Dict[str, Any] = {
        "q": query,
        "format": "json",
        "pageno": max(1, int(pageno)),
        "categories": categories or "general",
    }
    if engines:
        params["engines"] = ",".join(engines)
    if language:
        params["language"] = language
    if time_range:
        params["time_range"] = time_range

    headers = {}
    try:
        ua = getattr(config.app.scrapers.shared, "user_agent", None)
        if ua:
            headers["User-Agent"] = ua
    except Exception:
        pass

    try:
        session = _get_session()
        for attempt in Retrying(
            stop=stop_after_attempt(
                getattr(config.app.scrapers.shared, "retry_max_attempts", 3)
            ),
            wait=wait_exponential(
                multiplier=1,
                min=getattr(
                    config.app.scrapers.shared, "retry_wait_initial_seconds", 2
                ),
                max=getattr(config.app.scrapers.shared, "retry_wait_max_seconds", 10),
            ),
            retry=retry_if_exception_type((requests.RequestException, ValueError)),
            reraise=True,
        ):
            with attempt:
                resp = session.get(
                    url, params=params, headers=headers, timeout=_get_timeout()
                )

                # Log HTTP 429 errors and check if all engines exhausted
                if resp.status_code == 429:
                    logger.warning(f"⚠️  HTTP 429 rate limit from {base_url}")
                    next_engine, all_exhausted = rotate_to_next_engine(base_url, context=context)

                    if all_exhausted:
                        # All engines tried and all rate-limited - signal to switch providers
                        raise AllEnginesExhaustedError(
                            f"All {context} SearXNG engines exhausted (all rate-limited). Switch to fallback provider."
                        )

                    # More engines to try - raise ValueError to trigger retry
                    raise ValueError(f"HTTP {resp.status_code}")

                if resp.status_code != 200:
                    raise ValueError(f"HTTP {resp.status_code}")

                # Success! Reset failure counter
                reset_engine_failures(context=context)

                data = resp.json()
                items = data.get("results", []) if isinstance(data, dict) else []
                out: List[Dict[str, Any]] = []
                for it in items:
                    try:
                        link = it.get("url") or it.get("link")
                        title = it.get("title")
                        snippet = it.get("content") or it.get("snippet")
                        if not link:
                            continue
                        out.append({"link": link, "title": title, "snippet": snippet})
                        if len(out) >= num_results:
                            break
                    except Exception:
                        continue
                logger.debug(
                    "SearXNG returned %d results for query '%s' from %s",
                    len(out),
                    query,
                    base_url,
                )
                return out
    except AllEnginesExhaustedError:
        # Re-raise this specific error so callers can switch to fallback provider
        raise
    except Exception as e:
        logger.error("SearXNG search error for query '%s': %s", query, e)
        return []


def search_searxng_batch(
    queries: List[str],
    *,
    num_results: int = 5,
    categories: Optional[str] = None,
    engines: Optional[List[str]] = None,
    language: Optional[str] = None,
    time_range: Optional[str] = None,
    pageno: int = 1,
    max_workers: Optional[int] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Run multiple SearXNG queries concurrently.

    Returns a mapping from query -> normalized results list.
    """
    if not queries:
        return {}
    workers = max_workers or min(8, len(queries))
    results: Dict[str, List[Dict[str, Any]]] = {}

    def _task(q: str) -> List[Dict[str, Any]]:
        return search_searxng(
            q,
            num_results=num_results,
            categories=categories,
            engines=engines,
            language=language,
            time_range=time_range,
            pageno=pageno,
        )

    with ThreadPoolExecutor(max_workers=workers) as ex:
        future_map = {ex.submit(_task, q): q for q in queries}
        for fut in as_completed(future_map):
            q = future_map[fut]
            try:
                results[q] = fut.result()
            except AllEnginesExhaustedError:
                # If any query exhausts all engines, all engines are rate-limited
                # Cancel remaining queries and re-raise to signal provider switch
                logger.error("All SearXNG engines exhausted during batch search")
                for f in future_map:
                    f.cancel()
                raise
            except Exception as e:
                logger.error("SearXNG batch query failed for '%s': %s", q, e)
                results[q] = []
    return results


def search_academic_papers_searxng_parallel(
    query: str,
    num_results: int = 10,
    *,
    engines: Optional[List[str]] = None,
    time_range: Optional[str] = None,
    language: str = "en",
    max_workers: int = 4,
    results_per_page: int = 250,
) -> List[Dict[str, Any]]:
    """
    Search for academic papers across ALL academic engines in parallel.

    This searches multiple academic engines (OpenAlex, Semantic Scholar, PubMed, ArXiv)
    concurrently and merges the results, removing duplicates based on URL.

    Args:
        query: Search query (e.g., "optogenetics neural circuits")
        num_results: Maximum number of results to return from EACH engine
        engines: Specific academic engines to use (if None, uses all ACADEMIC_ENGINES)
        time_range: Optional time range filter (e.g., "year", "month")
        language: Language code (default: "en")
        max_workers: Maximum number of concurrent engine queries
        results_per_page: Number of results to request per page (default: 250)

    Returns:
        List of dicts with keys: link, title, snippet, engine (source engine name)

    Example:
        >>> results = search_academic_papers_searxng_parallel(
        ...     "optogenetics",
        ...     num_results=1000,
        ...     results_per_page=500  # Request 500 results per page
        ... )
        >>> print(f"Found {len(results)} papers from {len(set(r['engine'] for r in results))} engines")
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    # Use all academic engines if not specified
    engines_to_search = engines or ACADEMIC_ENGINES

    logger.info(f"Searching {len(engines_to_search)} engines in parallel: {engines_to_search}")

    # Search each engine in parallel
    all_results = []
    seen_urls = set()

    def search_single_engine(engine: str) -> tuple[str, List[Dict[str, Any]]]:
        """Search a single engine with pagination and return (engine_name, results)."""
        try:
            logger.debug(f"Querying engine: {engine}")
            all_results = []
            page = 1
            max_pages = 100  # Safety limit to prevent infinite loops

            while len(all_results) < num_results and page <= max_pages:
                page_results = search_searxng(
                    query=query,
                    num_results=min(results_per_page, num_results - len(all_results)),  # Request up to results_per_page per page
                    engines=[engine],
                    time_range=time_range,
                    language=language,
                    context="academic",
                    auto_select_engines=False,
                    pageno=page,
                )

                if not page_results:
                    # No more results from this engine
                    break

                all_results.extend(page_results)
                page += 1

                # Log progress for large requests
                if num_results > 50 and page % 5 == 0:
                    logger.debug(f"  {engine}: page {page}, {len(all_results)} results so far")

            logger.info(f"  ✓ {engine}: {len(all_results)} results ({page-1} pages)")
            return engine, all_results[:num_results]  # Trim to exact limit
        except Exception as e:
            logger.warning(f"  ✗ {engine} failed: {e}")
            return engine, []

    # Execute searches in parallel
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_engine = {
            executor.submit(search_single_engine, engine): engine
            for engine in engines_to_search
        }

        for future in as_completed(future_to_engine):
            engine_name, results = future.result()

            # Add engine name to each result and deduplicate by URL
            for result in results:
                url = result.get("link")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    result["engine"] = engine_name  # Track which engine found this
                    all_results.append(result)

    logger.info(f"Combined results: {len(all_results)} unique papers from {len(engines_to_search)} engines")

    return all_results


def search_academic_papers_searxng(
    query: str,
    num_results: int = 10,
    *,
    engines: Optional[List[str]] = None,
    time_range: Optional[str] = None,
    language: str = "en",
    parallel: bool = True,
) -> List[Dict[str, Any]]:
    """
    Search for academic papers using SearXNG with academic engines.

    By default, searches ALL academic engines in parallel for comprehensive coverage.
    Set parallel=False to use the old single-engine rotation behavior.

    Args:
        query: Search query (e.g., "optogenetics neural circuits")
        num_results: Maximum number of results to return (per engine if parallel=True)
        engines: Specific academic engines to use (if None, auto-selects from ACADEMIC_ENGINES)
        time_range: Optional time range filter (e.g., "year", "month")
        language: Language code (default: "en")
        parallel: If True, search all engines in parallel (default); if False, use single engine

    Returns:
        List of dicts with keys: link, title, snippet, engine (if parallel=True)

    Example:
        >>> results = search_academic_papers_searxng(
        ...     "optogenetics",
        ...     num_results=20,
        ...     time_range="year"
        ... )
        >>> for r in results:
        ...     print(f"{r['title']}: {r['link']}")
    """
    if parallel:
        return search_academic_papers_searxng_parallel(
            query=query,
            num_results=num_results,
            engines=engines,
            time_range=time_range,
            language=language,
        )
    else:
        # Old behavior: single engine with rotation
        return search_searxng(
            query=query,
            num_results=num_results,
            engines=engines,
            time_range=time_range,
            language=language,
            context="academic",
            auto_select_engines=True,
        )
