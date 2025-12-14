"""
Utilities for scoring and ranking data during the discovery process.
"""

import logging

logger = logging.getLogger(__name__)


def score_search_result(result: dict, researcher_name: str) -> int:
    """
    Scores a Google search result based on heuristics to identify the most promising lab websites.

    Args:
        result: A dictionary containing 'link', 'title', and 'snippet'.
        researcher_name: The full name of the researcher being sought.

    Returns:
        An integer score. Higher scores are better.
    """
    score = 0
    url = result.get("link", "").lower()
    title = result.get("title", "").lower()

    if not url:
        return -100  # Invalid result

    # Prepare researcher name variations for matching
    name_parts = researcher_name.lower().split()
    last_name = name_parts[-1]
    first_initial = name_parts[0][0]

    # --- High-Value Indicators ---
    # URL contains last name and "lab" or "group"
    if last_name in url and ("lab" in url or "group" in url):
        score += 10
    # Title contains full name and "lab" or "group"
    if researcher_name.lower() in title and ("lab" in title or "group" in title):
        score += 10

    # --- Medium-Value Indicators ---
    # URL contains parts of the name (e.g., /~jdoe, /j_doe, /doe)
    if last_name in url or (first_initial in url and last_name in url):
        score += 5
    # Title contains full name and a relevant keyword
    if researcher_name.lower() in title and (
        "professor" in title or "faculty" in title or "profile" in title
    ):
        score += 5

    # --- General Indicators ---
    # URL is from a known academic domain
    if any(domain in url for domain in [".edu", ".ac.uk", ".org", ".gov"]):
        score += 2
    # Title contains the researcher's name
    if researcher_name.lower() in title:
        score += 2

    # --- Negative Indicators ---
    # URL or title suggests a non-primary page
    if any(
        term in url or term in title
        for term in ["news", "publication", "event", "job", "career", "course"]
    ):
        score -= 5
    # URL points to a known social/content platform that we want to deprioritize
    if any(
        domain in url
        for domain in [
            "linkedin.com",
            "researchgate.net",
            "scholar.google.com",
            "facebook.com",
            "twitter.com",
        ]
    ):
        score -= 10

    logger.debug(f"Scored URL '{url}' for researcher '{researcher_name}': {score}")
    return score
