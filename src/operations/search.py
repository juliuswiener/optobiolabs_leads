"""
Unified search tasks with fallback logic.

Provides Google CSE, SearXNG, and Tavily search with automatic fallback.
"""

import os
from typing import List, Dict, Any, Optional, Literal
from datetime import timedelta
import logging
from googleapiclient.discovery import build
from operations.searxng import search_searxng
from utils.search_cost_tracker import get_search_cost_tracker

logger = logging.getLogger(__name__)

try:
    from tavily import TavilyClient
except ImportError:
    TavilyClient = None

SearchEngine = Literal["google_cse", "searxng", "tavily", "auto"]


def search_google_cse(
    query: str,
    max_results: int = 10,
    site_search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Search using Google Custom Search Engine.

    Args:
        query: Search query
        max_results: Maximum number of results (max 10 per request)
        site_search: Restrict search to specific site (e.g., "linkedin.com")

    Returns:
        List of search results with keys: title, url, snippet

    Example:
        ... def search_flow():
        ...     results = search_google_cse(
        ...         "optogenetics research",
        ...         max_results=5
        ...     )
        ...     for result in results:
        ...         print(f"{result['title']}: {result['url']}")

    Raises:
        ValueError: If GOOGLE_API_KEY or GOOGLE_CSE_ID not set
        Exception: If search request fails
    """
    # Get credentials
    api_key = os.getenv("GOOGLE_API_KEY")
    cse_id = os.getenv("GOOGLE_CSE_ID")

    if not api_key or not cse_id:
        raise ValueError("GOOGLE_API_KEY and GOOGLE_CSE_ID must be set")

    # Build service
    service = build("customsearch", "v1", developerKey=api_key)

    # Build request parameters
    params = {
        "q": query,
        "cx": cse_id,
        "num": min(max_results, 10),  # Google CSE max is 10 per request
    }

    if site_search:
        params["siteSearch"] = site_search
        params["siteSearchFilter"] = "i"  # Include results from site

    # Execute search
    result = service.cse().list(**params).execute()

    # Format results
    items = result.get("items", [])
    formatted_results = []

    for item in items:
        formatted_results.append({
            "title": item.get("title", ""),
            "url": item.get("link", ""),
            "content": item.get("snippet", ""),
            "engine": "google_cse",
        })

    # Track API usage
    tracker = get_search_cost_tracker()
    tracking_result = tracker.track_search(
        provider="google_cse",
        query=query,
        result_count=len(formatted_results),
        context="google_cse_search",
        metadata={"site_search": site_search} if site_search else None,
        success=True
    )

    # Log cost information for Prefect UI
    cost = tracking_result["cost_usd"]
    logger.info(
        f"Google CSE search completed: {len(formatted_results)} results, "
        f"cost: ${cost:.6f}, query: '{query[:50]}...'"
    )

    return formatted_results


def search_tavily(
    query: str,
    max_results: int = 10,
) -> List[Dict[str, Any]]:
    """
    Search using Tavily API.

    Args:
        query: Search query
        max_results: Maximum number of results to return

    Returns:
        List of search results with title, url, content

    Example:
        >>> results = search_tavily("optogenetics research", max_results=5)
        >>> print(f"Found {len(results)} results")
    """
    if TavilyClient is None:
        raise ImportError("tavily-python package not installed")

    tavily_api_key = os.getenv("TAVILY_API_KEY")
    if not tavily_api_key:
        raise ValueError("TAVILY_API_KEY environment variable not set")

    client = TavilyClient(api_key=tavily_api_key)

    # Execute search
    response = client.search(
        query=query,
        search_depth="advanced",
        max_results=max_results,
    )

    # Format results
    formatted_results = []
    for item in response.get("results", []):
        if item.get("url"):
            formatted_results.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "content": item.get("content", ""),
                "score": item.get("score", 0),
                "engine": "tavily",
            })

    # Track API usage
    tracker = get_search_cost_tracker()
    tracking_result = tracker.track_search(
        provider="tavily",
        query=query,
        result_count=len(formatted_results),
        context="tavily_search",
        success=True
    )

    # Log cost information for Prefect UI
    cost = tracking_result["cost_usd"]
    logger.info(
        f"Tavily search completed: {len(formatted_results)} results, "
        f"cost: ${cost:.6f}, query: '{query[:50]}...'"
    )

    return formatted_results


def search_with_fallback(
    query: str,
    max_results: int = 10,
    engine: SearchEngine = "auto",
    site_search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Search with automatic fallback.

    Tries search engines in order:
    1. SearXNG (if available and engine is "auto" or "searxng")
    2. Google CSE (if available and SearXNG fails or engine is "google_cse")
    3. Tavily (if available and previous engines fail or engine is "tavily")

    Args:
        query: Search query
        max_results: Maximum number of results
        engine: Search engine to use ("google_cse", "searxng", "tavily", "auto")
        site_search: Restrict search to specific site (optional)

    Returns:
        List of search results

    Example:
        ... def search_flow():
        ...     # Try SearXNG → Google CSE → Tavily
        ...     results = search_with_fallback(
        ...         "optogenetics research",
        ...         max_results=5,
        ...         engine="auto"
        ...     )
        ...     return results

    Raises:
        Exception: If all search engines fail
    """
    errors = []

    # Debug logging
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"search_with_fallback called with engine={engine}")

    # Try SearXNG first if engine is "auto" or "searxng"
    if engine in ["auto", "searxng"]:
        logger.info("Trying SearXNG...")
        try:
            searxng_base = os.getenv("SEARXNG_BASE_URL")
            if searxng_base:
                results = search_searxng(query, max_results=max_results)
                if results:
                    return results
                else:
                    errors.append("SearXNG returned no results")
            else:
                errors.append("SearXNG not configured (SEARXNG_BASE_URL not set)")
        except Exception as e:
            errors.append(f"SearXNG failed: {str(e)}")

    # Try Google CSE if SearXNG failed or engine is "google_cse"
    if engine in ["auto", "google_cse"]:
        logger.info("Trying Google CSE...")
        try:
            google_api_key = os.getenv("GOOGLE_API_KEY")
            google_cse_id = os.getenv("GOOGLE_CSE_ID")

            if google_api_key and google_cse_id:
                results = search_google_cse(
                    query,
                    max_results=max_results,
                    site_search=site_search
                )
                if results:
                    return results
                else:
                    errors.append("Google CSE returned no results")
            else:
                errors.append("Google CSE not configured (missing API key or CSE ID)")
        except Exception as e:
            errors.append(f"Google CSE failed: {str(e)}")

    # Try Tavily if previous engines failed or engine is "tavily"
    if engine in ["auto", "tavily"]:
        logger.info("Trying Tavily...")
        try:
            tavily_api_key = os.getenv("TAVILY_API_KEY")

            if TavilyClient and tavily_api_key:
                results = search_tavily(
                    query,
                    max_results=max_results
                )
                if results:
                    return results
                else:
                    errors.append("Tavily returned no results")
            else:
                if not TavilyClient:
                    errors.append("Tavily not available (tavily-python not installed)")
                else:
                    errors.append("Tavily not configured (TAVILY_API_KEY not set)")
        except Exception as e:
            errors.append(f"Tavily failed: {str(e)}")

    # All engines failed
    logger.error(f"All {len(errors)} search engines failed. Errors collected: {errors}")
    error_msg = "All search engines failed:\n" + "\n".join(f"  - {e}" for e in errors)
    raise Exception(error_msg)


def search_linkedin_profile(
    name: str,
    affiliation: Optional[str] = None,
    engine: SearchEngine = "auto",
    max_results: int = 5,
) -> List[Dict[str, Any]]:
    """
    Search for LinkedIn profile.

    Args:
        name: Person's name
        affiliation: Organization/university (optional)
        engine: Search engine to use
        max_results: Maximum number of results

    Returns:
        List of LinkedIn profile URLs with metadata

    Example:
        ... def find_linkedin():
        ...     profiles = search_linkedin_profile(
        ...         "John Doe",
        ...         affiliation="MIT",
        ...         engine="auto"
        ...     )
        ...     return profiles[0]["url"] if profiles else None
    """
    # Build search query
    if affiliation:
        query = f'"{name}" {affiliation} site:linkedin.com/in'
    else:
        query = f'"{name}" site:linkedin.com/in'

    # Search with fallback
    results = search_with_fallback(
        query,
        max_results=max_results,
        engine=engine,
        site_search="linkedin.com"
    )

    # Filter for LinkedIn URLs
    linkedin_results = []
    for result in results:
        url = result["url"]
        if "linkedin.com/in/" in url:
            linkedin_results.append({
                "url": url,
                "title": result["title"],
                "content": result["content"],
                "engine": result.get("engine", "unknown"),
                "name": name,
                "affiliation": affiliation,
            })

    return linkedin_results


def search_lab_website(
    researcher_name: str,
    affiliation: str,
    keywords: Optional[List[str]] = None,
    engine: SearchEngine = "auto",
    max_results: int = 10,
) -> List[Dict[str, Any]]:
    """
    Search for researcher's lab website.

    Args:
        researcher_name: Researcher's name
        affiliation: Organization/university
        keywords: Additional keywords (e.g., ["optogenetics"])
        engine: Search engine to use
        max_results: Maximum number of results

    Returns:
        List of potential lab website URLs with scores

    Example:
        ... def find_lab():
        ...     results = search_lab_website(
        ...         "Karl Deisseroth",
        ...         "Stanford University",
        ...         keywords=["optogenetics"],
        ...         engine="auto"
        ...     )
        ...     return results[0]["url"] if results else None
    """
    # Build search query
    query_parts = [f'"{researcher_name}"', affiliation, "lab"]

    if keywords:
        query_parts.extend(keywords)

    query = " ".join(query_parts)

    # Search with fallback
    results = search_with_fallback(query, max_results=max_results, engine=engine)

    # Score and filter results
    scored_results = []
    for result in results:
        url = result["url"]
        title = result["title"].lower()
        content = result["content"].lower()

        # Calculate relevance score
        score = 0

        # Boost if URL contains affiliation domain
        if any(word in url.lower() for word in affiliation.lower().split()):
            score += 10

        # Boost if title/content contains researcher name
        name_parts = researcher_name.lower().split()
        if any(part in title or part in content for part in name_parts):
            score += 5

        # Boost if contains "lab" or "research"
        if "lab" in title or "research" in title:
            score += 3

        # Boost for .edu domains
        if ".edu" in url or ".ac." in url:
            score += 2

        scored_results.append({
            "url": url,
            "title": result["title"],
            "content": result["content"],
            "score": score,
            "engine": result.get("engine", "unknown"),
            "researcher_name": researcher_name,
            "affiliation": affiliation,
        })

    # Sort by score
    scored_results.sort(key=lambda x: x["score"], reverse=True)

    return scored_results
