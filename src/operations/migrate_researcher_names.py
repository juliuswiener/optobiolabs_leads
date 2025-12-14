"""
Migration script to normalize researcher names.

This migration creates a standardized top-level 'person' object following ORCID's
schema and collects all name variants into 'other_names' array.
"""

from __future__ import annotations

import logging
from typing import Dict, Any, Optional
from datetime import datetime

from db.connection import get_db
from operations.name_normalization import normalize_researcher_name
from operations.namsor_client import NamSorClient

logger = logging.getLogger(__name__)


def migrate_researcher_names(
    db,
    dry_run: bool = False,
    use_namsor: bool = True,
    limit: Optional[int] = None
) -> Dict[str, Any]:
    """
    Migrate all researchers to have normalized person object and name variants.

    This migration:
    1. Extracts name data from sources (priority: ORCID > PubMed > Semantic Scholar > OpenAlex)
    2. Creates top-level 'person' object following ORCID schema
    3. Collects all name variants into 'other_names' array
    4. Uses NamSor API to split names when first/last not separated

    Args:
        db: MongoDB database connection
        dry_run: If True, only report what would be done without making changes
        use_namsor: Whether to use NamSor API for name splitting
        limit: Optional limit on number of researchers to process

    Returns:
        Dict with migration statistics
    """
    researchers_coll = db.researchers

    stats = {
        "researchers_checked": 0,
        "researchers_updated": 0,
        "source_orcid": 0,
        "source_pubmed": 0,
        "source_semantic_scholar": 0,
        "source_openalex": 0,
        "namsor_splits": 0,
        "no_valid_name": 0,
    }

    # Initialize NamSor client (reuse for all requests)
    namsor_client = None
    if use_namsor:
        try:
            namsor_client = NamSorClient()
            logger.info("NamSor client initialized for name splitting")
        except Exception as e:
            logger.warning(f"Could not initialize NamSor client: {e}")
            logger.warning("Continuing without NamSor name splitting")
            use_namsor = False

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

        # Normalize name
        normalized = normalize_researcher_name(
            researcher,
            use_namsor=use_namsor,
            namsor_client=namsor_client
        )

        if not normalized or "person" not in normalized:
            stats["no_valid_name"] += 1
            logger.debug(f"No valid name data for {researcher_name}")
            continue

        # Track source
        source = normalized["person"].get("source")
        if source == "orcid":
            stats["source_orcid"] += 1
        elif source == "pubmed":
            stats["source_pubmed"] += 1
        elif source == "semantic_scholar":
            stats["source_semantic_scholar"] += 1
        elif source == "openalex":
            stats["source_openalex"] += 1

        # Track NamSor splits
        if "namsor_split" in normalized["person"]:
            stats["namsor_splits"] += 1

        # Update researcher document
        if not dry_run:
            update_data = {
                "person": normalized["person"],
                "other_names": normalized.get("other_names", []),
                "updated_at": datetime.utcnow(),
            }

            result = researchers_coll.update_one(
                {"_id": researcher["_id"]},
                {"$set": update_data}
            )

            if result.modified_count > 0:
                stats["researchers_updated"] += 1
                logger.debug(
                    f"Updated {researcher_name} with normalized name from {source}"
                )
        else:
            # Dry run - just count what we would update
            stats["researchers_updated"] += 1
            logger.debug(
                f"[DRY RUN] Would update {researcher_name} with name from {source}"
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
    dry_run_stats = migrate_researcher_names(db, dry_run=True, limit=10, use_namsor=True)

    print("\nDry run results (first 10 researchers):")
    print(f"  Researchers checked: {dry_run_stats['researchers_checked']}")
    print(f"  Would update: {dry_run_stats['researchers_updated']}")
    print(f"  No valid name: {dry_run_stats['no_valid_name']}")
    print(f"\nName sources:")
    print(f"  ORCID: {dry_run_stats['source_orcid']}")
    print(f"  PubMed: {dry_run_stats['source_pubmed']}")
    print(f"  Semantic Scholar: {dry_run_stats['source_semantic_scholar']}")
    print(f"  OpenAlex: {dry_run_stats['source_openalex']}")
    print(f"\nNamSor splits: {dry_run_stats['namsor_splits']}")

    print("\nRunning full migration...")
    actual_stats = migrate_researcher_names(db, dry_run=False, use_namsor=True)

    print("\nMigration results:")
    print(f"  Researchers checked: {actual_stats['researchers_checked']}")
    print(f"  Researchers updated: {actual_stats['researchers_updated']}")
    print(f"  No valid name: {actual_stats['no_valid_name']}")
    print(f"\nName sources:")
    print(f"  ORCID: {actual_stats['source_orcid']}")
    print(f"  PubMed: {actual_stats['source_pubmed']}")
    print(f"  Semantic Scholar: {actual_stats['source_semantic_scholar']}")
    print(f"  OpenAlex: {actual_stats['source_openalex']}")
    print(f"\nNamSor splits: {actual_stats['namsor_splits']}")
