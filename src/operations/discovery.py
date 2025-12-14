"""
Prefect tasks for researcher and lab discovery.

Provides tasks for finding lab websites, LinkedIn profiles, and verifying
researcher information using search engines.
"""

from typing import Dict, Any, List, Optional
from datetime import timedelta

from operations.search import (
    search_with_fallback,
    search_linkedin_profile,
    search_lab_website,
    SearchEngine,
)


def discover_lab_website(
    researcher_name: str,
    affiliation: str,
    keywords: Optional[List[str]] = None,
    engine: SearchEngine = "auto",
    max_results: int = 10,
) -> List[Dict[str, Any]]:
    """
    Discover a researcher's lab website.

    Args:
        researcher_name: Full name of the researcher
        affiliation: University or organization name
        keywords: Additional search keywords (e.g., ["optogenetics"])
        engine: Search engine to use ("google_cse", "searxng", "auto")
        max_results: Maximum search results to return

    Returns:
        List of potential lab websites with scores

    Example:
        ... def discover_flow():
        ...     results = discover_lab_website(
        ...         "Karl Deisseroth",
        ...         "Stanford University",
        ...         keywords=["optogenetics"],
        ...         engine="auto"
        ...     )
        ...     if results:
        ...         best_match = results[0]
        ...         print(f"Lab URL: {best_match['url']}")
        ...         print(f"Score: {best_match['score']}")
        ...     return results
    """
    results = search_lab_website(
        researcher_name=researcher_name,
        affiliation=affiliation,
        keywords=keywords,
        engine=engine,
        max_results=max_results,
    )

    return results


def discover_linkedin_profile(
    name: str,
    affiliation: Optional[str] = None,
    engine: SearchEngine = "auto",
    max_results: int = 5,
) -> List[Dict[str, Any]]:
    """
    Discover a researcher's LinkedIn profile.

    Args:
        name: Full name of the researcher
        affiliation: University or organization name (optional)
        engine: Search engine to use
        max_results: Maximum search results

    Returns:
        List of LinkedIn profile URLs with metadata

    Example:
        ... def linkedin_flow():
        ...     profiles = discover_linkedin_profile(
        ...         "Jane Doe",
        ...         affiliation="MIT",
        ...         engine="auto"
        ...     )
        ...     return profiles
    """
    results = search_linkedin_profile(
        name=name,
        affiliation=affiliation,
        engine=engine,
        max_results=max_results,
    )

    return results


def search_researcher(
    researcher_name: str,
    affiliation: Optional[str] = None,
    research_area: Optional[str] = None,
    engine: SearchEngine = "auto",
    max_results: int = 10,
) -> List[Dict[str, Any]]:
    """
    Search for general information about a researcher.

    Args:
        researcher_name: Full name of the researcher
        affiliation: University or organization name
        research_area: Research area or field (e.g., "neuroscience")
        engine: Search engine to use
        max_results: Maximum search results

    Returns:
        List of search results

    Example:
        ... def search_flow():
        ...     results = search_researcher(
        ...         "John Smith",
        ...         affiliation="Harvard",
        ...         research_area="optogenetics"
        ...     )
        ...     return results
    """
    # Build search query
    query_parts = [f'"{researcher_name}"']

    if affiliation:
        query_parts.append(affiliation)

    if research_area:
        query_parts.append(research_area)

    query = " ".join(query_parts)

    # Search with fallback
    results = search_with_fallback(
        query=query,
        max_results=max_results,
        engine=engine,
    )

    return results


def verify_researcher(
    researcher_name: str,
    affiliation: str,
    expected_keywords: List[str],
    engine: SearchEngine = "auto",
) -> Dict[str, Any]:
    """
    Verify that a researcher exists and works in expected field.

    Args:
        researcher_name: Full name of the researcher
        affiliation: Expected affiliation
        expected_keywords: Keywords that should appear (e.g., ["optogenetics"])
        engine: Search engine to use

    Returns:
        Dict with:
            - verified: Whether researcher was verified
            - confidence: Confidence score (0-1)
            - matched_keywords: Keywords found in results
            - evidence: List of URLs that support verification

    Example:
        ... def verify_flow():
        ...     result = verify_researcher(
        ...         "Karl Deisseroth",
        ...         "Stanford University",
        ...         expected_keywords=["optogenetics", "neuroscience"]
        ...     )
        ...     if result['verified']:
        ...         print(f"Verified with {result['confidence']:.0%} confidence")
        ...     return result
    """
    # Search for researcher
    results = search_researcher(
        researcher_name=researcher_name,
        affiliation=affiliation,
        research_area=" ".join(expected_keywords),
        engine=engine,
        max_results=10,
    )

    if not results:
        return {
            "verified": False,
            "confidence": 0.0,
            "matched_keywords": [],
            "evidence": [],
        }

    # Check for keywords in results
    matched_keywords = set()
    evidence = []

    for result in results:
        title = result.get("title", "").lower()
        content = result.get("content", "").lower()
        combined = f"{title} {content}"

        # Check for affiliation
        if affiliation.lower() in combined:
            evidence.append(result["url"])

        # Check for keywords
        for keyword in expected_keywords:
            if keyword.lower() in combined:
                matched_keywords.add(keyword)

    # Calculate confidence
    # - Found any evidence: +0.3
    # - Found affiliation match: +0.3
    # - Each matched keyword: +0.4 / len(expected_keywords)

    confidence = 0.0

    if results:
        confidence += 0.3

    if evidence:
        confidence += 0.3

    if matched_keywords:
        confidence += 0.4 * (len(matched_keywords) / len(expected_keywords))

    verified = confidence >= 0.6

    return {
        "verified": verified,
        "confidence": confidence,
        "matched_keywords": list(matched_keywords),
        "evidence": evidence[:5],  # Top 5 evidence URLs
    }


def discover_researcher_batch(
    researchers: List[Dict[str, str]],
    engine: SearchEngine = "auto",
) -> List[Dict[str, Any]]:
    """
    Discover information for a batch of researchers.

    Args:
        researchers: List of dicts with keys:
            - name: Researcher name
            - affiliation: University/organization
            - keywords: Optional research keywords
        engine: Search engine to use

    Returns:
        List of discovery results for each researcher

    Example:
        ... def batch_discover_flow():
        ...     researchers = [
        ...         {"name": "Alice Smith", "affiliation": "MIT"},
        ...         {"name": "Bob Jones", "affiliation": "Stanford"},
        ...     ]
        ...     results = discover_researcher_batch(researchers)
        ...     return results
    """
    results = []

    for researcher in researchers:
        name = researcher.get("name")
        affiliation = researcher.get("affiliation")
        keywords = researcher.get("keywords", [])

        if not name or not affiliation:
            results.append({"error": "Missing name or affiliation"})
            continue

        try:
            # Discover lab website
            lab_results = discover_lab_website(
                researcher_name=name,
                affiliation=affiliation,
                keywords=keywords,
                engine=engine,
                max_results=5,
            )

            # Discover LinkedIn profile
            linkedin_results = discover_linkedin_profile(
                name=name,
                affiliation=affiliation,
                engine=engine,
                max_results=3,
            )

            results.append({
                "name": name,
                "affiliation": affiliation,
                "lab_urls": lab_results,
                "linkedin_urls": linkedin_results,
            })

        except Exception as e:
            results.append({
                "name": name,
                "affiliation": affiliation,
                "error": str(e),
            })

    return results
