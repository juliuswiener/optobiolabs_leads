"""
SearXNG search integration for OptoLeads.

Provides Prefect tasks for searching via SearXNG metasearch engine.
"""

import os
import logging
from typing import List, Dict, Any, Optional
from datetime import timedelta
import requests
from utils.search_cost_tracker import get_search_cost_tracker

logger = logging.getLogger(__name__)


def search_searxng(
    query: str,
    max_results: int = 10,
    categories: Optional[str] = None,
    engines: Optional[str] = None,
    language: str = "en",
    time_range: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Search using SearXNG.

    Args:
        query: Search query
        max_results: Maximum number of results to return
        categories: Comma-separated categories (e.g., "general,science")
        engines: Comma-separated engines to use (e.g., "google,bing")
        language: Language code (default: "en")
        time_range: Time range filter (e.g., "day", "week", "month", "year")

    Returns:
        List of search results with keys: title, url, content, engine

    Example:
        ... def search_flow():
        ...     results = search_searxng(
        ...         "optogenetics research",
        ...         max_results=5
        ...     )
        ...     for result in results:
        ...         print(f"{result['title']}: {result['url']}")

    Raises:
        ValueError: If SEARXNG_BASE_URL is not set
        requests.RequestException: If search request fails
    """
    # Get SearXNG base URL
    searxng_base = os.getenv("SEARXNG_BASE_URL")
    if not searxng_base:
        raise ValueError("SEARXNG_BASE_URL environment variable not set")

    # Build search parameters
    params = {
        "q": query,
        "format": "json",
        "language": language,
    }

    if categories:
        params["categories"] = categories
    if engines:
        params["engines"] = engines
    if time_range:
        params["time_range"] = time_range

    # Make request
    response = requests.get(
        f"{searxng_base}/search",
        params=params,
        timeout=30,
    )
    response.raise_for_status()

    # Parse results
    data = response.json()
    results = data.get("results", [])

    # Format results
    formatted_results = []
    for result in results[:max_results]:
        formatted_results.append({
            "title": result.get("title", ""),
            "url": result.get("url", ""),
            "content": result.get("content", ""),
            "engine": result.get("engine", "unknown"),
            "score": result.get("score", 0),
        })

    # Track API usage (SearXNG is free/self-hosted, so cost is $0)
    tracker = get_search_cost_tracker()
    tracker.track_search(
        provider="searxng",
        query=query,
        result_count=len(formatted_results),
        context="searxng_search",
        metadata={
            "categories": categories,
            "engines": engines,
            "language": language,
            "time_range": time_range
        },
        success=True
    )

    # Log for Prefect UI (SearXNG is free)
    logger.info(
        f"SearXNG search completed: {len(formatted_results)} results, "
        f"cost: $0.00 (free/self-hosted), query: '{query[:50]}...'"
    )

    return formatted_results


def search_linkedin_searxng(
    name: str,
    affiliation: Optional[str] = None,
    max_results: int = 5,
) -> List[Dict[str, Any]]:
    """
    Search for LinkedIn profiles using SearXNG.

    Args:
        name: Person's name
        affiliation: Organization/university name (optional)
        max_results: Maximum number of results

    Returns:
        List of LinkedIn profile URLs with metadata

    Example:
        ... def find_profile():
        ...     profiles = search_linkedin_searxng(
        ...         "John Doe",
        ...         affiliation="MIT"
        ...     )
        ...     return profiles[0]["url"] if profiles else None
    """
    # Build search query
    if affiliation:
        query = f'"{name}" {affiliation} site:linkedin.com/in'
    else:
        query = f'"{name}" site:linkedin.com/in'

    # Search
    results = search_searxng(query, max_results=max_results)

    # Filter for LinkedIn URLs
    linkedin_results = []
    for result in results:
        url = result["url"]
        if "linkedin.com/in/" in url:
            linkedin_results.append({
                "url": url,
                "title": result["title"],
                "content": result["content"],
                "name": name,
                "affiliation": affiliation,
            })

    return linkedin_results


def search_lab_website_searxng(
    researcher_name: str,
    affiliation: str,
    keywords: Optional[List[str]] = None,
    max_results: int = 10,
) -> List[Dict[str, Any]]:
    """
    Search for researcher's lab website using SearXNG.

    Args:
        researcher_name: Researcher's name
        affiliation: Organization/university
        keywords: Additional keywords (e.g., ["optogenetics", "neuroscience"])
        max_results: Maximum number of results

    Returns:
        List of potential lab website URLs with metadata

    Example:
        ... def find_lab():
        ...     results = search_lab_website_searxng(
        ...         "Karl Deisseroth",
        ...         "Stanford University",
        ...         keywords=["optogenetics"]
        ...     )
        ...     return results[0]["url"] if results else None
    """
    # Build search query
    query_parts = [f'"{researcher_name}"', affiliation, "lab"]

    if keywords:
        query_parts.extend(keywords)

    query = " ".join(query_parts)

    # Search
    results = search_searxng(query, max_results=max_results, categories="science,general")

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
            "score": score + result.get("score", 0),
            "researcher_name": researcher_name,
            "affiliation": affiliation,
        })

    # Sort by score
    scored_results.sort(key=lambda x: x["score"], reverse=True)

    return scored_results
