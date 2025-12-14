"""
Migration script to backfill researcher affiliations from article authorships.

This migration addresses researchers missing current_affiliation by extracting
affiliation data from their linked articles' authorship records.
"""

from __future__ import annotations

import logging
from typing import Dict, Any, Optional
from datetime import datetime

from db.connection import get_db

logger = logging.getLogger(__name__)


def find_researcher_in_article_authors(
    researcher_id: str,
    article: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """
    Find the researcher's author record in the article's authors list.

    Args:
        researcher_id: Semantic Scholar author ID (authorId)
        article: Article document

    Returns:
        Author dict if found, None otherwise
    """
    authors = article.get("authors", [])

    for author in authors:
        # Check if this author matches the researcher by authorId
        author_id = author.get("identifiers", {}).get("semantic_scholar_id")
        if author_id == researcher_id:
            return author

        # Also check ORCID match
        author_orcid = author.get("identifiers", {}).get("orcid")
        if author_orcid:
            # TODO: Would need to look up researcher's ORCID for comparison
            pass

    return None


def extract_affiliation_from_author(author: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """
    Extract affiliation data from an article author record.

    Args:
        author: Author dict from article

    Returns:
        Dict with affiliation fields or None
    """
    if "affiliations" not in author or not author["affiliations"]:
        return None

    # Get first affiliation (most recent/primary)
    first_aff = author["affiliations"][0]

    affiliation_data = {}

    if first_aff.get("name"):
        affiliation_data["current_affiliation"] = first_aff["name"]

    if first_aff.get("ror_id"):
        affiliation_data["affiliation_ror"] = first_aff["ror_id"]

    if first_aff.get("country"):
        affiliation_data["affiliation_country"] = first_aff["country"]

    return affiliation_data if affiliation_data else None


def migrate_researcher_affiliations(
    db,
    dry_run: bool = False,
    limit: Optional[int] = None
) -> Dict[str, Any]:
    """
    Migrate researcher affiliations from article authorships.

    This migration:
    1. Finds researchers missing current_affiliation
    2. Looks up their linked articles (via publication_ids)
    3. Extracts affiliation from article authorship records
    4. Updates researcher documents

    Args:
        db: MongoDB database connection
        dry_run: If True, only report what would be done without making changes
        limit: Optional limit on number of researchers to process

    Returns:
        Dict with migration statistics
    """
    researchers_coll = db.researchers
    articles_coll = db.articles

    stats = {
        "researchers_checked": 0,
        "researchers_updated": 0,
        "affiliations_found": 0,
        "no_articles_linked": 0,
        "no_affiliation_in_articles": 0,
    }

    # Find researchers missing current_affiliation
    query = {
        "$or": [
            {"current_affiliation": {"$exists": False}},
            {"current_affiliation": None},
            {"current_affiliation": ""}
        ]
    }

    total_count = researchers_coll.count_documents(query)
    logger.info(f"Found {total_count} researchers missing current_affiliation")

    cursor = researchers_coll.find(query)
    if limit:
        cursor = cursor.limit(limit)

    for researcher in cursor:
        stats["researchers_checked"] += 1
        researcher_id = researcher.get("authorId")
        researcher_name = researcher.get("name", "Unknown")

        if stats["researchers_checked"] % 100 == 0:
            logger.info(f"Processed {stats['researchers_checked']}/{total_count} researchers...")

        # Check if researcher has linked articles
        publication_ids = researcher.get("publication_ids", [])
        if not publication_ids:
            stats["no_articles_linked"] += 1
            logger.debug(f"Researcher {researcher_name} has no linked articles")
            continue

        # Look through linked articles for affiliation data
        affiliation_data = None

        for article in articles_coll.find({"_id": {"$in": publication_ids}}):
            # Find this researcher in the article's authors
            author_record = find_researcher_in_article_authors(researcher_id, article)

            if author_record:
                # Try to extract affiliation
                affiliation_data = extract_affiliation_from_author(author_record)

                if affiliation_data:
                    stats["affiliations_found"] += 1
                    logger.debug(
                        f"Found affiliation for {researcher_name}: "
                        f"{affiliation_data.get('current_affiliation')}"
                    )
                    break

        if not affiliation_data:
            stats["no_affiliation_in_articles"] += 1
            logger.debug(f"No affiliation found in articles for {researcher_name}")
            continue

        # Update researcher document
        if not dry_run:
            update_data = {
                **affiliation_data,
                "updated_at": datetime.utcnow(),
            }

            result = researchers_coll.update_one(
                {"_id": researcher["_id"]},
                {"$set": update_data}
            )

            if result.modified_count > 0:
                stats["researchers_updated"] += 1
                logger.info(
                    f"Updated {researcher_name} with affiliation: "
                    f"{affiliation_data.get('current_affiliation')}"
                )
        else:
            # Dry run - just count what we would update
            stats["researchers_updated"] += 1
            logger.info(
                f"[DRY RUN] Would update {researcher_name} with affiliation: "
                f"{affiliation_data.get('current_affiliation')}"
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
    dry_run_stats = migrate_researcher_affiliations(db, dry_run=True, limit=10)

    print("\nDry run results:")
    print(f"  Researchers checked: {dry_run_stats['researchers_checked']}")
    print(f"  Would update: {dry_run_stats['researchers_updated']}")
    print(f"  Affiliations found: {dry_run_stats['affiliations_found']}")
    print(f"  No articles linked: {dry_run_stats['no_articles_linked']}")
    print(f"  No affiliation in articles: {dry_run_stats['no_affiliation_in_articles']}")

    # Prompt for confirmation
    response = input("\nRun actual migration? (yes/no): ")
    if response.lower() == "yes":
        logger.info("=" * 80)
        logger.info("RUNNING ACTUAL MIGRATION")
        logger.info("=" * 80)
        actual_stats = migrate_researcher_affiliations(db, dry_run=False)

        print("\nMigration results:")
        print(f"  Researchers checked: {actual_stats['researchers_checked']}")
        print(f"  Researchers updated: {actual_stats['researchers_updated']}")
        print(f"  Affiliations found: {actual_stats['affiliations_found']}")
        print(f"  No articles linked: {actual_stats['no_articles_linked']}")
        print(f"  No affiliation in articles: {actual_stats['no_affiliation_in_articles']}")
    else:
        print("Migration cancelled.")
