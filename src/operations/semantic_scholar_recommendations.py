"""
Semantic Scholar Recommendations API operations.

This module provides functions to get paper recommendations from Semantic Scholar
based on highly-scored seed papers.
"""

import logging
import requests
from typing import Dict, List, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

# Semantic Scholar Recommendations API base URL
RECOMMENDATIONS_API_BASE = "https://api.semanticscholar.org/recommendations/v1"

# Fields to request from the recommendations API
# Same as DEFAULT_PAPER_FIELDS from semantic_scholar_enrichment.py
RECOMMENDATION_FIELDS = [
    "paperId",
    "corpusId",
    "externalIds",
    "url",
    "title",
    "abstract",
    "venue",
    "publicationVenue",
    "year",
    "publicationDate",
    "authors",
    "citationCount",
    "referenceCount",
    "influentialCitationCount",
    "isOpenAccess",
    "openAccessPdf",
    "fieldsOfStudy",
    "s2FieldsOfStudy",
    "publicationTypes",
    "journal",
    "tldr",
]


def get_paper_recommendations(
    positive_paper_ids: List[str],
    negative_paper_ids: Optional[List[str]] = None,
    limit: int = 100,
    fields: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Get paper recommendations from Semantic Scholar based on positive/negative examples.

    Uses POST /papers endpoint which accepts lists of positive and negative paper IDs.

    Args:
        positive_paper_ids: List of paper IDs to use as positive examples (S2 paper IDs)
        negative_paper_ids: Optional list of paper IDs to use as negative examples
        limit: Maximum recommendations to return (max 500)
        fields: List of fields to retrieve (uses RECOMMENDATION_FIELDS if None)

    Returns:
        List of recommended paper dicts

    Example:
        >>> paper_ids = ["649def34f8be52c8b66281af98ae884c09aef38b"]
        >>> recommendations = get_paper_recommendations(paper_ids, limit=50)
        >>> print(f"Got {len(recommendations)} recommendations")
    """
    if fields is None:
        fields = RECOMMENDATION_FIELDS

    # Validate limit
    if limit > 500:
        logger.warning(f"Limit {limit} exceeds max 500, using 500")
        limit = 500

    # Build request payload
    payload = {
        "positivePaperIds": positive_paper_ids,
    }
    if negative_paper_ids:
        payload["negativePaperIds"] = negative_paper_ids

    # Build query parameters
    params = {
        "limit": limit,
        "fields": ",".join(fields),
    }

    # Make API request
    url = f"{RECOMMENDATIONS_API_BASE}/papers"

    try:
        logger.info(f"Requesting {limit} recommendations for {len(positive_paper_ids)} papers")
        response = requests.post(
            url,
            json=payload,
            params=params,
            headers={"Content-Type": "application/json"},
            timeout=30,
        )
        response.raise_for_status()

        data = response.json()
        recommendations = data.get("recommendedPapers", [])

        logger.info(f"Received {len(recommendations)} recommendations from Semantic Scholar")
        return recommendations

    except requests.exceptions.HTTPError as e:
        logger.error(f"HTTP error fetching recommendations: {e}")
        logger.error(f"Response: {e.response.text if e.response else 'No response'}")
        return []
    except requests.exceptions.RequestException as e:
        logger.error(f"Error fetching recommendations: {e}")
        return []
    except Exception as e:
        logger.error(f"Unexpected error fetching recommendations: {e}")
        return []


def get_recommendations_for_single_paper(
    paper_id: str,
    pool: str = "all-cs",
    limit: int = 100,
    fields: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Get recommendations for a single paper.

    Uses GET /papers/{paper_id} endpoint.

    Args:
        paper_id: Semantic Scholar paper ID
        pool: Which pool to recommend from ("recent" or "all-cs")
        limit: Maximum recommendations (max 500)
        fields: List of fields to retrieve

    Returns:
        List of recommended paper dicts

    Example:
        >>> recommendations = get_recommendations_for_single_paper(
        ...     "649def34f8be52c8b66281af98ae884c09aef38b",
        ...     pool="all-cs",
        ...     limit=100
        ... )
    """
    if fields is None:
        fields = RECOMMENDATION_FIELDS

    # Validate limit
    if limit > 500:
        logger.warning(f"Limit {limit} exceeds max 500, using 500")
        limit = 500

    # Build query parameters
    params = {
        "from": pool,
        "limit": limit,
        "fields": ",".join(fields),
    }

    # Make API request
    url = f"{RECOMMENDATIONS_API_BASE}/papers/{paper_id}"

    try:
        logger.info(f"Requesting {limit} recommendations for paper {paper_id} from pool '{pool}'")
        response = requests.get(
            url,
            params=params,
            timeout=30,
        )
        response.raise_for_status()

        data = response.json()
        recommendations = data.get("recommendedPapers", [])

        logger.info(f"Received {len(recommendations)} recommendations")
        return recommendations

    except requests.exceptions.HTTPError as e:
        logger.error(f"HTTP error fetching recommendations: {e}")
        logger.error(f"Response: {e.response.text if e.response else 'No response'}")
        return []
    except requests.exceptions.RequestException as e:
        logger.error(f"Error fetching recommendations: {e}")
        return []
    except Exception as e:
        logger.error(f"Unexpected error fetching recommendations: {e}")
        return []


def calculate_paper_selection_score(
    paper: Dict[str, Any],
    evaluation_score: float,
    current_year: Optional[int] = None,
) -> float:
    """
    Calculate weighted score for selecting seed papers.

    Scoring criteria:
    - Base score: evaluation score (0-100)
    - Recency bonus:
      - Published in last 3 years: +weight 2.0
      - Published in last 5 years: +weight 1.0
      - Older: no bonus
    - Publication type bonus:
      - Research article/paper: +weight 2.0
      - Other types: no bonus

    Args:
        paper: Paper dict with year and publicationTypes
        evaluation_score: Base evaluation score (0-100)
        current_year: Current year (defaults to current datetime year)

    Returns:
        Weighted score (higher is better)

    Example:
        >>> paper = {
        ...     "year": 2023,
        ...     "publicationTypes": ["JournalArticle"],
        ...     "evaluations": {"optogenetics": {"score": 95}}
        ... }
        >>> score = calculate_paper_selection_score(paper, 95, current_year=2025)
        >>> print(f"Score: {score}")  # Base 95 + recency 2.0 + type 2.0 = 99.0
    """
    if current_year is None:
        current_year = datetime.now().year

    # Start with evaluation score
    score = evaluation_score

    # Recency weighting
    paper_year = paper.get("year")
    if paper_year:
        years_old = current_year - paper_year
        if years_old <= 3:
            score += 2.0  # Recent paper (last 3 years)
        elif years_old <= 5:
            score += 1.0  # Somewhat recent (last 5 years)
        # Else: no bonus for older papers

    # Publication type weighting
    pub_types = paper.get("publicationTypes", [])
    if pub_types:
        # Check if it's a research article
        research_types = {"JournalArticle", "Conference", "Review"}
        if any(pt in research_types for pt in pub_types):
            score += 2.0

    return score
