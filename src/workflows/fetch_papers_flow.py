"""
Flow for fetching academic papers using SearXNG + Semantic Scholar.

This flow uses the new unified fetching approach that:
1. Searches across OpenAlex, PubMed, ArXiv via SearXNG (all engines combined)
2. Enriches papers with Semantic Scholar metadata
3. Enriches authors with Semantic Scholar details
4. Stores everything to MongoDB
"""

from typing import Dict, Any, Optional

from operations.academic_scraping import fetch_academic_papers


def fetch_papers_flow(
    query: str,
    max_results: int = 50,
    api_key: Optional[str] = None,
    enrich_authors: bool = True,
    store_to_db: bool = True,
) -> Dict[str, Any]:
    """
    Fetch and enrich academic papers using the unified SearXNG + Semantic Scholar approach.

    This replaces the old multi-source approach. Now all sources (OpenAlex, PubMed, ArXiv)
    are searched together via SearXNG, then enriched with Semantic Scholar.

    Args:
        query: Search query (e.g., "optogenetics neural circuits")
        max_results: Maximum number of papers to fetch
        api_key: Semantic Scholar API key (optional, for higher rate limits)
        enrich_authors: Whether to enrich each author with Semantic Scholar data
        store_to_db: Whether to store results in MongoDB

    Returns:
        Dict with:
            - success: Whether operation succeeded
            - papers_found: Number of papers found via SearXNG
            - papers_enriched: Number of papers enriched with Semantic Scholar
            - authors_enriched: Number of authors enriched
            - papers_stored: Number of papers stored to DB
            - authors_stored: Number of authors stored to DB
            - papers: List of enriched paper dicts
            - errors: List of errors encountered

    Example:
        >>> results = fetch_papers_flow(
        ...     query="optogenetics",
        ...     max_results=50,
        ...     enrich_authors=True
        ... )
        >>> print(f"Found {results['papers_enriched']} enriched papers")
        >>> print(f"Enriched {results['authors_enriched']} authors")
    """
    return fetch_academic_papers(
        query=query,
        max_results=max_results,
        api_key=api_key,
        enrich_authors=enrich_authors,
        store_to_db=store_to_db,
    )


# Backward compatibility - old flow names still work
def fetch_arxiv_flow(query: str, max_articles: int = 100, **kwargs) -> Dict[str, Any]:
    """Deprecated: Use fetch_papers_flow instead."""
    return fetch_academic_papers(query, max_results=max_articles, **kwargs)


def fetch_pubmed_flow(query: str, max_articles: int = 100, **kwargs) -> Dict[str, Any]:
    """Deprecated: Use fetch_papers_flow instead."""
    return fetch_academic_papers(query, max_results=max_articles, **kwargs)


def fetch_europepmc_flow(query: str, max_articles: int = 100, **kwargs) -> Dict[str, Any]:
    """Deprecated: Use fetch_papers_flow instead."""
    return fetch_academic_papers(query, max_results=max_articles, **kwargs)
