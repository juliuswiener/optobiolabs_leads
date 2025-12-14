"""
Prefect flows for data quality operations.

This module provides flows for deduplication, organization linking,
and other data quality improvement tasks.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime
from typing import Any, Dict, List, Optional


from shared.config import config
from shared.mongo_handler import get_leads_collection

logger = logging.getLogger(__name__)


def _normalize_text(text: str) -> str:
    """Normalize text for comparison (remove accents, lowercase, clean)."""
    text = unicodedata.normalize("NFKD", text or "")
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def _get_primary_key(doc: Dict[str, Any]) -> Optional[str]:
    """
    Generate primary key for lead deduplication.

    Uses email if available, otherwise normalized name + affiliation.
    """
    # Prefer email key
    email = (doc.get("email") or doc.get("primary_email") or "").strip().lower()
    if email:
        return f"email:{email}"

    # Fall back to name + affiliation
    name = (
        (doc.get("clean", {}).get("name", {}).get("canonical"))
        or doc.get("name")
        or ""
    )
    aff = (
        (doc.get("clean", {}).get("affiliation", {}).get("normalized"))
        or doc.get("affiliation")
        or ""
    )
    key = f"name_aff:{_normalize_text(name)}|{_normalize_text(aff)}"

    if key == "name_aff:|":
        return None

    return key


def _calculate_completeness_score(doc: Dict[str, Any]) -> int:
    """Calculate completeness score for lead ranking."""
    try:
        weights = config.app.scoring.data_completeness_weights
    except (AttributeError, KeyError):
        # Default weights if config not available
        weights = type('obj', (object,), {
            'email': 30, 'job_title': 15, 'linkedin_profile': 20,
            'phone': 15, 'address': 10, 'publications': 5, 'research_areas': 5
        })()

    score = 0
    if doc.get("email") or doc.get("primary_email"):
        score += weights.email
    if doc.get("job_title"):
        score += weights.job_title
    if doc.get("linkedin_profile"):
        score += weights.linkedin_profile
    if doc.get("phone") or doc.get("phone_number"):
        score += weights.phone
    if doc.get("address"):
        score += weights.address
    if doc.get("publications"):
        score += weights.publications
    if doc.get("research_areas"):
        score += weights.research_areas
    if doc.get("organization_links"):
        score += 5

    return score


def _merge_documents(base: Dict[str, Any], other: Dict[str, Any]) -> Dict[str, Any]:
    """Merge two lead documents, preferring non-empty values."""
    merged = dict(base)

    def choose(a, b):
        return b if (b not in (None, "", [], {})) else a

    # Simple field preference
    for field in [
        "name", "email", "primary_email", "job_title", "affiliation",
        "phone", "phone_number", "address", "linkedin_profile", "website"
    ]:
        merged[field] = choose(merged.get(field), other.get(field))

    # Merge lists (deduplicate)
    for field in ["publications", "research_areas", "notes"]:
        a = merged.get(field) or []
        b = other.get(field) or []
        if isinstance(a, list) and isinstance(b, list):
            merged[field] = list({str(x): x for x in a + b}.values())

    # Merge nested clean data
    if other.get("clean"):
        merged.setdefault("clean", {}).update(other["clean"])

    # Merge evaluations
    if other.get("evaluations"):
        ev = merged.get("evaluations", {})
        for k, v in other["evaluations"].items():
            if k not in ev:
                ev[k] = v
        merged["evaluations"] = ev

    # Organization links union
    if other.get("organization_links"):
        a = merged.get("organization_links", [])
        b = other.get("organization_links", [])
        merged["organization_links"] = a + [x for x in b if x not in a]

    # Track merged IDs
    merged_ids = set(merged.get("merged_from_ids", []))
    if other.get("_id"):
        merged_ids.add(str(other["_id"]))
    merged["merged_from_ids"] = list(merged_ids)

    return merged


def process_duplicate_group_task(group: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Process a group of duplicate leads by merging them.

    Args:
        group: List of duplicate lead documents

    Returns:
        Dict with merge result
    """
    try:
        # Rank by completeness score
        ranked = sorted(group, key=_calculate_completeness_score, reverse=True)
        primary = ranked[0]
        rest = ranked[1:]

        # Merge all documents into primary
        merged_doc = dict(primary)
        for other in rest:
            merged_doc = _merge_documents(merged_doc, other)

        # Update database
        collection = get_leads_collection()

        # Update primary document
        collection.update_one({"_id": primary["_id"]}, {"$set": merged_doc})

        # Mark others as merged
        for other in rest:
            collection.update_one(
                {"_id": other["_id"]},
                {
                    "$set": {
                        "dedupe.merged_into_id": primary["_id"],
                        "dedupe.merged_at": datetime.utcnow(),
                    }
                },
            )

        return {
            "success": True,
            "primary_id": str(primary["_id"]),
            "merged_count": len(rest),
        }

    except Exception as e:
        logger.error(f"Error processing duplicate group: {e}")
        return {
            "success": False,
            "error": str(e),
        }


def deduplicate_leads_flow(
    limit: int = 1000,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """
    Find and merge duplicate leads based on email or name+affiliation.

    Args:
        limit: Maximum number of leads to process
        dry_run: If True, only report duplicates without merging

    Returns:
        Dict with:
            - total_leads: Total leads processed
            - duplicate_groups: Number of duplicate groups found
            - merged_groups: Number of groups merged
            - total_merged: Total duplicate records merged

    Example:
        >>> result = deduplicate_leads_flow(limit=500)
        >>> print(f"Merged {result['total_merged']} duplicates")
    """
    collection = get_leads_collection()

    # Fetch leads
    docs = list(collection.find({}).limit(limit))

    # Group by primary key
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for doc in docs:
        key = _get_primary_key(doc)
        if not key:
            continue
        groups.setdefault(key, []).append(doc)

    # Find duplicate groups (more than 1 lead per key)
    duplicate_groups = [g for g in groups.values() if len(g) > 1]

    logger.info(
        f"Found {len(duplicate_groups)} duplicate groups "
        f"from {len(docs)} leads ({len(groups)} unique keys)"
    )

    if dry_run:
        # Just report, don't merge
        duplicate_info = []
        for group in duplicate_groups:
            duplicate_info.append({
                "count": len(group),
                "ids": [str(doc["_id"]) for doc in group],
                "names": [doc.get("name", "Unknown") for doc in group],
            })

        return {
            "total_leads": len(docs),
            "duplicate_groups": len(duplicate_groups),
            "dry_run": True,
            "duplicates": duplicate_info,
        }

    # Process duplicate groups
    results = []
    for group in duplicate_groups:
        result = process_duplicate_group_task(group)
        results.append(result)

    # Calculate statistics
    successful = sum(1 for r in results if r.get("success"))
    total_merged = sum(r.get("merged_count", 0) for r in results if r.get("success"))

    return {
        "total_leads": len(docs),
        "duplicate_groups": len(duplicate_groups),
        "merged_groups": successful,
        "total_merged": total_merged,
        "dry_run": False,
    }


def link_lead_organization_task(lead_id: str, affiliation: str) -> Dict[str, Any]:
    """
    Link a lead to an organization via ROR lookup.

    Args:
        lead_id: Lead ID
        affiliation: Affiliation text

    Returns:
        Dict with link result
    """
    try:
        from utils.ror_client import search_organization_by_affiliation

        org = search_organization_by_affiliation(affiliation)

        if org:
            # Update lead with organization link
            collection = get_leads_collection()
            collection.update_one(
                {"_id": lead_id},
                {
                    "$set": {
                        "organization_link": {
                            "ror_id": org.get("ror_id"),
                            "name": org.get("canonical_name"),
                            "linked_at": datetime.utcnow(),
                        }
                    }
                },
            )

            return {
                "success": True,
                "lead_id": lead_id,
                "org_name": org.get("canonical_name"),
            }
        else:
            return {
                "success": False,
                "lead_id": lead_id,
                "reason": "No ROR match found",
            }

    except Exception as e:
        return {
            "success": False,
            "lead_id": lead_id,
            "error": str(e),
        }


def link_organizations_flow(
    limit: int = 100,
) -> Dict[str, Any]:
    """
    Link leads to ROR organizations based on affiliations.

    Args:
        limit: Maximum leads to process

    Returns:
        Dict with linking statistics
    """
    collection = get_leads_collection()

    # Find leads without organization links
    query = {"organization_link": {"$exists": False}, "affiliation": {"$exists": True}}
    leads = list(collection.find(query).limit(limit))

    results = []
    for lead in leads:
        result = link_lead_organization_task(
            lead_id=str(lead["_id"]),
            affiliation=lead.get("affiliation", ""),
        )
        results.append(result)

    successful = sum(1 for r in results if r.get("success"))

    return {
        "total": len(leads),
        "successful": successful,
        "failed": len(results) - successful,
    }
