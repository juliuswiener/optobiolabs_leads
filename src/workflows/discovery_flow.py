"""
Prefect flow for researcher and lab discovery.

This flow orchestrates parallel discovery of lab websites, LinkedIn profiles,
and researcher verification across multiple search engines.
"""

from typing import Dict, Any, List, Optional

from operations.discovery import (
    discover_lab_website,
    discover_linkedin_profile,
    search_researcher,
    verify_researcher,
    discover_researcher_batch,
)
from operations.search import SearchEngine


def discover_researcher_flow(
    researcher_name: str,
    affiliation: str,
    keywords: Optional[List[str]] = None,
    engine: SearchEngine = "auto",
    verify: bool = True,
) -> Dict[str, Any]:
    """
    Discover lab website and LinkedIn profile for a researcher in parallel.

    Args:
        researcher_name: Full name of the researcher
        affiliation: University or organization name
        keywords: Research keywords (e.g., ["optogenetics"])
        engine: Search engine to use ("google_cse", "searxng", "auto")
        verify: Whether to verify the researcher exists

    Returns:
        Dict with:
            - lab_websites: List of potential lab websites
            - linkedin_profiles: List of LinkedIn profiles
            - verification: Verification results (if verify=True)
            - researcher_info: Summary of researcher

    Example:
        >>> result = discover_researcher_flow(
        ...     "Karl Deisseroth",
        ...     "Stanford University",
        ...     keywords=["optogenetics"],
        ...     verify=True
        ... )
        >>> print(f"Found {len(result['lab_websites'])} lab URLs")
        >>> print(f"Verified: {result['verification']['verified']}")
    """
    # Discover lab website (runs in parallel)
    lab_results = discover_lab_website(
        researcher_name=researcher_name,
        affiliation=affiliation,
        keywords=keywords,
        engine=engine,
        max_results=10,
    )

    # Discover LinkedIn profile (runs in parallel)
    linkedin_results = discover_linkedin_profile(
        name=researcher_name,
        affiliation=affiliation,
        engine=engine,
        max_results=5,
    )

    # Verify researcher (runs in parallel) if keywords provided
    verification = None
    if verify and keywords:
        verification = verify_researcher(
            researcher_name=researcher_name,
            affiliation=affiliation,
            expected_keywords=keywords,
            engine=engine,
        )

    return {
        "researcher_name": researcher_name,
        "affiliation": affiliation,
        "lab_websites": lab_results,
        "linkedin_profiles": linkedin_results,
        "verification": verification,
        "keywords": keywords,
    }


def discover_lab_flow(
    researcher_name: str,
    affiliation: str,
    keywords: Optional[List[str]] = None,
    engine: SearchEngine = "auto",
) -> List[Dict[str, Any]]:
    """
    Discover lab website for a researcher.

    Args:
        researcher_name: Full name of the researcher
        affiliation: University or organization name
        keywords: Research keywords
        engine: Search engine to use

    Returns:
        List of potential lab websites with scores

    Example:
        >>> results = discover_lab_flow(
        ...     "Jane Doe",
        ...     "MIT",
        ...     keywords=["neuroscience"]
        ... )
        >>> if results:
        ...     best_match = results[0]
        ...     print(f"Best match: {best_match['url']}")
    """
    results = discover_lab_website(
        researcher_name=researcher_name,
        affiliation=affiliation,
        keywords=keywords,
        engine=engine,
        max_results=10,
    )
    return results


def discover_linkedin_flow(
    researcher_name: str,
    affiliation: Optional[str] = None,
    engine: SearchEngine = "auto",
) -> List[Dict[str, Any]]:
    """
    Discover LinkedIn profile for a researcher.

    Args:
        researcher_name: Full name of the researcher
        affiliation: University or organization name (optional)
        engine: Search engine to use

    Returns:
        List of LinkedIn profile URLs

    Example:
        >>> profiles = discover_linkedin_flow(
        ...     "John Smith",
        ...     "Harvard University"
        ... )
        >>> print(f"Found {len(profiles)} LinkedIn profiles")
    """
    results = discover_linkedin_profile(
        name=researcher_name,
        affiliation=affiliation,
        engine=engine,
        max_results=5,
    )
    return results


def verify_researcher_flow(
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
        expected_keywords: Keywords that should appear
        engine: Search engine to use

    Returns:
        Verification results with confidence score

    Example:
        >>> result = verify_researcher_flow(
        ...     "Karl Deisseroth",
        ...     "Stanford University",
        ...     expected_keywords=["optogenetics", "neuroscience"]
        ... )
        >>> if result['verified']:
        ...     print(f"Verified with {result['confidence']:.0%} confidence")
    """
    result = verify_researcher(
        researcher_name=researcher_name,
        affiliation=affiliation,
        expected_keywords=expected_keywords,
        engine=engine,
    )
    return result


def batch_discovery_flow(
    researchers: List[Dict[str, Any]],
    engine: SearchEngine = "auto",
    verify: bool = False,
) -> List[Dict[str, Any]]:
    """
    Discover information for a batch of researchers in parallel.

    Args:
        researchers: List of dicts with keys:
            - name: Researcher name
            - affiliation: University/organization
            - keywords: Optional research keywords
        engine: Search engine to use
        verify: Whether to verify each researcher

    Returns:
        List of discovery results for each researcher

    Example:
        >>> researchers = [
        ...     {"name": "Alice Smith", "affiliation": "MIT", "keywords": ["AI"]},
        ...     {"name": "Bob Jones", "affiliation": "Stanford", "keywords": ["ML"]},
        ... ]
        >>> results = batch_discovery_flow(researchers, verify=True)
        >>> print(f"Processed {len(results)} researchers")
    """
    # Use the batch discovery task which handles parallelization internally
    results = discover_researcher_batch(
        researchers=researchers,
        engine=engine,
    )

    # If verify requested, add verification for each result
    if verify:
        for i, result in enumerate(results):
            if "error" not in result and researchers[i].get("keywords"):
                verification = verify_researcher(
                    researcher_name=result["name"],
                    affiliation=result["affiliation"],
                    expected_keywords=researchers[i]["keywords"],
                    engine=engine,
                )
                result["verification"] = verification

    return results


def search_and_verify_flow(
    researcher_name: str,
    affiliation: str,
    research_area: str,
    expected_keywords: List[str],
    engine: SearchEngine = "auto",
) -> Dict[str, Any]:
    """
    Search for researcher information and verify their credentials in parallel.

    Args:
        researcher_name: Full name of the researcher
        affiliation: University or organization name
        research_area: Research area or field
        expected_keywords: Keywords for verification
        engine: Search engine to use

    Returns:
        Dict with search results and verification

    Example:
        >>> result = search_and_verify_flow(
        ...     "Jane Doe",
        ...     "MIT",
        ...     "neuroscience",
        ...     expected_keywords=["optogenetics", "imaging"]
        ... )
        >>> print(f"Search results: {len(result['search_results'])}")
        >>> print(f"Verified: {result['verification']['verified']}")
    """
    # Search for researcher (runs in parallel)
    search_results = search_researcher(
        researcher_name=researcher_name,
        affiliation=affiliation,
        research_area=research_area,
        engine=engine,
        max_results=10,
    )

    # Verify researcher (runs in parallel)
    verification = verify_researcher(
        researcher_name=researcher_name,
        affiliation=affiliation,
        expected_keywords=expected_keywords,
        engine=engine,
    )

    return {
        "researcher_name": researcher_name,
        "affiliation": affiliation,
        "research_area": research_area,
        "search_results": search_results,
        "verification": verification,
    }
