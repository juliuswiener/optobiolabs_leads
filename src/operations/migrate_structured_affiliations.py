"""
Migration script to create structured affiliations array for all researchers.

This migration builds an OpenAlex-style affiliations array with institution
details and years from all available sources (OpenAlex Author API, article
authorships, PubMed).
"""

from __future__ import annotations

import logging
from typing import Dict, Any, List, Optional, Set
from datetime import datetime

from db.connection import get_db

logger = logging.getLogger(__name__)


def build_affiliations_array(researcher: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Build structured affiliations array from researcher data.

    Args:
        researcher: Researcher document

    Returns:
        List of affiliation objects in OpenAlex format
    """
    affiliations_array = []
    seen_institutions: Set[str] = set()  # Track by ROR ID to avoid duplicates

    # 1. OpenAlex Author API data (if available)
    if "openalex" in researcher and "affiliations" in researcher["openalex"]:
        for aff in researcher["openalex"]["affiliations"]:
            inst = aff.get("institution", {})
            ror_id = inst.get("ror")

            if ror_id and ror_id not in seen_institutions:
                affiliations_array.append({
                    "institution": {
                        "id": inst.get("id"),
                        "ror": ror_id,
                        "display_name": inst.get("display_name"),
                        "country_code": inst.get("country_code"),
                        "type": inst.get("type"),
                    },
                    "years": aff.get("years", []),
                    "source": "openalex_author"
                })
                seen_institutions.add(ror_id)

    # 2. Check for current_affiliation with ROR (from authorship data)
    current_aff = researcher.get("current_affiliation")
    aff_ror = researcher.get("affiliation_ror")
    aff_country = researcher.get("affiliation_country")

    if current_aff and aff_ror and aff_ror not in seen_institutions:
        affiliations_array.append({
            "institution": {
                "id": None,
                "ror": aff_ror,
                "display_name": current_aff,
                "country_code": aff_country,
                "type": None,
            },
            "years": [],
            "source": "openalex_authorship"
        })
        seen_institutions.add(aff_ror)
    elif current_aff and not aff_ror:
        # Has affiliation but no ROR (probably from PubMed)
        affiliations_array.append({
            "institution": {
                "id": None,
                "ror": None,
                "display_name": current_aff,
                "country_code": aff_country,
                "type": None,
            },
            "years": [],
            "source": "unknown"
        })

    # 3. Legacy PubMed affiliations (if stored as array in old format)
    # Note: In the new code, PubMed affiliations are stored in pubmed.affiliations
    if "pubmed" in researcher and researcher["pubmed"].get("affiliations"):
        for aff_text in researcher["pubmed"]["affiliations"]:
            affiliations_array.append({
                "institution": {
                    "id": None,
                    "ror": None,
                    "display_name": aff_text,
                    "country_code": None,
                    "type": None,
                },
                "years": [],
                "source": "pubmed"
            })

    return affiliations_array


def migrate_structured_affiliations(
    db,
    dry_run: bool = False,
    limit: Optional[int] = None
) -> Dict[str, Any]:
    """
    Migrate all researchers to have structured affiliations array.

    This migration:
    1. Builds affiliations array from OpenAlex Author data (with years)
    2. Falls back to current_affiliation if no OpenAlex data
    3. Includes PubMed affiliations as unstructured entries

    Args:
        db: MongoDB database connection
        dry_run: If True, only report what would be done without making changes
        limit: Optional limit on number of researchers to process

    Returns:
        Dict with migration statistics
    """
    researchers_coll = db.researchers

    stats = {
        "researchers_checked": 0,
        "researchers_updated": 0,
        "affiliations_found": 0,
        "no_affiliations": 0,
        "openalex_author_data": 0,
        "authorship_data": 0,
        "pubmed_data": 0,
    }

    # Process all researchers
    total_count = researchers_coll.count_documents({})
    logger.info(f"Processing {total_count} researchers...")

    cursor = researchers_coll.find({})
    if limit:
        cursor = cursor.limit(limit)

    for researcher in cursor:
        stats["researchers_checked"] += 1
        researcher_name = researcher.get("name", "Unknown")

        if stats["researchers_checked"] % 100 == 0:
            logger.info(f"Processed {stats['researchers_checked']}/{total_count} researchers...")

        # Build affiliations array
        affiliations_array = build_affiliations_array(researcher)

        if not affiliations_array:
            stats["no_affiliations"] += 1
            logger.debug(f"No affiliations for {researcher_name}")
            continue

        stats["affiliations_found"] += 1

        # Count sources
        for aff in affiliations_array:
            source = aff.get("source")
            if source == "openalex_author":
                stats["openalex_author_data"] += 1
            elif source == "openalex_authorship":
                stats["authorship_data"] += 1
            elif source == "pubmed":
                stats["pubmed_data"] += 1

        # Update researcher document
        if not dry_run:
            result = researchers_coll.update_one(
                {"_id": researcher["_id"]},
                {
                    "$set": {
                        "affiliations": affiliations_array,
                        "updated_at": datetime.utcnow(),
                    }
                }
            )

            if result.modified_count > 0:
                stats["researchers_updated"] += 1
                logger.debug(
                    f"Updated {researcher_name} with {len(affiliations_array)} affiliation(s)"
                )
        else:
            # Dry run - just count what we would update
            stats["researchers_updated"] += 1
            logger.debug(
                f"[DRY RUN] Would update {researcher_name} with {len(affiliations_array)} affiliation(s)"
            )

    logger.info(f"Migration complete. Stats: {stats}")
    return stats


if __name__ == "__main__":
    # Set up logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # Run migration
    db = get_db()

    # First do a dry run
    logger.info("=" * 80)
    logger.info("DRY RUN - Testing migration without making changes")
    logger.info("=" * 80)
    dry_run_stats = migrate_structured_affiliations(db, dry_run=True, limit=10)

    print("\nDry run results (first 10 researchers):")
    print(f"  Researchers checked: {dry_run_stats['researchers_checked']}")
    print(f"  Would update: {dry_run_stats['researchers_updated']}")
    print(f"  Affiliations found: {dry_run_stats['affiliations_found']}")
    print(f"  No affiliations: {dry_run_stats['no_affiliations']}")
    print(f"  From OpenAlex Author API: {dry_run_stats['openalex_author_data']}")
    print(f"  From article authorships: {dry_run_stats['authorship_data']}")
    print(f"  From PubMed: {dry_run_stats['pubmed_data']}")

    print("\nRunning full migration...")
    actual_stats = migrate_structured_affiliations(db, dry_run=False)

    print("\nMigration results:")
    print(f"  Researchers checked: {actual_stats['researchers_checked']}")
    print(f"  Researchers updated: {actual_stats['researchers_updated']}")
    print(f"  Affiliations found: {actual_stats['affiliations_found']}")
    print(f"  No affiliations: {actual_stats['no_affiliations']}")
    print(f"  From OpenAlex Author API: {actual_stats['openalex_author_data']}")
    print(f"  From article authorships: {actual_stats['authorship_data']}")
    print(f"  From PubMed: {actual_stats['pubmed_data']}")
