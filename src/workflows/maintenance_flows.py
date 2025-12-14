"""
Prefect flows for database maintenance and administrative tasks.

This module provides flows for database statistics, data cleanup, migrations,
and LLM usage cost reporting.
"""

from typing import Dict, Any
from datetime import datetime, timedelta

from operations.database import (
    get_database_stats,
    count_documents,
    find_leads,
    find_articles,
)


def get_llm_usage_stats_task(
    days: int = 30,
) -> Dict[str, Any]:
    """
    Get LLM usage statistics for the specified time period.

    Args:
        days: Number of days to look back

    Returns:
        Dict with LLM usage statistics
    """
    from src.db.connection import get_db

    db = get_db()

    # Calculate date threshold
    threshold = datetime.utcnow() - timedelta(days=days)

    # Get all LLM usage records
    usage_records = list(
        db["llm_usage"].find({"timestamp": {"$gte": threshold}}).sort("timestamp", -1)
    )

    if not usage_records:
        return {
            "total_calls": 0,
            "total_tokens": 0,
            "total_cost": 0.0,
            "by_provider": {},
            "by_context": {},
        }

    # Aggregate statistics
    total_calls = len(usage_records)
    total_tokens = sum(r.get("total_tokens", 0) for r in usage_records)
    total_cost = sum(r.get("cost", 0.0) for r in usage_records)

    # Group by provider
    by_provider = {}
    for record in usage_records:
        provider = record.get("provider", "unknown")
        if provider not in by_provider:
            by_provider[provider] = {
                "calls": 0,
                "tokens": 0,
                "cost": 0.0,
            }
        by_provider[provider]["calls"] += 1
        by_provider[provider]["tokens"] += record.get("total_tokens", 0)
        by_provider[provider]["cost"] += record.get("cost", 0.0)

    # Group by context
    by_context = {}
    for record in usage_records:
        context = record.get("context", "unknown")
        if context not in by_context:
            by_context[context] = {
                "calls": 0,
                "tokens": 0,
                "cost": 0.0,
            }
        by_context[context]["calls"] += 1
        by_context[context]["tokens"] += record.get("total_tokens", 0)
        by_context[context]["cost"] += record.get("cost", 0.0)

    return {
        "total_calls": total_calls,
        "total_tokens": total_tokens,
        "total_cost": total_cost,
        "by_provider": by_provider,
        "by_context": by_context,
        "days": days,
    }


def calculate_avg_publications_task() -> float:
    """
    Calculate average publications per researcher using multiple field patterns.

    Tries multiple common field patterns and returns the best result:
    - publications: array of objects/ids
    - article_ids: array of article ids
    - pub_count: numeric precomputed field
    - publications: array of article references

    Returns:
        Average publications per researcher
    """
    from shared.mongo_handler import get_db

    db = get_db()
    leads_collection = db["researchers"]

    pipelines = {
        "publications": [
            {"$project": {"cnt": {"$size": {"$ifNull": ["$publications", []]}}}},
            {"$group": {"_id": None, "total": {"$sum": "$cnt"}, "n": {"$sum": 1}}},
        ],
        "article_ids": [
            {"$project": {"cnt": {"$size": {"$ifNull": ["$article_ids", []]}}}},
            {"$group": {"_id": None, "total": {"$sum": "$cnt"}, "n": {"$sum": 1}}},
        ],
        "publications": [
            {"$project": {"cnt": {"$size": {"$ifNull": ["$publications", []]}}}},
            {"$group": {"_id": None, "total": {"$sum": "$cnt"}, "n": {"$sum": 1}}},
        ],
        "pub_count": [
            {"$match": {"pub_count": {"$exists": True}}},
            {"$project": {"cnt": {"$ifNull": ["$pub_count", 0]}}},
            {"$group": {"_id": None, "total": {"$sum": "$cnt"}, "n": {"$sum": 1}}},
        ],
    }

    best_avg = 0.0
    best_n = -1

    for pipeline in pipelines.values():
        try:
            agg = list(leads_collection.aggregate(pipeline, allowDiskUse=True))
        except Exception:
            continue
        if not agg:
            continue
        total = float(agg[0].get("total", 0.0) or 0.0)
        n = int(agg[0].get("n", 0) or 0)
        if n > 0:
            avg = total / n
            if n > best_n or (n == best_n and avg > best_avg):
                best_avg = avg
                best_n = n

    return round(best_avg, 2)


def database_statistics_flow() -> Dict[str, Any]:
    """
    Get comprehensive database statistics.

    Returns:
        Dict with:
            - db_name: Database name
            - collection_counts: Document counts for each collection
            - lead_statistics: Detailed lead statistics
            - article_statistics: Detailed article statistics
            - avg_publications_per_researcher: Average publications
            - timestamp: When stats were generated

    Example:
        >>> stats = database_statistics_flow()
        >>> print(f"Total leads: {stats['collection_counts']['leads']}")
        >>> print(f"Leads with LinkedIn: {stats['lead_statistics']['with_linkedin']}")
        >>> print(f"Avg pubs/researcher: {stats['avg_publications_per_researcher']}")
    """
    from shared.mongo_handler import get_db
    from shared.config import config

    # Get database name
    try:
        db_name = config.app.database.name
    except Exception:
        db = get_db()
        db_name = db.name

    # Get basic collection counts
    collection_counts = get_database_stats()

    # Get detailed lead statistics
    total_leads = collection_counts["leads"]

    # Email - check multiple patterns
    leads_with_email = count_documents(
        "leads",
        {
            "$or": [
                {"email": {"$exists": True, "$type": "string", "$ne": ""}},
                {"emails": {"$exists": True, "$type": "array", "$ne": []}},
            ]
        },
    )

    # Phone - check multiple patterns
    leads_with_phone = count_documents(
        "leads",
        {
            "$or": [
                {"phone": {"$exists": True, "$type": "string", "$ne": ""}},
                {"phones": {"$exists": True, "$type": "array", "$ne": []}},
            ]
        },
    )

    # LinkedIn - check multiple patterns
    leads_with_linkedin = count_documents(
        "leads",
        {
            "$or": [
                {"social.linkedin": {"$exists": True, "$ne": ""}},
                {"linkedin_url": {"$exists": True, "$type": "string", "$ne": ""}},
                {"linkedin": {"$exists": True, "$type": "string", "$ne": ""}},
                {"profiles.linkedin": {"$exists": True, "$ne": None}},
            ]
        },
    )

    leads_with_fit_score = count_documents("leads", {"fit_score": {"$exists": True}})
    leads_with_completeness = count_documents(
        "leads", {"completeness_score": {"$exists": True}}
    )
    leads_with_summary = count_documents("leads", {"summary": {"$exists": True}})

    # Get article statistics
    total_articles = collection_counts["articles"]

    # Articles with DOI
    articles_with_doi = count_documents(
        "articles", {"doi": {"$exists": True, "$type": "string", "$ne": ""}}
    )

    # Articles with evaluations
    articles_with_evaluations = count_documents(
        "articles", {"evaluations": {"$exists": True}}
    )

    # Articles by source
    articles_by_source = {}
    for source in ["arxiv", "pubmed", "europepmc"]:
        count = count_documents("articles", {"source": source})
        articles_by_source[source] = count

    # Calculate average publications per researcher
    avg_pubs = calculate_avg_publications_task()

    return {
        "db_name": db_name,
        "collection_counts": collection_counts,
        "lead_statistics": {
            "total": total_leads,
            "with_email": leads_with_email,
            "with_phone": leads_with_phone,
            "with_linkedin": leads_with_linkedin,
            "with_fit_score": leads_with_fit_score,
            "with_completeness_score": leads_with_completeness,
            "with_summary": leads_with_summary,
            "percentage_with_email": (
                (leads_with_email / total_leads * 100) if total_leads > 0 else 0
            ),
            "percentage_with_phone": (
                (leads_with_phone / total_leads * 100) if total_leads > 0 else 0
            ),
            "percentage_with_linkedin": (
                (leads_with_linkedin / total_leads * 100) if total_leads > 0 else 0
            ),
            "percentage_scored": (
                (leads_with_fit_score / total_leads * 100) if total_leads > 0 else 0
            ),
        },
        "article_statistics": {
            "total": total_articles,
            "with_doi": articles_with_doi,
            "with_evaluations": articles_with_evaluations,
            "by_source": articles_by_source,
            "percentage_with_doi": (
                (articles_with_doi / total_articles * 100) if total_articles > 0 else 0
            ),
        },
        "avg_publications_per_researcher": avg_pubs,
        "timestamp": datetime.utcnow().isoformat(),
    }


def llm_cost_report_flow(
    days: int = 30,
) -> Dict[str, Any]:
    """
    Generate LLM usage and cost report.

    Args:
        days: Number of days to include in report

    Returns:
        Dict with LLM usage and cost breakdown

    Example:
        >>> report = llm_cost_report_flow(days=7)
        >>> print(f"Total cost (7 days): ${report['total_cost']:.2f}")
        >>> print(f"Total calls: {report['total_calls']}")
    """
    stats = get_llm_usage_stats_task(days=days)

    # Add formatted summary
    summary = f"""
LLM Usage Report ({days} days)
{'=' * 50}
Total API Calls: {stats['total_calls']:,}
Total Tokens: {stats['total_tokens']:,}
Total Cost: ${stats['total_cost']:.2f}

By Provider:
"""

    for provider, data in stats["by_provider"].items():
        summary += f"\n{provider}:"
        summary += f"\n  Calls: {data['calls']:,}"
        summary += f"\n  Tokens: {data['tokens']:,}"
        summary += f"\n  Cost: ${data['cost']:.2f}"

    summary += "\n\nBy Context:"
    for context, data in stats["by_context"].items():
        summary += f"\n{context}:"
        summary += f"\n  Calls: {data['calls']:,}"
        summary += f"\n  Tokens: {data['tokens']:,}"
        summary += f"\n  Cost: ${data['cost']:.2f}"

    stats["summary_text"] = summary

    return stats


def data_quality_check_flow(
    sample_size: int = 100,
) -> Dict[str, Any]:
    """
    Check data quality across leads and articles.

    Args:
        sample_size: Number of documents to sample

    Returns:
        Dict with quality check results

    Example:
        >>> report = data_quality_check_flow(sample_size=100)
        >>> print(f"Leads with missing emails: {report['lead_issues']['missing_email']}")
    """
    # Sample leads
    sample_leads = find_leads(query={}, limit=sample_size)

    # Check for common issues
    lead_issues = {
        "missing_email": 0,
        "missing_affiliation": 0,
        "invalid_email_format": 0,
        "duplicate_names": 0,
        "missing_social": 0,
    }

    seen_names = {}
    for lead in sample_leads:
        # Missing email
        if not lead.get("email") or lead.get("email") == "":
            lead_issues["missing_email"] += 1

        # Invalid email format
        email = lead.get("email", "")
        if email and "@" not in email:
            lead_issues["invalid_email_format"] += 1

        # Missing affiliation
        if not lead.get("affiliation"):
            lead_issues["missing_affiliation"] += 1

        # Missing social links
        if not lead.get("social"):
            lead_issues["missing_social"] += 1

        # Duplicate names
        name = lead.get("name", "")
        if name in seen_names:
            lead_issues["duplicate_names"] += 1
        seen_names[name] = True

    # Sample articles
    sample_articles = find_articles(query={}, limit=sample_size)

    article_issues = {
        "missing_title": 0,
        "missing_abstract": 0,
        "missing_authors": 0,
        "missing_doi": 0,
    }

    for article in sample_articles:
        if not article.get("title"):
            article_issues["missing_title"] += 1
        if not article.get("abstract"):
            article_issues["missing_abstract"] += 1
        if not article.get("authors"):
            article_issues["missing_authors"] += 1
        if not article.get("doi"):
            article_issues["missing_doi"] += 1

    return {
        "sample_size": sample_size,
        "lead_issues": lead_issues,
        "article_issues": article_issues,
        "timestamp": datetime.utcnow().isoformat(),
    }


def cleanup_duplicates_flow(
    limit: int = 1000,
) -> Dict[str, Any]:
    """
    Identify duplicate leads based on name and affiliation.

    Note: This flow only identifies duplicates, it doesn't delete them.
    Manual review is recommended before deletion.

    Args:
        limit: Maximum number of leads to check

    Returns:
        Dict with duplicate information

    Example:
        >>> result = cleanup_duplicates_flow(limit=500)
        >>> print(f"Found {result['duplicate_count']} potential duplicates")
    """
    from src.db.connection import get_db

    db = get_db()

    # Find duplicates using aggregation
    pipeline = [
        {
            "$group": {
                "_id": {"name": "$name", "affiliation": "$affiliation"},
                "count": {"$sum": 1},
                "ids": {"$push": "$_id"},
            }
        },
        {"$match": {"count": {"$gt": 1}}},
        {"$limit": limit},
    ]

    duplicates = list(db["researchers"].aggregate(pipeline))

    duplicate_groups = []
    total_duplicates = 0

    for dup in duplicates:
        duplicate_groups.append({
            "name": dup["_id"]["name"],
            "affiliation": dup["_id"]["affiliation"],
            "count": dup["count"],
            "ids": [str(id) for id in dup["ids"]],
        })
        total_duplicates += dup["count"] - 1  # Count extras

    return {
        "duplicate_count": total_duplicates,
        "duplicate_groups": len(duplicate_groups),
        "duplicates": duplicate_groups,
        "timestamp": datetime.utcnow().isoformat(),
    }


def database_maintenance_flow(
    check_quality: bool = True,
    check_duplicates: bool = True,
    generate_stats: bool = True,
) -> Dict[str, Any]:
    """
    Run comprehensive database maintenance.

    This flow runs multiple maintenance tasks in parallel:
    - Database statistics
    - Data quality checks
    - Duplicate detection

    Args:
        check_quality: Whether to run quality checks
        check_duplicates: Whether to check for duplicates
        generate_stats: Whether to generate statistics

    Returns:
        Dict with all maintenance results

    Example:
        >>> result = database_maintenance_flow(
        ...     check_quality=True,
        ...     check_duplicates=True
        ... )
        >>> print(f"Total leads: {result['stats']['collection_counts']['leads']}")
    """
    results = {}

    # Run stats (in parallel)
    if generate_stats:
        results["stats"] = database_statistics_flow()

    # Run quality check (in parallel)
    if check_quality:
        results["quality"] = data_quality_check_flow(sample_size=100)

    # Run duplicate check (in parallel)
    if check_duplicates:
        results["duplicates"] = cleanup_duplicates_flow(limit=500)

    results["timestamp"] = datetime.utcnow().isoformat()

    return results
