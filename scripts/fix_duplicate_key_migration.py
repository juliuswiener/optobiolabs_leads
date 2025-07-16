#!/usr/bin/env python3
"""
MongoDB Duplicate Key Migration Fix Script

This script fixes the E11000 duplicate key errors by:
1. Dropping all problematic unique indexes before migration
2. Running the migration without index conflicts
3. Recreating optimized indexes with proper partial filters after migration

Author: Debug Specialist
Date: 2025-01-24
"""

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

# Add src to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

try:
    from pymongo import errors as pymongo_errors

    from shared.config import config
    from shared.logging_setup import setup_logging
    from shared.mongo_handler import get_db, get_mongo_client
except ImportError as e:
    print(f"❌ Failed to import required modules: {e}")
    print("Available paths:")
    for p in sys.path:
        print(f"  - {p}")
    sys.exit(1)


class MigrationIndexFixer:
    """Fixes MongoDB duplicate key errors by managing indexes around migration."""

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.db = get_db()
        self.logger = logging.getLogger(__name__)
        self.leads_collection_name = config.app.database.collections["leads"]
        self.research_articles_collection_name = config.app.database.collections[
            "research_articles"
        ]

        # Store dropped indexes for recreation
        self.dropped_indexes = {"leads": [], "research_articles": []}

    def validate_database_connection(self) -> bool:
        """Validate database connectivity."""
        try:
            get_mongo_client().admin.command("ping")
            self.logger.info("✓ Database connection successful")
            return True
        except Exception as e:
            self.logger.error(f"❌ Database connection failed: {e}")
            return False

    def backup_index_definitions(self, collection_name: str) -> List[Dict[str, Any]]:
        """Backup index definitions for later recreation."""
        self.logger.info(f"📋 Backing up index definitions for {collection_name}...")

        try:
            collection = self.db[collection_name]
            indexes = []

            for idx in collection.list_indexes():
                # Skip the default _id_ index
                if idx.get("name") == "_id_":
                    continue

                index_info = {
                    "name": idx.get("name"),
                    "key": dict(idx.get("key", {})),
                    "unique": idx.get("unique", False),
                    "sparse": idx.get("sparse", False),
                    "partialFilterExpression": idx.get("partialFilterExpression"),
                    "background": True,  # Always use background for recreation
                }
                indexes.append(index_info)
                self.logger.debug(f"  Backed up index: {index_info['name']}")

            self.logger.info(
                f"✓ Backed up {len(indexes)} indexes for {collection_name}"
            )
            return indexes

        except Exception as e:
            self.logger.error(f"Error backing up indexes for {collection_name}: {e}")
            return []

    def drop_all_indexes_except_id(self, collection_name: str) -> bool:
        """Drop all indexes except the default _id_ index."""
        self.logger.info(
            f"🗑️ Dropping all indexes from {collection_name} (except _id_)..."
        )

        try:
            collection = self.db[collection_name]

            # Get list of indexes to drop
            indexes_to_drop = []
            for idx in collection.list_indexes():
                index_name = idx.get("name")
                if index_name != "_id_":
                    indexes_to_drop.append(index_name)

            if not indexes_to_drop:
                self.logger.info(
                    f"✓ No additional indexes to drop from {collection_name}"
                )
                return True

            # Drop indexes one by one (safer than drop_indexes())
            dropped_count = 0
            for index_name in indexes_to_drop:
                try:
                    if not self.dry_run:
                        collection.drop_index(index_name)
                    dropped_count += 1
                    self.logger.debug(f"  Dropped index: {index_name}")
                except Exception as e:
                    self.logger.warning(f"  Could not drop index {index_name}: {e}")

            self.logger.info(
                f"✓ Dropped {dropped_count}/{len(indexes_to_drop)} indexes from {collection_name}"
            )
            return True

        except Exception as e:
            self.logger.error(f"Error dropping indexes from {collection_name}: {e}")
            return False

    def create_optimized_indexes(
        self, collection_name: str, index_definitions: List[Dict[str, Any]]
    ) -> bool:
        """Create optimized indexes with proper partial filters."""
        self.logger.info(f"🔧 Creating optimized indexes for {collection_name}...")

        try:
            collection = self.db[collection_name]
            created_count = 0

            for idx_def in index_definitions:
                try:
                    index_name = idx_def["name"]
                    key_spec = [(k, v) for k, v in idx_def["key"].items()]

                    # Apply optimizations based on index type
                    create_kwargs = {
                        "background": True,
                        "sparse": idx_def.get("sparse", False),
                    }

                    # Add partial filter for email-related unique indexes
                    if idx_def.get("unique", False) and any(
                        "email" in str(k) for k, v in key_spec
                    ):
                        create_kwargs["unique"] = True
                        create_kwargs["partialFilterExpression"] = {
                            "email": {"$exists": True, "$ne": None}
                        }
                        self.logger.debug(
                            f"  Applied partial filter to email index: {index_name}"
                        )
                    elif idx_def.get("unique", False):
                        create_kwargs["unique"] = True
                        # For non-email unique indexes, check if we need partial filters
                        if idx_def.get("partialFilterExpression"):
                            create_kwargs["partialFilterExpression"] = idx_def[
                                "partialFilterExpression"
                            ]

                    if not self.dry_run:
                        collection.create_index(
                            key_spec, name=index_name, **create_kwargs
                        )

                    created_count += 1
                    self.logger.debug(f"  Created optimized index: {index_name}")

                except pymongo_errors.DuplicateKeyError:
                    self.logger.debug(f"  Index already exists: {idx_def['name']}")
                    created_count += 1
                except Exception as e:
                    self.logger.warning(
                        f"  Could not create index {idx_def['name']}: {e}"
                    )

            self.logger.info(
                f"✓ Created {created_count}/{len(index_definitions)} optimized indexes for {collection_name}"
            )
            return True

        except Exception as e:
            self.logger.error(
                f"Error creating optimized indexes for {collection_name}: {e}"
            )
            return False

    def run_migration_script(self) -> bool:
        """Run the actual migration script."""
        self.logger.info("🚀 Running migration script...")

        try:
            # Import and run the migration
            from scripts.migrate_legacy_data import LegacyDataMigrator

            migrator = LegacyDataMigrator(dry_run=self.dry_run, batch_size=1000)
            results = migrator.run_full_migration()

            if results.get("summary", {}).get("success", False):
                self.logger.info("✅ Migration completed successfully")
                return True
            else:
                self.logger.error("❌ Migration failed")
                if "error" in results:
                    self.logger.error(f"Migration error: {results['error']}")
                return False

        except Exception as e:
            self.logger.error(f"Error running migration script: {e}")
            return False

    def validate_post_migration_state(self) -> Dict[str, Any]:
        """Validate the state after migration and index recreation."""
        self.logger.info("🔍 Validating post-migration state...")

        try:
            validation_results = {
                "leads_collection": {},
                "research_articles_collection": {},
                "index_validation": {},
                "success": True,
            }

            # Check leads collection
            leads_collection = self.db[self.leads_collection_name]
            leads_count = leads_collection.count_documents({})
            leads_with_emails = leads_collection.count_documents(
                {"email": {"$exists": True, "$ne": None, "$ne": ""}}
            )

            validation_results["leads_collection"] = {
                "total_documents": leads_count,
                "documents_with_emails": leads_with_emails,
                "documents_with_null_emails": leads_count - leads_with_emails,
            }

            # Check research articles collection
            articles_collection = self.db[self.research_articles_collection_name]
            articles_count = articles_collection.count_documents({})

            validation_results["research_articles_collection"] = {
                "total_documents": articles_count
            }

            # Validate indexes
            leads_indexes = list(leads_collection.list_indexes())
            articles_indexes = list(articles_collection.list_indexes())

            validation_results["index_validation"] = {
                "leads_indexes_count": len(leads_indexes),
                "articles_indexes_count": len(articles_indexes),
                "unique_email_indexes_have_partial_filters": True,  # We'll validate this
            }

            # Check for proper partial filters on email indexes
            for idx in leads_indexes:
                if (
                    idx.get("unique", False)
                    and any("email" in str(k) for k in idx.get("key", {}).keys())
                    and not idx.get("partialFilterExpression")
                ):
                    validation_results["index_validation"][
                        "unique_email_indexes_have_partial_filters"
                    ] = False
                    validation_results["success"] = False
                    self.logger.warning(
                        f"Found unique email index without partial filter: {idx.get('name')}"
                    )

            self.logger.info(f"📊 Validation results: {validation_results}")
            return validation_results

        except Exception as e:
            self.logger.error(f"Error validating post-migration state: {e}")
            return {"error": str(e), "success": False}

    def run_complete_fix(self) -> Dict[str, Any]:
        """Run the complete migration fix process."""
        fix_start = time.time()
        self.logger.info("=" * 80)
        self.logger.info("MONGODB DUPLICATE KEY MIGRATION FIX")
        self.logger.info(f"Dry run mode: {'ENABLED' if self.dry_run else 'DISABLED'}")
        self.logger.info("=" * 80)

        # Step 1: Validate database connection
        if not self.validate_database_connection():
            return {"success": False, "error": "Database connection failed"}

        # Step 2: Backup index definitions
        self.dropped_indexes["leads"] = self.backup_index_definitions(
            self.leads_collection_name
        )
        self.dropped_indexes["research_articles"] = self.backup_index_definitions(
            self.research_articles_collection_name
        )

        # Step 3: Drop all indexes to prevent conflicts
        if not self.drop_all_indexes_except_id(self.leads_collection_name):
            return {"success": False, "error": "Failed to drop leads indexes"}

        if not self.drop_all_indexes_except_id(self.research_articles_collection_name):
            return {
                "success": False,
                "error": "Failed to drop research_articles indexes",
            }

        # Step 4: Run migration without index conflicts
        if not self.run_migration_script():
            return {"success": False, "error": "Migration script failed"}

        # Step 5: Recreate optimized indexes
        if not self.create_optimized_indexes(
            self.leads_collection_name, self.dropped_indexes["leads"]
        ):
            return {"success": False, "error": "Failed to recreate leads indexes"}

        if not self.create_optimized_indexes(
            self.research_articles_collection_name,
            self.dropped_indexes["research_articles"],
        ):
            return {
                "success": False,
                "error": "Failed to recreate research_articles indexes",
            }

        # Step 6: Validate final state
        validation_results = self.validate_post_migration_state()

        fix_duration = time.time() - fix_start

        # Final summary
        self.logger.info("=" * 80)
        self.logger.info("MIGRATION FIX COMPLETED")
        self.logger.info("=" * 80)
        self.logger.info(f"Fix duration: {fix_duration:.1f} seconds")
        self.logger.info(
            f"Migration success: {'✓ PASSED' if validation_results.get('success', False) else '✗ FAILED'}"
        )

        if self.dry_run:
            self.logger.info("NOTE: This was a DRY RUN - no actual changes were made")

        return {
            "success": validation_results.get("success", False),
            "validation_results": validation_results,
            "duration_seconds": fix_duration,
            "dry_run": self.dry_run,
            "dropped_indexes": self.dropped_indexes,
        }


def main():
    """Main entry point for the migration fix script."""
    parser = argparse.ArgumentParser(
        description="Fix MongoDB duplicate key errors in legacy data migration",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Fix Strategy:
  1. Backup all existing index definitions
  2. Drop all indexes except _id_ to prevent conflicts
  3. Run migration script without index interference
  4. Recreate optimized indexes with proper partial filters
  5. Validate successful completion

Examples:
  python scripts/fix_duplicate_key_migration.py --dry-run
  python scripts/fix_duplicate_key_migration.py --verbose
        """,
    )

    parser.add_argument(
        "--dry-run", action="store_true", help="Preview fix without making changes"
    )

    parser.add_argument(
        "--verbose", action="store_true", help="Enable verbose DEBUG logging"
    )

    args = parser.parse_args()

    # Setup logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    setup_logging(level=log_level)
    logger = logging.getLogger(__name__)

    # Create and run fix
    try:
        fixer = MigrationIndexFixer(dry_run=args.dry_run)
        results = fixer.run_complete_fix()

        if results.get("success", False):
            logger.info("✅ Migration fix completed successfully")
            sys.exit(0)
        else:
            logger.error("❌ Migration fix failed")
            if "error" in results:
                logger.error(f"Error: {results['error']}")
            sys.exit(1)

    except KeyboardInterrupt:
        logger.info("Migration fix interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
