"""
Workflow for fetching papers based on Semantic Scholar recommendations.

This workflow:
1. Finds top-scored papers from the database (using weighted scoring)
2. Gets paper recommendations from Semantic Scholar
3. Filters out papers already in database
4. Processes recommended papers through the fetch pipeline
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from operations.database import find_articles, filter_existing_papers
from operations.semantic_scholar_recommendations import (
    get_paper_recommendations,
    calculate_paper_selection_score,
)
from operations.academic_scraping import fetch_academic_papers
from operations.semantic_scholar_enrichment import DEFAULT_PAPER_FIELDS

logger = logging.getLogger(__name__)


def select_top_scored_papers(
    topic: str = "optogenetics",
    top_n: int = 5,
    current_year: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    Select top N papers based on weighted scoring.

    Scoring formula:
    - Base: evaluation score (0-100)
    - Recency: +2.0 if published in last 3 years, +1.0 if last 5 years
    - Publication type: +2.0 if research article/paper

    Args:
        topic: Topic key for evaluation scores (e.g., "optogenetics")
        top_n: Number of top papers to select
        current_year: Current year (defaults to current datetime year)

    Returns:
        List of top N paper dicts, sorted by weighted score

    Example:
        >>> papers = select_top_scored_papers("optogenetics", top_n=5)
        >>> for paper in papers:
        ...     print(f"{paper['title']}: score {paper['_selection_score']}")
    """
    if current_year is None:
        current_year = datetime.now().year

    # Build query for papers with evaluation scores for this topic
    topic_key = topic.replace(" ", "_").replace(".", "_").lower()
    query = {
        f"evaluations.{topic_key}.score": {"$exists": True},
        "paperId": {"$exists": True},  # Must have Semantic Scholar ID
    }

    # Find all evaluated papers (limit to reasonable number for scoring)
    papers = find_articles(query=query, limit=1000, sort=None)

    if not papers:
        logger.warning(f"No papers found with evaluation scores for topic '{topic}'")
        return []

    # Calculate weighted scores for all papers
    scored_papers = []
    for paper in papers:
        evaluation_score = paper.get("evaluations", {}).get(topic_key, {}).get("score", 0)

        weighted_score = calculate_paper_selection_score(
            paper=paper,
            evaluation_score=evaluation_score,
            current_year=current_year,
        )

        # Add score to paper for sorting
        paper["_selection_score"] = weighted_score
        scored_papers.append(paper)

    # Sort by weighted score (descending) and take top N
    scored_papers.sort(key=lambda p: p.get("_selection_score", 0), reverse=True)
    top_papers = scored_papers[:top_n]

    logger.info(f"Selected top {len(top_papers)} papers out of {len(papers)} evaluated papers")
    for i, paper in enumerate(top_papers, 1):
        logger.info(
            f"  #{i}: {paper.get('title', 'Unknown')[:60]}... "
            f"(score: {paper['_selection_score']:.2f}, "
            f"eval: {paper.get('evaluations', {}).get(topic_key, {}).get('score', 0)}, "
            f"year: {paper.get('year', 'N/A')})"
        )

    return top_papers


def fetch_papers_from_recommendations_flow(
    topic: str = "optogenetics",
    top_n_seed_papers: int = 5,
    recommendations_limit: int = 100,
    pool: str = "all-cs",
    enrich_authors: bool = True,
    store_to_db: bool = True,
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Fetch papers based on recommendations from highly-scored seed papers.

    This workflow:
    1. Selects top N highly-scored papers from database (weighted by recency + type + eval score)
    2. Gets recommendations from Semantic Scholar for those papers
    3. Filters out papers already in database
    4. Processes new papers through the standard fetch pipeline

    Args:
        topic: Topic for paper selection (e.g., "optogenetics")
        top_n_seed_papers: Number of top-scored papers to use as seeds (default: 5)
        recommendations_limit: Total recommendations to request (default: 100, max: 500)
        pool: S2 pool to recommend from ("recent" or "all-cs")
        enrich_authors: Whether to enrich authors with Semantic Scholar data
        store_to_db: Whether to store results in MongoDB
        api_key: Semantic Scholar API key (optional, for higher rate limits)

    Returns:
        Dict with:
            - seed_papers_count: Number of seed papers used
            - recommendations_received: Number of recommendations from S2
            - papers_filtered: Number of new papers after deduplication
            - papers_stored: Number of papers stored to DB
            - seed_papers: List of seed paper dicts
            - new_papers: List of newly fetched paper dicts
            - errors: List of errors encountered

    Example:
        >>> result = fetch_papers_from_recommendations_flow(
        ...     topic="optogenetics",
        ...     top_n_seed_papers=5,
        ...     recommendations_limit=100,
        ...     store_to_db=True
        ... )
        >>> print(f"Fetched {result['papers_stored']} new papers from {result['seed_papers_count']} seeds")
    """
    errors = []

    # Step 1: Select top-scored seed papers
    logger.info(f"Selecting top {top_n_seed_papers} papers for topic '{topic}'")
    seed_papers = select_top_scored_papers(
        topic=topic,
        top_n=top_n_seed_papers,
    )

    if not seed_papers:
        return {
            "seed_papers_count": 0,
            "recommendations_received": 0,
            "papers_filtered": 0,
            "papers_stored": 0,
            "seed_papers": [],
            "new_papers": [],
            "errors": ["No seed papers found with evaluation scores"],
        }

    # Extract Semantic Scholar paper IDs from seed papers
    seed_paper_ids = []
    for paper in seed_papers:
        paper_id = paper.get("paperId")
        if paper_id:
            seed_paper_ids.append(paper_id)
        else:
            logger.warning(f"Seed paper missing paperId: {paper.get('title', 'Unknown')[:60]}")

    if not seed_paper_ids:
        return {
            "seed_papers_count": len(seed_papers),
            "recommendations_received": 0,
            "papers_filtered": 0,
            "papers_stored": 0,
            "seed_papers": seed_papers,
            "new_papers": [],
            "errors": ["No seed papers have Semantic Scholar paper IDs"],
        }

    # Step 2: Get recommendations from Semantic Scholar
    logger.info(f"Requesting {recommendations_limit} recommendations for {len(seed_paper_ids)} seed papers")
    recommendations = get_paper_recommendations(
        positive_paper_ids=seed_paper_ids,
        limit=recommendations_limit,
        fields=DEFAULT_PAPER_FIELDS,
    )

    logger.info(f"Received {len(recommendations)} recommendations from Semantic Scholar")

    if not recommendations:
        return {
            "seed_papers_count": len(seed_papers),
            "recommendations_received": 0,
            "papers_filtered": 0,
            "papers_stored": 0,
            "seed_papers": seed_papers,
            "new_papers": [],
            "errors": ["No recommendations received from Semantic Scholar"],
        }

    # Step 3: Filter out papers already in database
    logger.info(f"Filtering out papers already in database...")
    new_papers = filter_existing_papers(recommendations)

    logger.info(f"After deduplication: {len(new_papers)} new papers out of {len(recommendations)}")

    if not new_papers:
        return {
            "seed_papers_count": len(seed_papers),
            "recommendations_received": len(recommendations),
            "papers_filtered": 0,
            "papers_stored": 0,
            "seed_papers": seed_papers,
            "new_papers": [],
            "errors": [],
            "message": "All recommended papers already exist in database",
        }

    # Step 4: Process new papers through fetch pipeline
    # Since we already have enriched S2 data, we need to adapt the fetch pipeline
    # For now, store the papers directly to MongoDB
    # TODO: Integrate with fetch_academic_papers or create a direct storage function

    papers_stored = 0
    if store_to_db:
        from db.connection import get_db

        db = get_db()
        articles_collection = db["articles"]

        for paper in new_papers:
            try:
                # Use upsert based on paperId
                query_filter = {"paperId": paper.get("paperId")}

                # Remove _id field if present to avoid duplicate key errors
                paper_to_store = paper.copy()
                if "_id" in paper_to_store:
                    del paper_to_store["_id"]

                # Add metadata about source
                paper_to_store["source"] = "recommendations"
                paper_to_store["recommendation_metadata"] = {
                    "seed_papers": [p.get("paperId") for p in seed_papers],
                    "topic": topic,
                    "fetched_at": datetime.utcnow(),
                }

                articles_collection.update_one(
                    query_filter,
                    {"$set": paper_to_store},
                    upsert=True
                )
                papers_stored += 1

            except Exception as e:
                error_msg = f"Error storing paper {paper.get('paperId')}: {e}"
                logger.error(error_msg)
                errors.append(error_msg)

        logger.info(f"Stored {papers_stored} new papers to MongoDB")

    return {
        "seed_papers_count": len(seed_papers),
        "recommendations_received": len(recommendations),
        "papers_filtered": len(new_papers),
        "papers_stored": papers_stored,
        "seed_papers": seed_papers,
        "new_papers": new_papers,
        "errors": errors,
    }
