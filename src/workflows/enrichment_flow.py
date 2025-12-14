"""
Prefect flow for enriching lead data with LinkedIn profiles and additional information.

This flow orchestrates LinkedIn profile discovery and lead data enrichment
to enhance researcher contact information.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime

from operations.discovery import discover_linkedin_profile
from operations.database import find_leads, update_lead
from operations.search import SearchEngine
from utils.search_cost_tracker import get_search_cost_tracker


def enrich_lead_with_linkedin_flow(
    lead_id: str,
    lead_name: str,
    affiliation: Optional[str] = None,
    engine: SearchEngine = "auto",
    save_to_db: bool = True,
) -> Dict[str, Any]:
    """
    Find LinkedIn profile for a lead and optionally update the database.

    Args:
        lead_id: MongoDB ID of the lead
        lead_name: Full name of the lead
        affiliation: University or organization name (optional)
        engine: Search engine to use
        save_to_db: Whether to save the LinkedIn URL to database

    Returns:
        Dict with:
            - lead_id: The lead ID
            - linkedin_profiles: List of found profiles
            - updated: Whether database was updated
            - best_match: Best matching profile URL

    Example:
        >>> result = enrich_lead_with_linkedin_flow(
        ...     lead_id="507f1f77bcf86cd799439011",
        ...     lead_name="Jane Doe",
        ...     affiliation="MIT",
        ...     save_to_db=True
        ... )
        >>> if result['updated']:
        ...     print(f"Updated lead with LinkedIn: {result['best_match']}")
    """
    # Discover LinkedIn profiles
    profiles = discover_linkedin_profile(
        name=lead_name,
        affiliation=affiliation,
        engine=engine,
        max_results=5,
    )

    best_match = None
    updated = False

    if profiles and len(profiles) > 0:
        # Take the first (highest scoring) result
        best_match = profiles[0].get("url")

        # Update database if requested
        if save_to_db and best_match:
            update_success = update_lead(
                lead_id=lead_id,
                updates={"social.linkedin": best_match},
            )
            updated = update_success

    return {
        "lead_id": lead_id,
        "lead_name": lead_name,
        "linkedin_profiles": profiles,
        "best_match": best_match,
        "updated": updated,
    }


def batch_enrich_linkedin_flow(
    leads: List[Dict[str, Any]],
    engine: SearchEngine = "auto",
    save_to_db: bool = True,
) -> Dict[str, Any]:
    """
    Enrich multiple leads with LinkedIn profiles in parallel.

    Args:
        leads: List of dicts with keys:
            - lead_id: MongoDB ID
            - name: Full name
            - affiliation: Optional affiliation
        engine: Search engine to use
        save_to_db: Whether to save to database

    Returns:
        Dict with:
            - total: Total leads processed
            - enriched: Number successfully enriched
            - failed: Number that failed
            - results: List of individual results

    Example:
        >>> leads = [
        ...     {"lead_id": "abc123", "name": "Alice Smith", "affiliation": "MIT"},
        ...     {"lead_id": "def456", "name": "Bob Jones", "affiliation": "Stanford"},
        ... ]
        >>> result = batch_enrich_linkedin_flow(leads, save_to_db=True)
        >>> print(f"Enriched {result['enriched']}/{result['total']} leads")
    """
    results = []
    enriched_count = 0
    failed_count = 0

    for lead in leads:
        lead_id = lead.get("lead_id")
        name = lead.get("name") or ""
        affiliation = lead.get("affiliation") or ""

        if not lead_id or not name:
            results.append({
                "lead_id": lead_id,
                "error": "Missing lead_id or name",
            })
            failed_count += 1
            continue

        try:
            result = enrich_lead_with_linkedin_flow(
                lead_id=lead_id,
                lead_name=name,
                affiliation=affiliation,
                engine=engine,
                save_to_db=save_to_db,
            )
            results.append(result)

            if result.get("updated") or result.get("best_match"):
                enriched_count += 1
            else:
                failed_count += 1

        except Exception as e:
            results.append({
                "lead_id": lead_id,
                "name": name,
                "error": str(e),
            })
            failed_count += 1

    # Get cost summary for this flow run
    tracker = get_search_cost_tracker()
    now = datetime.utcnow()
    # Get stats from last 5 minutes (covers this flow run)
    from datetime import timedelta
    recent_stats = tracker.get_usage_stats(
        start_date=now - timedelta(minutes=5)
    )
    provider_stats = tracker.get_usage_by_provider(
        start_date=now - timedelta(minutes=5)
    )

    # Create cost summary artifact for Prefect UI
    cost_markdown = f"""# LinkedIn Enrichment Cost Summary

## Overview
- **Total Leads Processed**: {len(leads)}
- **Successfully Enriched**: {enriched_count}
- **Failed**: {failed_count}

## Search API Usage
- **Total Searches**: {recent_stats['total_searches']}
- **Total Results**: {recent_stats['total_results']}
- **Total Cost**: ${recent_stats['total_cost_usd']:.6f}

## Cost by Provider
"""

    for provider, stats in provider_stats.items():
        cost_markdown += f"""
### {provider.upper()}
- Searches: {stats['total_searches']}
- Results: {stats['total_results']}
- Cost: ${stats['total_cost_usd']:.6f}
"""

    # Artifact creation removed (Prefect dependency removed)

    return {
        "total": len(leads),
        "enriched": enriched_count,
        "failed": failed_count,
        "results": results,
        "search_cost_usd": recent_stats['total_cost_usd'],
        "search_count": recent_stats['total_searches'],
    }


def enrich_missing_linkedin_flow(
    limit: int = 100,
    engine: SearchEngine = "auto",
) -> Dict[str, Any]:
    """
    Find all leads without LinkedIn profiles and enrich them.

    Args:
        limit: Maximum number of leads to process
        engine: Search engine to use

    Returns:
        Dict with enrichment summary

    Example:
        >>> result = enrich_missing_linkedin_flow(limit=50)
        >>> print(f"Enriched {result['enriched']} of {result['total']} leads")
    """
    # Find leads without LinkedIn
    query = {"social.linkedin": {"$exists": False}}
    leads_data = find_leads(query=query, limit=limit)

    if not leads_data:
        return {
            "total": 0,
            "enriched": 0,
            "failed": 0,
            "message": "No leads without LinkedIn found",
        }

    # Convert to format needed for batch enrichment
    leads = []
    for lead in leads_data:
        leads.append({
            "lead_id": str(lead["_id"]),
            "name": lead.get("name") or "",
            "affiliation": lead.get("affiliation") or "",
        })

    # Batch enrich
    result = batch_enrich_linkedin_flow(
        leads=leads,
        engine=engine,
        save_to_db=True,
    )

    return result


def discover_linkedin_profiles_flow(
    researchers: List[Dict[str, str]],
    engine: SearchEngine = "auto",
) -> List[Dict[str, Any]]:
    """
    Discover LinkedIn profiles for multiple researchers.

    Note: This flow only discovers profiles, it does not save to database.
    Use batch_enrich_linkedin_flow to save results.

    Args:
        researchers: List of dicts with keys:
            - name: Full name
            - affiliation: Optional affiliation
        engine: Search engine to use

    Returns:
        List of discovery results

    Example:
        >>> researchers = [
        ...     {"name": "Alice Smith", "affiliation": "MIT"},
        ...     {"name": "Bob Jones", "affiliation": "Stanford"},
        ... ]
        >>> results = discover_linkedin_profiles_flow(researchers)
        >>> for result in results:
        ...     print(f"{result['name']}: {len(result['profiles'])} profiles")
    """
    results = []

    for researcher in researchers:
        name = researcher.get("name")
        affiliation = researcher.get("affiliation")

        if not name:
            results.append({
                "name": name,
                "error": "Missing name",
            })
            continue

        profiles = discover_linkedin_profile(
            name=name,
            affiliation=affiliation,
            engine=engine,
            max_results=5,
        )

        results.append({
            "name": name,
            "affiliation": affiliation,
            "profiles": profiles,
            "count": len(profiles),
        })

    return results
