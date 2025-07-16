#!/usr/bin/env python3
"""
MongoDB Collection Consolidation Script

This script implements the optimized database schema as outlined in mongodb_collections_analysis.md.
It consolidates redundant collections and creates a cleaner, more maintainable data model.

Usage:
    python scripts/mongodb_collection_consolidation.py [--dry-run] [--backup-suffix SUFFIX]

Key changes:
- Consolidates `articles` and `research_articles` into single `articles` collection
- Consolidates `extracted_personnel` and `authors` into single `leads` collection
- Creates optimized indexes for performance
- Maintains `organizations` and operational collections (`logs`, `api_data`)
- Retains `candidate_urls` as staging collection
"""

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(project_root)

from pymongo import UpdateOne
from pymongo import errors as pymongo_errors

from src.services.data_migration import DataMigrationService
from src.shared.mongo_handler import get_db, get_mongo_client

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class CollectionConsolidator:
    """Handles the consolidation of MongoDB collections according to the optimized schema."""

    def __init__(self, dry_run: bool = False, backup_suffix: str = None):
        self.dry_run = dry_run
        self.backup_suffix = backup_suffix or f"backup_{int(time.time())}"
        self.db = get_db()
        self.stats = {
            "articles_consolidated": 0,
            "leads_consolidated": 0,
            "organizations_processed": 0,
            "errors": 0,
            "start_time": time.time(),
        }

    def run_consolidation(self) -> Dict[str, Any]:
        """Execute the complete collection consolidation process."""
        try:
            logger.info("Starting MongoDB collection consolidation...")
            logger.info(f"Dry run mode: {self.dry_run}")

            # Step 1: Backup existing collections
            if not self.dry_run:
                self._backup_collections()

            # Step 2: Create new optimized collections with indexes
            self._create_optimized_collections()

            # Step 3: Consolidate articles
            self._consolidate_articles()

            # Step 4: Consolidate leads
            self._consolidate_leads()

            # Step 5: Optimize organizations
            self._optimize_organizations()

            # Step 6: Validate migration
            validation_results = self._validate_consolidation()

            # Step 7: Cleanup (only if not dry run and validation passes)
            if not self.dry_run and all(validation_results.values()):
                self._cleanup_old_collections()

            self.stats["duration"] = time.time() - self.stats["start_time"]

            logger.info("Collection consolidation completed successfully!")
            logger.info(f"Final stats: {self.stats}")

            return {
                "success": True,
                "stats": self.stats,
                "validation_results": validation_results,
            }

        except Exception as e:
            logger.error(f"Collection consolidation failed: {e}", exc_info=True)
            self.stats["errors"] += 1
            return {"success": False, "error": str(e), "stats": self.stats}

    def _backup_collections(self):
        """Create backups of existing collections."""
        logger.info(f"Creating backups with suffix: {self.backup_suffix}")

        collections_to_backup = [
            "researchers_input",
            "scientific_articles",
            "research_articles",
            "scientific_authors",
            "extracted_personnel_data",
            "organizations",
        ]

        for collection_name in collections_to_backup:
            try:
                if collection_name in self.db.list_collection_names():
                    backup_name = f"{collection_name}_{self.backup_suffix}"
                    # Use aggregation pipeline to copy collection
                    self.db[collection_name].aggregate(
                        [{"$match": {}}, {"$out": backup_name}]
                    )
                    logger.info(f"Backed up '{collection_name}' to '{backup_name}'")
            except Exception as e:
                logger.error(f"Failed to backup collection '{collection_name}': {e}")

    def _create_optimized_collections(self):
        """Create new collections with optimized schemas and indexes."""
        logger.info("Creating optimized collections and indexes...")

        if not self.dry_run:
            # Create indexes for leads collection
            leads_collection = self.db["leads"]
            self._create_leads_indexes(leads_collection)

            # Create indexes for articles collection
            articles_collection = self.db["articles"]
            self._create_articles_indexes(articles_collection)

            # Create indexes for organizations collection
            organizations_collection = self.db["organizations"]
            self._create_organizations_indexes(organizations_collection)
        else:
            logger.info("DRY RUN: Would create optimized collections and indexes")

    def _create_leads_indexes(self, collection):
        """Create indexes for the leads collection."""
        try:
            # Unique index for email (primary deduplication)
            collection.create_index(
                [("email", 1)], unique=True, sparse=True, background=True
            )

            # Compound index for name + email (secondary deduplication)
            collection.create_index(
                [("name", 1), ("email", 1)], sparse=True, background=True
            )

            # Index for pipeline status (for filtering by processing stage)
            collection.create_index([("pipeline_status", 1)], background=True)

            # Index for LinkedIn URL (for enrichment)
            collection.create_index([("linkedin_url", 1)], sparse=True, background=True)

            # Index for data completeness score (for sorting/filtering)
            collection.create_index(
                [("data_completeness_score", -1)], sparse=True, background=True
            )

            # Index for fit score (for sorting/filtering)
            collection.create_index([("fit_score", -1)], sparse=True, background=True)

            # Index for organization IDs (for relationships)
            collection.create_index(
                [("organization_ids", 1)], sparse=True, background=True
            )

            # Index for created_at (for time-based queries)
            collection.create_index([("created_at", -1)], background=True)

            # Index for source URLs (for tracking data sources)
            collection.create_index(
                [("source_urls.url", 1)], sparse=True, background=True
            )

            logger.info("Created indexes for leads collection")

        except Exception as e:
            logger.warning(f"Some indexes for leads collection may already exist: {e}")

    def _create_articles_indexes(self, collection):
        """Create indexes for the articles collection."""
        try:
            # Unique index for DOI (primary deduplication)
            collection.create_index(
                [("doi", 1)], unique=True, sparse=True, background=True
            )

            # Text index for title and abstract (for search)
            collection.create_index(
                [("title", "text"), ("abstract", "text")], background=True
            )

            # Index for publication date (for time-based queries)
            collection.create_index(
                [("publication_date", -1)], sparse=True, background=True
            )

            # Index for journal (for filtering)
            collection.create_index([("journal", 1)], sparse=True, background=True)

            # Index for author IDs (for relationships)
            collection.create_index([("author_ids", 1)], sparse=True, background=True)

            # Index for organization IDs (for relationships)
            collection.create_index(
                [("organization_ids", 1)], sparse=True, background=True
            )

            # Index for created_at (for time-based queries)
            collection.create_index([("created_at", -1)], background=True)

            logger.info("Created indexes for articles collection")

        except Exception as e:
            logger.warning(
                f"Some indexes for articles collection may already exist: {e}"
            )

    def _create_organizations_indexes(self, collection):
        """Create indexes for the organizations collection."""
        try:
            # Unique index for name (primary deduplication)
            collection.create_index([("name", 1)], unique=True, background=True)

            # Index for ROR ID (for external integration)
            collection.create_index(
                [("ror_id", 1)], unique=True, sparse=True, background=True
            )

            # Index for website URL (for deduplication)
            collection.create_index([("website_url", 1)], sparse=True, background=True)

            # Index for organization type (for filtering)
            collection.create_index(
                [("organization_type", 1)], sparse=True, background=True
            )

            # Index for created_at (for time-based queries)
            collection.create_index([("created_at", -1)], background=True)

            logger.info("Created indexes for organizations collection")

        except Exception as e:
            logger.warning(
                f"Some indexes for organizations collection may already exist: {e}"
            )

    def _consolidate_articles(self):
        """Consolidate scientific_articles and research_articles into single articles collection."""
        logger.info("Consolidating articles collections...")

        if not self.dry_run:
            source_collections = ["scientific_articles", "research_articles"]
            migration_service = DataMigrationService()
            stats = migration_service.consolidate_articles_from_collections(
                source_collections, "articles", batch_size=1000
            )
            self.stats["articles_consolidated"] = stats["articles_consolidated"]
            self.stats["errors"] += stats["errors"]
        else:
            logger.info("DRY RUN: Would consolidate articles collections")
            # Estimate what would be processed
            total_articles = 0
            for collection_name in ["scientific_articles", "research_articles"]:
                if collection_name in self.db.list_collection_names():
                    count = self.db[collection_name].count_documents({})
                    total_articles += count
            self.stats["articles_consolidated"] = total_articles

    def _consolidate_leads(self):
        """Consolidate researchers_input, extracted_personnel and scientific_authors into single leads collection."""
        logger.info("Consolidating leads collections...")

        if not self.dry_run:
            source_collections = [
                ("researchers_input", "initial_input"),
                ("extracted_personnel_data", "website_extraction"),
                ("scientific_authors", "article_author"),
            ]
            migration_service = DataMigrationService()
            stats = migration_service.consolidate_leads_from_collections(
                source_collections, "leads", batch_size=1000
            )
            self.stats["leads_consolidated"] = stats["leads_consolidated"]
            self.stats["errors"] += stats["errors"]
        else:
            logger.info("DRY RUN: Would consolidate leads collections")
            # Estimate what would be processed
            total_leads = 0
            for collection_name, _ in [
                ("researchers_input", "initial_input"),
                ("extracted_personnel_data", "website_extraction"),
                ("scientific_authors", "article_author"),
            ]:
                if collection_name in self.db.list_collection_names():
                    count = self.db[collection_name].count_documents({})
                    total_leads += count
            self.stats["leads_consolidated"] = total_leads

    def _optimize_organizations(self):
        """Optimize the organizations collection structure."""
        logger.info("Optimizing organizations collection...")

        if "organizations" not in self.db.list_collection_names():
            logger.info("Organizations collection not found, skipping optimization...")
            return

        organizations_collection = self.db["organizations"]
        org_count = organizations_collection.count_documents({})
        logger.info(f"Processing {org_count} organizations")

        operations = []
        organizations_processed = 0

        for org in organizations_collection.find():
            try:
                optimized_org = self._transform_organization_document(org)
                if optimized_org:
                    operations.append(
                        UpdateOne(
                            {"_id": org["_id"]}, {"$set": optimized_org}, upsert=False
                        )
                    )

                    if len(operations) >= 1000:
                        if not self.dry_run:
                            result = organizations_collection.bulk_write(
                                operations, ordered=False
                            )
                            organizations_processed += result.modified_count
                        else:
                            organizations_processed += len(operations)
                        operations = []

            except Exception as e:
                logger.error(f"Error processing organization {org.get('_id')}: {e}")
                self.stats["errors"] += 1

        # Process remaining operations
        if operations:
            if not self.dry_run:
                result = organizations_collection.bulk_write(operations, ordered=False)
                organizations_processed += result.modified_count
            else:
                organizations_processed += len(operations)

        self.stats["organizations_processed"] = organizations_processed
        logger.info(f"Optimized {organizations_processed} organizations")

    def _transform_organization_document(self, org: Dict) -> Optional[Dict]:
        """Transform an organization document to the optimized schema."""
        try:
            # Ensure required fields and add any missing optimized fields
            optimized = {
                "name": org.get("name", "").strip(),
                "ror_id": org.get("ror_id", "").strip() or None,
                "website_url": org.get("website_url", "").strip() or None,
                "organization_type": org.get("organization_type", "unknown"),
                "created_at": org.get("created_at") or datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
                # Additional fields that might be useful
                "location": org.get("location", ""),
                "country": org.get("country", ""),
                "member_count": org.get("member_count", 0),
                "canonical_name": org.get("canonical_name")
                or org.get("name", "").strip(),
                "name_variations": org.get("name_variations", []),
            }

            return optimized

        except Exception as e:
            logger.error(f"Error transforming organization document: {e}")
            return None

    def _validate_consolidation(self) -> Dict[str, bool]:
        """Validate the consolidation results."""
        logger.info("Validating consolidation results...")

        try:
            migration_service = DataMigrationService()
            source_collections = [
                "scientific_articles",
                "research_articles",
                "researchers_input",
                "extracted_personnel_data",
                "scientific_authors",
            ]
            target_collections = ["articles", "leads", "organizations"]

            validation_results = migration_service.validate_data_migration(
                source_collections, target_collections
            )

            # Add index validation
            for collection_name in target_collections:
                if collection_name in self.db.list_collection_names():
                    indexes = list(self.db[collection_name].list_indexes())
                    index_count = len(indexes)
                    validation_results[f"{collection_name}_has_indexes"] = (
                        index_count > 1
                    )  # More than just _id index
                    logger.info(
                        f"Collection '{collection_name}' has {index_count} indexes"
                    )

            logger.info(f"Validation results: {validation_results}")
            return validation_results

        except Exception as e:
            logger.error(f"Error during validation: {e}")
            return {"validation_failed": True}

    def _cleanup_old_collections(self):
        """Remove old, redundant collections after successful consolidation."""
        logger.info("Cleaning up old collections...")

        # Collections that should be removed after consolidation
        collections_to_remove = [
            "researchers_input",
            "scientific_articles",
            "research_articles",
            "scientific_authors",
            "extracted_personnel_data",
        ]

        for collection_name in collections_to_remove:
            try:
                if collection_name in self.db.list_collection_names():
                    self.db[collection_name].drop()
                    logger.info(f"Dropped collection '{collection_name}'")
            except Exception as e:
                logger.error(f"Error dropping collection '{collection_name}': {e}")


def main():
    """Main function to run the collection consolidation."""
    parser = argparse.ArgumentParser(
        description="MongoDB Collection Consolidation Script"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Run in dry-run mode (no actual changes)"
    )
    parser.add_argument(
        "--backup-suffix", type=str, help="Custom suffix for backup collections"
    )

    args = parser.parse_args()

    try:
        # Test MongoDB connection
        get_mongo_client().admin.command("ping")
        logger.info("Successfully connected to MongoDB")

        # Run consolidation
        consolidator = CollectionConsolidator(
            dry_run=args.dry_run, backup_suffix=args.backup_suffix
        )

        result = consolidator.run_consolidation()

        if result["success"]:
            logger.info("✅ Collection consolidation completed successfully!")
            print(f"\nConsolidation Summary:")
            print(
                f"- Articles consolidated: {result['stats']['articles_consolidated']}"
            )
            print(f"- Leads consolidated: {result['stats']['leads_consolidated']}")
            print(
                f"- Organizations processed: {result['stats']['organizations_processed']}"
            )
            print(f"- Errors: {result['stats']['errors']}")
            print(f"- Duration: {result['stats']['duration']:.2f} seconds")

            if args.dry_run:
                print("\n⚠️  This was a DRY RUN - no actual changes were made.")
                print("Run without --dry-run to apply changes.")
        else:
            logger.error("❌ Collection consolidation failed!")
            print(f"Error: {result['error']}")
            return 1

    except Exception as e:
        logger.error(f"Failed to run collection consolidation: {e}", exc_info=True)
        return 1

    return 0


if __name__ == "__main__":
    exit(main())
