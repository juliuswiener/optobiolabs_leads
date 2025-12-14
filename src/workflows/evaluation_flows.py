"""
Prefect flows for article evaluation operations.

This module provides flows for evaluating research articles against topics,
scoring relevance, and storing results in MongoDB.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


from db.connection import get_db
from shared import llm_service
from shared.config import config

logger = logging.getLogger(__name__)


def find_articles_to_evaluate_task(
    topic: str, limit: int, overwrite: bool = False
) -> List[Dict[str, Any]]:
    """
    Find articles that need evaluation for a topic.

    Args:
        topic: Research topic (e.g., "optogenetics")
        limit: Maximum number of articles to find
        overwrite: If True, re-evaluate articles that already have scores

    Returns:
        List of article documents to evaluate (full documents with all fields)
    """
    db = get_db()

    try:
        articles_collection_name = config.app.database.collections.get(
            "articles", "articles"
        )
    except Exception:
        articles_collection_name = "articles"

    articles_collection = db[articles_collection_name]

    # Sanitize topic for field name
    topic_key = topic.replace(" ", "_").replace(".", "_").lower()

    # Build query for articles with title and abstract
    query_filter = {
        "title": {"$exists": True, "$nin": ["", None]},
        "abstract": {"$exists": True, "$nin": ["", None]},
    }

    # Only find articles without existing evaluation (unless overwrite=True)
    if not overwrite:
        query_filter[f"evaluations.{topic_key}"] = {"$exists": False}

    # Fetch complete documents (we need OpenAlex fields, TLDR, MeSH, etc.)
    articles = list(articles_collection.find(query_filter).limit(limit))

    logger.info(f"Found {len(articles)} articles to evaluate for topic '{topic}'")

    return articles


def evaluate_single_article_task(
    article_id: Any,
    title: str,
    abstract: str,
    topic: str,
    tldr: Optional[str] = None,
    openalex_topics: Optional[List[Dict[str, Any]]] = None,
    openalex_primary_topic: Optional[Dict[str, Any]] = None,
    openalex_concepts: Optional[List[Dict[str, Any]]] = None,
    mesh_headings: Optional[List[str]] = None,
    article_type: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Evaluate a single article's relevance to a topic.

    Args:
        article_id: MongoDB article _id
        title: Article title
        abstract: Article abstract
        topic: Research topic
        tldr: Short summary from Semantic Scholar
        openalex_topics: OpenAlex topics list
        openalex_primary_topic: OpenAlex primary topic
        openalex_concepts: OpenAlex concepts list
        mesh_headings: MeSH headings list
        article_type: Article type (e.g., "journal-article", "book-chapter")

    Returns:
        Dict with evaluation results or None if failed
    """
    logger.info(f"Evaluating article {article_id} for topic: '{topic}'")

    try:
        # Prepare enriched context for LLM
        evaluation_context = {
            "title": title,
            "abstract": abstract,
            "topic": topic,
        }

        if tldr:
            evaluation_context["tldr"] = tldr

        if openalex_topics:
            evaluation_context["openalex_topics"] = [
                t.get("display_name", "") for t in openalex_topics
            ]

        if openalex_primary_topic:
            evaluation_context["openalex_primary_topic"] = openalex_primary_topic.get("display_name", "")

        if openalex_concepts:
            evaluation_context["openalex_concepts"] = [
                c.get("display_name", "") for c in openalex_concepts
            ]

        if mesh_headings:
            evaluation_context["mesh_headings"] = mesh_headings

        if article_type:
            evaluation_context["article_type"] = article_type

        evaluation = llm_service.evaluate_article_relevance(
            title, abstract, topic, "article_evaluation",
            additional_context=evaluation_context
        )

        if not evaluation:
            logger.warning(
                f"Article evaluation failed for {article_id} on topic '{topic}'"
            )
            return None

        # Check if topic appears in any keyword fields (case-insensitive)
        topic_lower = topic.lower()
        has_topic_keywords = False

        # Check OpenAlex topics
        if openalex_topics:
            for t in openalex_topics:
                if topic_lower in t.get("display_name", "").lower():
                    has_topic_keywords = True
                    break

        # Check primary topic
        if not has_topic_keywords and openalex_primary_topic:
            if topic_lower in openalex_primary_topic.get("display_name", "").lower():
                has_topic_keywords = True

        # Check concepts
        if not has_topic_keywords and openalex_concepts:
            for c in openalex_concepts:
                if topic_lower in c.get("display_name", "").lower():
                    has_topic_keywords = True
                    break

        # Check MeSH headings
        if not has_topic_keywords and mesh_headings:
            for heading in mesh_headings:
                if topic_lower in heading.lower():
                    has_topic_keywords = True
                    break

        # Check if it's a research article (not book chapter, etc.)
        is_research_article = False
        if article_type:
            research_types = ["journal-article", "article", "research-article", "proceedings-article"]
            is_research_article = article_type.lower() in research_types

        # Calculate weighted score from boolean aspects
        weights = {
            "is_direct_application": 6,
            "mentions_topic": 2,
            "mentions_mesh_heading": 2,
            "primary_field_is_related": 1,
            "is_research_article": 1,
            "has_optogenetic_keywords": 8,
        }

        raw_score = 0
        if getattr(evaluation, "is_direct_application", False):
            raw_score += weights["is_direct_application"]
        if getattr(evaluation, "mentions_topic", False):
            raw_score += weights["mentions_topic"]
        if getattr(evaluation, "mentions_mesh_heading", False):
            raw_score += weights["mentions_mesh_heading"]
        if getattr(evaluation, "primary_field_is_related", False):
            raw_score += weights["primary_field_is_related"]
        if is_research_article:
            raw_score += weights["is_research_article"]
        if has_topic_keywords:
            raw_score += weights["has_optogenetic_keywords"]

        max_score = sum(weights.values())  # 20
        numeric_score = int(round((raw_score / max_score) * 100.0)) if max_score > 0 else 0

        return {
            "article_id": article_id,
            "topic": topic,
            "score": numeric_score,
            "reasoning": getattr(evaluation, "relevance_reasoning", ""),
            "aspects": {
                "is_direct_application": getattr(evaluation, "is_direct_application", False),
                "mentions_topic": getattr(evaluation, "mentions_topic", False),
                "mentions_mesh_heading": getattr(evaluation, "mentions_mesh_heading", False),
                "primary_field_is_related": getattr(evaluation, "primary_field_is_related", False),
                "is_research_article": is_research_article,
                "has_optogenetic_keywords": has_topic_keywords,
            },
            "evaluated_on": datetime.now(timezone.utc),
        }
    except Exception as e:
        logger.error(f"Error evaluating article {article_id}: {e}")
        return None


def store_evaluation_task(evaluation_data: Dict[str, Any]) -> bool:
    """
    Store evaluation results in MongoDB.

    Args:
        evaluation_data: Evaluation results from evaluate_single_article_task

    Returns:
        True if stored successfully
    """
    db = get_db()

    try:
        articles_collection_name = config.app.database.collections.get(
            "articles", "articles"
        )
    except Exception:
        articles_collection_name = "articles"

    articles_collection = db[articles_collection_name]

    article_id = evaluation_data["article_id"]
    topic = evaluation_data["topic"]
    topic_key = topic.replace(" ", "_").replace(".", "_").lower()

    try:
        # Use $set to add the evaluation fields
        update_result = articles_collection.update_one(
            {"_id": article_id},
            {
                "$set": {
                    f"evaluations.{topic_key}.score": evaluation_data["score"],
                    f"evaluations.{topic_key}.reasoning": evaluation_data["reasoning"],
                    f"evaluations.{topic_key}.aspects.is_direct_application":
                        evaluation_data["aspects"]["is_direct_application"],
                    f"evaluations.{topic_key}.aspects.mentions_topic":
                        evaluation_data["aspects"]["mentions_topic"],
                    f"evaluations.{topic_key}.aspects.mentions_mesh_heading":
                        evaluation_data["aspects"]["mentions_mesh_heading"],
                    f"evaluations.{topic_key}.aspects.primary_field_is_related":
                        evaluation_data["aspects"]["primary_field_is_related"],
                    f"evaluations.{topic_key}.aspects.is_research_article":
                        evaluation_data["aspects"]["is_research_article"],
                    f"evaluations.{topic_key}.aspects.has_optogenetic_keywords":
                        evaluation_data["aspects"]["has_optogenetic_keywords"],
                    f"evaluations.{topic_key}.evaluated_on": evaluation_data["evaluated_on"],
                }
            },
        )

        if update_result.matched_count > 0:
            logger.info(
                f"Successfully stored evaluation for article {article_id} on topic '{topic}'"
            )
            return True
        else:
            logger.warning(f"Article {article_id} not found for updating evaluation")
            return False

    except Exception as e:
        logger.error(f"Error storing evaluation for article {article_id}: {e}")
        return False


def evaluate_single_article_flow(
    article_id: Any,
    title: str,
    abstract: str,
    topic: str,
    save_to_db: bool = True,
    tldr: Optional[str] = None,
    openalex_topics: Optional[List[Dict[str, Any]]] = None,
    openalex_primary_topic: Optional[Dict[str, Any]] = None,
    openalex_concepts: Optional[List[Dict[str, Any]]] = None,
    mesh_headings: Optional[List[str]] = None,
    article_type: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Evaluate a single article and optionally save to database.

    Args:
        article_id: MongoDB article _id
        title: Article title
        abstract: Article abstract
        topic: Research topic
        save_to_db: Whether to save evaluation to database
        tldr: Short summary from Semantic Scholar
        openalex_topics: OpenAlex topics list
        openalex_primary_topic: OpenAlex primary topic
        openalex_concepts: OpenAlex concepts list
        mesh_headings: MeSH headings list
        article_type: Article type (e.g., "journal-article", "book-chapter")

    Returns:
        Dict with evaluation results

    Example:
        >>> result = evaluate_single_article_flow(
        ...     article_id="abc123",
        ...     title="Optogenetic control of neural circuits",
        ...     abstract="This study demonstrates...",
        ...     topic="optogenetics",
        ...     save_to_db=True
        ... )
    """
    evaluation = evaluate_single_article_task(
        article_id=article_id,
        title=title,
        abstract=abstract,
        topic=topic,
        tldr=tldr,
        openalex_topics=openalex_topics,
        openalex_primary_topic=openalex_primary_topic,
        openalex_concepts=openalex_concepts,
        mesh_headings=mesh_headings,
        article_type=article_type,
    )

    if evaluation and save_to_db:
        store_evaluation_task(evaluation)

    return evaluation or {"error": "Evaluation failed", "article_id": article_id}


def batch_evaluate_articles_flow(
    topic: str,
    limit: int = 100,
    overwrite: bool = False,
) -> Dict[str, Any]:
    """
    Evaluate multiple articles for topic relevance in parallel.

    Args:
        topic: Research topic (e.g., "optogenetics")
        limit: Maximum number of articles to evaluate
        overwrite: If True, re-evaluate articles with existing scores

    Returns:
        Dict with evaluation summary statistics

    Example:
        >>> result = batch_evaluate_articles_flow(
        ...     topic="optogenetics",
        ...     limit=50,
        ...     overwrite=False
        ... )
        >>> print(f"Processed: {result['processed']}, Succeeded: {result['succeeded']}")
    """
    # Find articles to evaluate
    articles = find_articles_to_evaluate_task(topic, limit, overwrite)

    if not articles:
        logger.info(f"No articles found to evaluate for topic '{topic}'")
        return {
            "topic": topic,
            "found": 0,
            "processed": 0,
            "succeeded": 0,
        }

    # Evaluate articles (extract enrichment data)
    evaluations = []
    for article_doc in articles:
        article_id = article_doc.get("_id")
        title = article_doc.get("title")
        abstract = article_doc.get("abstract")

        if not article_id or not title or not abstract:
            logger.warning(f"Skipping article with missing data: {article_doc.get('_id', 'N/A')}")
            continue

        # Extract TLDR from Semantic Scholar
        tldr = None
        if "tldr" in article_doc and article_doc["tldr"]:
            if isinstance(article_doc["tldr"], dict):
                tldr = article_doc["tldr"].get("text")
            elif isinstance(article_doc["tldr"], str):
                tldr = article_doc["tldr"]
        elif "semantic_scholar" in article_doc:
            s2_data = article_doc["semantic_scholar"]
            if "tldr" in s2_data and s2_data["tldr"]:
                if isinstance(s2_data["tldr"], dict):
                    tldr = s2_data["tldr"].get("text")
                elif isinstance(s2_data["tldr"], str):
                    tldr = s2_data["tldr"]

        # Extract OpenAlex data (check both canonicalized and non-canonicalized formats)
        openalex_topics = None
        openalex_primary_topic = None
        openalex_concepts = None
        article_type = None

        # Check source_data (canonicalized format) or direct field (old format)
        openalex_data = None
        if "source_data" in article_doc and "openalex" in article_doc["source_data"]:
            openalex_data = article_doc["source_data"]["openalex"]
        elif "openalex" in article_doc:
            openalex_data = article_doc["openalex"]

        if openalex_data:
            openalex_topics = openalex_data.get("topics")
            openalex_primary_topic = openalex_data.get("primary_topic")
            openalex_concepts = openalex_data.get("concepts") or openalex_data.get("x_concepts")
            article_type = openalex_data.get("type")

        # Extract MeSH headings from PubMed
        mesh_headings = None
        pubmed_data = None
        if "source_data" in article_doc and "pubmed" in article_doc["source_data"]:
            pubmed_data = article_doc["source_data"]["pubmed"]
        elif "pubmed" in article_doc:
            pubmed_data = article_doc["pubmed"]

        if pubmed_data:
            mesh_list = pubmed_data.get("MeshHeadingList") or pubmed_data.get("mesh_headings")
            if mesh_list:
                # Extract descriptor names from MeSH headings
                mesh_headings = []
                for mesh_item in mesh_list:
                    if isinstance(mesh_item, dict):
                        descriptor = mesh_item.get("DescriptorName") or mesh_item.get("descriptor_name")
                        if descriptor:
                            if isinstance(descriptor, dict):
                                mesh_headings.append(descriptor.get("text", ""))
                            else:
                                mesh_headings.append(str(descriptor))
                    elif isinstance(mesh_item, str):
                        mesh_headings.append(mesh_item)

        # Evaluate article
        evaluation = evaluate_single_article_task(
            article_id=article_id,
            title=title,
            abstract=abstract,
            topic=topic,
            tldr=tldr,
            openalex_topics=openalex_topics,
            openalex_primary_topic=openalex_primary_topic,
            openalex_concepts=openalex_concepts,
            mesh_headings=mesh_headings,
            article_type=article_type,
        )
        evaluations.append(evaluation)

    # Store all evaluations
    succeeded = 0
    for evaluation in evaluations:
        if evaluation:
            # Store evaluation
            success = store_evaluation_task(evaluation)
            if success:
                succeeded += 1

    result = {
        "topic": topic,
        "found": len(articles),
        "processed": len(evaluations),
        "succeeded": succeeded,
    }

    logger.info(
        f"Batch evaluation complete: {result['processed']} processed, "
        f"{result['succeeded']} succeeded"
    )

    return result
