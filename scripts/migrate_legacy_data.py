#!/usr/bin/env python3
"""
Legacy Data Migration Script for OptoBioLabs Leads Generation Pipeline

This script performs a comprehensive, one-time migration of all documents from
legacy collections to the modern data model. It includes robust deduplication
logic, progress reporting, and integrity validation.

Legacy Collections -> Modern Collections:
- researchers_input -> leads
- scientific_articles -> research_articles
- scientific_authors -> leads
- extracted_personnel_data_v4 -> leads

Usage:
    python scripts/migrate_legacy_data.py [--dry-run] [--batch-size N] [--verbose]

Author: OptoBioLabs Pipeline Refactoring
Date: 2025-01-24
"""

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Add src to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

try:
    from bson import ObjectId
    from pymongo import errors as pymongo_errors
    from pymongo.collection import Collection

    from shared.config import config
    from shared.logging_setup import setup_logging
    from shared.mongo_handler import get_db, get_mongo_client
except ImportError as e:
    print(f"❌ Failed to import required modules: {e}")
    print(
        "Please ensure all dependencies are installed and the project structure is correct."
    )
    sys.exit(1)


class LegacyDataMigrator:
    """
    Comprehensive data migrator that handles the transition from legacy
    collections to the modern data model with deduplication and integrity checks.
    """

    def __init__(self, dry_run: bool = False, batch_size: int = 1000):
        """
        Initialize the migrator with configuration and database connections.

        Args:
            dry_run: If True, only analyze data without making changes
            batch_size: Number of documents to process in each batch
        """
        self.dry_run = dry_run
        self.batch_size = batch_size
        self.db = get_db()
        self.logger = logging.getLogger(__name__)

        # Migration statistics
        self.stats = {
            "researchers_input_to_leads": {
                "processed": 0,
                "migrated": 0,
                "skipped": 0,
                "overwritten": 0,
                "errors": 0,
            },
            "scientific_articles_to_research_articles": {
                "processed": 0,
                "migrated": 0,
                "skipped": 0,
                "overwritten": 0,
                "errors": 0,
            },
            "scientific_authors_to_leads": {
                "processed": 0,
                "migrated": 0,
                "skipped": 0,
                "overwritten": 0,
                "errors": 0,
            },
            "extracted_personnel_to_leads": {
                "processed": 0,
                "migrated": 0,
                "skipped": 0,
                "overwritten": 0,
                "errors": 0,
            },
        }

        # Legacy collection names (actual database collection names)
        self.legacy_collections = {
            "researchers_input": "researchers_input",
            "scientific_articles": "scientific_articles",
            "scientific_authors": "scientific_authors",
            "extracted_personnel": "extracted_personnel_data_v4",
        }

        # Modern collection names from config
        self.modern_collections = {
            "leads": config.app.database.collections["leads"],
            "research_articles": config.app.database.collections["research_articles"],
            "organizations": config.app.database.collections["organizations"],
        }

        self.logger.info(
            f"Initialized migrator - Dry run: {dry_run}, Batch size: {batch_size}"
        )

    def validate_prerequisites(self) -> bool:
        """
        Validate that all necessary collections exist and the database is accessible.

        Returns:
            bool: True if all prerequisites are met
        """
        self.logger.info("Validating migration prerequisites...")

        try:
            # Test database connection
            get_mongo_client().admin.command("ping")
            self.logger.info("✓ Database connection successful")

            # Check legacy collections existence and document counts
            legacy_counts = {}
            for logical_name, collection_name in self.legacy_collections.items():
                try:
                    count = self.db[collection_name].count_documents({})
                    legacy_counts[logical_name] = count
                    self.logger.info(
                        f"✓ Legacy collection '{collection_name}': {count:,} documents"
                    )
                except Exception as e:
                    self.logger.warning(
                        f"! Legacy collection '{collection_name}' not found or inaccessible: {e}"
                    )
                    legacy_counts[logical_name] = 0

            # Check/create modern collections
            for logical_name, collection_name in self.modern_collections.items():
                try:
                    count = self.db[collection_name].count_documents({})
                    self.logger.info(
                        f"✓ Modern collection '{collection_name}': {count:,} documents"
                    )
                except Exception as e:
                    self.logger.info(
                        f"+ Modern collection '{collection_name}' will be created during migration"
                    )

            # Log migration scope
            total_legacy_docs = sum(legacy_counts.values())
            self.logger.info(
                f"Migration scope: {total_legacy_docs:,} total legacy documents"
            )

            if total_legacy_docs == 0:
                self.logger.warning("No legacy documents found to migrate")
                return False

            return True

        except Exception as e:
            self.logger.error(f"Prerequisites validation failed: {e}")
            return False

    def create_modern_collection_indexes(self) -> bool:
        """
        Create optimized indexes for modern collections to support deduplication and queries.

        Returns:
            bool: True if indexes were created successfully
        """
        self.logger.info("Creating indexes for modern collections...")

        try:
            # Leads collection indexes
            leads_collection = self.db[self.modern_collections["leads"]]

            # Primary deduplication indexes - create each one explicitly
            try:
                leads_collection.create_index(
                    [("linkedin_url", 1)], unique=True, sparse=True
                )
                self.logger.debug("✓ Created leads index: linkedin_url")
            except pymongo_errors.DuplicateKeyError:
                self.logger.debug("- Index already exists: linkedin_url")
            except Exception as e:
                self.logger.warning(f"! Could not create leads linkedin_url index: {e}")

            try:
                leads_collection.create_index(
                    [("email", 1), ("name", 1)],
                    unique=True,
                    partialFilterExpression={"email": {"$exists": True, "$ne": None}},
                )
                self.logger.debug("✓ Created leads index: email+name")
            except pymongo_errors.DuplicateKeyError:
                self.logger.debug("- Index already exists: email+name")
            except Exception as e:
                self.logger.warning(f"! Could not create leads email+name index: {e}")

            try:
                leads_collection.create_index([("name", 1)], sparse=True)
                self.logger.debug("✓ Created leads index: name")
            except Exception as e:
                self.logger.warning(f"! Could not create leads name index: {e}")

            try:
                leads_collection.create_index([("migrated_from", 1)], sparse=True)
                self.logger.debug("✓ Created leads index: migrated_from")
            except Exception as e:
                self.logger.warning(
                    f"! Could not create leads migrated_from index: {e}"
                )

            try:
                leads_collection.create_index(
                    [("original_id", 1), ("migrated_from", 1)], sparse=True
                )
                self.logger.debug("✓ Created leads index: original_id+migrated_from")
            except Exception as e:
                self.logger.warning(
                    f"! Could not create leads original_id+migrated_from index: {e}"
                )

            # Research articles collection indexes
            articles_collection = self.db[self.modern_collections["research_articles"]]

            try:
                articles_collection.create_index(
                    [("doi", 1)],
                    unique=True,
                    partialFilterExpression={"doi": {"$exists": True, "$ne": None}},
                )
                self.logger.debug("✓ Created research_articles index: doi")
            except pymongo_errors.DuplicateKeyError:
                self.logger.debug("- Index already exists: doi")
            except Exception as e:
                self.logger.warning(
                    f"! Could not create research_articles doi index: {e}"
                )

            try:
                articles_collection.create_index([("migrated_from", 1)], sparse=True)
                self.logger.debug("✓ Created research_articles index: migrated_from")
            except Exception as e:
                self.logger.warning(
                    f"! Could not create research_articles migrated_from index: {e}"
                )

            try:
                articles_collection.create_index(
                    [("original_id", 1), ("migrated_from", 1)], sparse=True
                )
                self.logger.debug(
                    "✓ Created research_articles index: original_id+migrated_from"
                )
            except Exception as e:
                self.logger.warning(
                    f"! Could not create research_articles original_id+migrated_from index: {e}"
                )

            self.logger.info("✓ Modern collection indexes created successfully")
            return True

        except Exception as e:
            self.logger.error(f"Failed to create modern collection indexes: {e}")
            return False

    def find_existing_lead(self, lead_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Find existing lead using deduplication logic: LinkedIn URL > email+name > name only.

        Args:
            lead_data: Lead document data to check for duplicates

        Returns:
            Existing lead document if found, None otherwise
        """
        leads_collection = self.db[self.modern_collections["leads"]]

        # Priority 1: LinkedIn URL (most reliable)
        linkedin_url = lead_data.get("linkedin_url")
        if linkedin_url and linkedin_url.strip():
            existing = leads_collection.find_one({"linkedin_url": linkedin_url.strip()})
            if existing:
                return existing

        # Priority 2: Email + Name combination
        email = lead_data.get("email")
        name = lead_data.get("name")
        if email and email.strip() and name and name.strip():
            existing = leads_collection.find_one(
                {"email": email.strip(), "name": name.strip()}
            )
            if existing:
                return existing

        # Priority 3: Name only (least reliable, higher chance of false positives)
        if name and name.strip():
            existing = leads_collection.find_one({"name": name.strip()})
            if existing:
                return existing

        return None

    def find_existing_article(
        self, article_data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Find existing research article using DOI for deduplication.

        Args:
            article_data: Article document data to check for duplicates

        Returns:
            Existing article document if found, None otherwise
        """
        articles_collection = self.db[self.modern_collections["research_articles"]]

        doi = article_data.get("doi")
        if doi and doi.strip():
            existing = articles_collection.find_one({"doi": doi.strip()})
            if existing:
                return existing

        return None

    def migrate_researchers_input_to_leads(self) -> Dict[str, int]:
        """
        Migrate documents from researchers_input collection to leads collection.

        Returns:
            Migration statistics dictionary
        """
        self.logger.info("Starting migration: researchers_input -> leads")

        source_collection = self.db[self.legacy_collections["researchers_input"]]
        target_collection = self.db[self.modern_collections["leads"]]
        stats = self.stats["researchers_input_to_leads"]

        try:
            total_docs = source_collection.count_documents({})
            self.logger.info(
                f"Found {total_docs:,} documents in researchers_input collection"
            )

            if total_docs == 0:
                return stats

            processed_count = 0
            for batch_start in range(0, total_docs, self.batch_size):
                batch_docs = list(
                    source_collection.find({}).skip(batch_start).limit(self.batch_size)
                )

                for doc in batch_docs:
                    processed_count += 1
                    stats["processed"] += 1

                    try:
                        # Transform document for leads collection
                        lead_doc = {
                            "name": doc.get("name"),
                            "email": doc.get("email"),
                            "affiliation": doc.get("affiliation"),
                            "research_fields": doc.get("research_fields", []),
                            "pipeline_status": doc.get("pipeline_status"),
                            "last_processed_at": doc.get("last_processed_at"),
                            "linkedin_url": doc.get("linkedin_url"),
                            # Migration metadata
                            "migrated_from": "researchers_input",
                            "migrated_at": time.time(),
                            "original_id": str(doc.get("_id")),
                        }

                        # Remove None values to keep documents clean
                        lead_doc = {k: v for k, v in lead_doc.items() if v is not None}

                        # Check for existing lead
                        existing_lead = self.find_existing_lead(doc)

                        if existing_lead:
                            if not self.dry_run:
                                target_collection.replace_one(
                                    {"_id": existing_lead["_id"]}, lead_doc
                                )
                            stats["overwritten"] += 1
                            self.logger.debug(
                                f"Overwriting duplicate researcher: {doc.get('name', 'unnamed')} (ID: {doc.get('_id')})"
                            )
                        else:
                            if not self.dry_run:
                                target_collection.insert_one(lead_doc)
                            stats["migrated"] += 1
                            self.logger.debug(
                                f"Migrated researcher: {doc.get('name', 'unnamed')} (ID: {doc.get('_id')})"
                            )

                    except Exception as e:
                        stats["errors"] += 1
                        self.logger.error(
                            f"Error migrating researcher {doc.get('_id')}: {e}"
                        )

                # Progress reporting
                progress = (processed_count / total_docs) * 100
                self.logger.info(
                    f"Progress: {processed_count:,}/{total_docs:,} ({progress:.1f}%) - "
                    f"Migrated: {stats['migrated']:,}, Overwritten: {stats['overwritten']:,}, Errors: {stats['errors']:,}"
                )

            self.logger.info(
                f"Completed migration: researchers_input -> leads. Stats: {stats}"
            )
            return stats

        except Exception as e:
            self.logger.error(f"Critical error during researchers_input migration: {e}")
            stats["errors"] += 1
            return stats

    def migrate_scientific_articles_to_research_articles(self) -> Dict[str, int]:
        """
        Migrate documents from scientific_articles collection to research_articles collection.

        Returns:
            Migration statistics dictionary
        """
        self.logger.info("Starting migration: scientific_articles -> research_articles")

        source_collection = self.db[self.legacy_collections["scientific_articles"]]
        target_collection = self.db[self.modern_collections["research_articles"]]
        stats = self.stats["scientific_articles_to_research_articles"]

        try:
            total_docs = source_collection.count_documents({})
            self.logger.info(
                f"Found {total_docs:,} documents in scientific_articles collection"
            )

            if total_docs == 0:
                return stats

            processed_count = 0
            for batch_start in range(0, total_docs, self.batch_size):
                batch_docs = list(
                    source_collection.find({}).skip(batch_start).limit(self.batch_size)
                )

                for doc in batch_docs:
                    processed_count += 1
                    stats["processed"] += 1

                    try:
                        # Transform document for research_articles collection
                        article_doc = {
                            "doi": doc.get("doi"),
                            "title": doc.get("title"),
                            "abstract": doc.get("abstract"),
                            "authors": doc.get("authors", []),
                            "publication_date": doc.get("publication_date"),
                            "journal": doc.get("journal"),
                            "keywords": doc.get("keywords", []),
                            "url": doc.get("url"),
                            "source": doc.get("source"),
                            # Migration metadata
                            "migrated_from": "scientific_articles",
                            "migrated_at": time.time(),
                            "original_id": str(doc.get("_id")),
                        }

                        # Remove None values
                        article_doc = {
                            k: v for k, v in article_doc.items() if v is not None
                        }

                        # Check for existing article
                        existing_article = self.find_existing_article(doc)

                        if existing_article:
                            if not self.dry_run:
                                target_collection.replace_one(
                                    {"_id": existing_article["_id"]}, article_doc
                                )
                            stats["overwritten"] += 1
                            self.logger.debug(
                                f"Overwriting duplicate article: {doc.get('doi', 'no DOI')} (ID: {doc.get('_id')})"
                            )
                        else:
                            if not self.dry_run:
                                target_collection.insert_one(article_doc)
                            stats["migrated"] += 1
                            self.logger.debug(
                                f"Migrated article: {doc.get('title', 'untitled')[:50]}... (ID: {doc.get('_id')})"
                            )

                    except Exception as e:
                        stats["errors"] += 1
                        self.logger.error(
                            f"Error migrating article {doc.get('_id')}: {e}"
                        )

                # Progress reporting
                progress = (processed_count / total_docs) * 100
                self.logger.info(
                    f"Progress: {processed_count:,}/{total_docs:,} ({progress:.1f}%) - "
                    f"Migrated: {stats['migrated']:,}, Overwritten: {stats['overwritten']:,}, Errors: {stats['errors']:,}"
                )

            self.logger.info(
                f"Completed migration: scientific_articles -> research_articles. Stats: {stats}"
            )
            return stats

        except Exception as e:
            self.logger.error(
                f"Critical error during scientific_articles migration: {e}"
            )
            stats["errors"] += 1
            return stats

    def migrate_scientific_authors_to_leads(self) -> Dict[str, int]:
        """
        Migrate documents from scientific_authors collection to leads collection.

        Returns:
            Migration statistics dictionary
        """
        self.logger.info("Starting migration: scientific_authors -> leads")

        source_collection = self.db[self.legacy_collections["scientific_authors"]]
        target_collection = self.db[self.modern_collections["leads"]]
        stats = self.stats["scientific_authors_to_leads"]

        try:
            total_docs = source_collection.count_documents({})
            self.logger.info(
                f"Found {total_docs:,} documents in scientific_authors collection"
            )

            if total_docs == 0:
                return stats

            processed_count = 0
            for batch_start in range(0, total_docs, self.batch_size):
                batch_docs = list(
                    source_collection.find({}).skip(batch_start).limit(self.batch_size)
                )

                for doc in batch_docs:
                    processed_count += 1
                    stats["processed"] += 1

                    try:
                        # Transform document for leads collection
                        lead_doc = {
                            "name": doc.get("name"),
                            "email": doc.get("email"),
                            "affiliation": doc.get("affiliation"),
                            "linkedin_url": doc.get("linkedin_url"),
                            "source_article_doi": doc.get("article_doi"),
                            "research_fields": doc.get("research_fields", []),
                            # Migration metadata
                            "migrated_from": "scientific_authors",
                            "migrated_at": time.time(),
                            "original_id": str(doc.get("_id")),
                        }

                        # Remove None values
                        lead_doc = {k: v for k, v in lead_doc.items() if v is not None}

                        # Check for existing lead
                        existing_lead = self.find_existing_lead(doc)

                        if existing_lead:
                            if not self.dry_run:
                                target_collection.replace_one(
                                    {"_id": existing_lead["_id"]}, lead_doc
                                )
                            stats["overwritten"] += 1
                            self.logger.debug(
                                f"Overwriting duplicate author: {doc.get('name', 'unnamed')} (ID: {doc.get('_id')})"
                            )
                        else:
                            if not self.dry_run:
                                target_collection.insert_one(lead_doc)
                            stats["migrated"] += 1
                            self.logger.debug(
                                f"Migrated author: {doc.get('name', 'unnamed')} (ID: {doc.get('_id')})"
                            )

                    except Exception as e:
                        stats["errors"] += 1
                        self.logger.error(
                            f"Error migrating author {doc.get('_id')}: {e}"
                        )

                # Progress reporting
                progress = (processed_count / total_docs) * 100
                self.logger.info(
                    f"Progress: {processed_count:,}/{total_docs:,} ({progress:.1f}%) - "
                    f"Migrated: {stats['migrated']:,}, Overwritten: {stats['overwritten']:,}, Errors: {stats['errors']:,}"
                )

            self.logger.info(
                f"Completed migration: scientific_authors -> leads. Stats: {stats}"
            )
            return stats

        except Exception as e:
            self.logger.error(
                f"Critical error during scientific_authors migration: {e}"
            )
            stats["errors"] += 1
            return stats

    def migrate_extracted_personnel_to_leads(self) -> Dict[str, int]:
        """
        Migrate documents from extracted_personnel_data_v4 collection to leads collection.

        Returns:
            Migration statistics dictionary
        """
        self.logger.info("Starting migration: extracted_personnel_data_v4 -> leads")

        source_collection = self.db[self.legacy_collections["extracted_personnel"]]
        target_collection = self.db[self.modern_collections["leads"]]
        stats = self.stats["extracted_personnel_to_leads"]

        try:
            total_docs = source_collection.count_documents({})
            self.logger.info(
                f"Found {total_docs:,} documents in extracted_personnel_data_v4 collection"
            )

            if total_docs == 0:
                return stats

            processed_count = 0
            for batch_start in range(0, total_docs, self.batch_size):
                batch_docs = list(
                    source_collection.find({}).skip(batch_start).limit(self.batch_size)
                )

                for doc in batch_docs:
                    processed_count += 1
                    stats["processed"] += 1

                    try:
                        # Transform document for leads collection
                        lead_doc = {
                            "name": doc.get("name"),
                            "email": doc.get("email"),
                            "role": doc.get("role"),
                            "linkedin_url": doc.get("linkedin_url"),
                            "extracted_from_url": doc.get("source_lab_url"),
                            "extracted_research_fields": doc.get("research_fields", []),
                            "source_candidate_id": doc.get("source_candidate_id"),
                            "extracted_at": doc.get("extracted_at"),
                            # Migration metadata
                            "migrated_from": "extracted_personnel_data_v4",
                            "migrated_at": time.time(),
                            "original_id": str(doc.get("_id")),
                        }

                        # Remove None values
                        lead_doc = {k: v for k, v in lead_doc.items() if v is not None}

                        # Check for existing lead
                        existing_lead = self.find_existing_lead(doc)

                        if existing_lead:
                            if not self.dry_run:
                                target_collection.replace_one(
                                    {"_id": existing_lead["_id"]}, lead_doc
                                )
                            stats["overwritten"] += 1
                            self.logger.debug(
                                f"Overwriting duplicate personnel: {doc.get('name', 'unnamed')} (ID: {doc.get('_id')})"
                            )
                        else:
                            if not self.dry_run:
                                target_collection.insert_one(lead_doc)
                            stats["migrated"] += 1
                            self.logger.debug(
                                f"Migrated personnel: {doc.get('name', 'unnamed')} (ID: {doc.get('_id')})"
                            )

                    except Exception as e:
                        stats["errors"] += 1
                        self.logger.error(
                            f"Error migrating personnel {doc.get('_id')}: {e}"
                        )

                # Progress reporting
                progress = (processed_count / total_docs) * 100
                self.logger.info(
                    f"Progress: {processed_count:,}/{total_docs:,} ({progress:.1f}%) - "
                    f"Migrated: {stats['migrated']:,}, Overwritten: {stats['overwritten']:,}, Errors: {stats['errors']:,}"
                )

            self.logger.info(
                f"Completed migration: extracted_personnel_data_v4 -> leads. Stats: {stats}"
            )
            return stats

        except Exception as e:
            self.logger.error(
                f"Critical error during extracted_personnel migration: {e}"
            )
            stats["errors"] += 1
            return stats

    def validate_migration_integrity(self) -> Dict[str, Any]:
        """
        Validate the integrity of the migration by checking data consistency and completeness.

        Returns:
            Validation results dictionary
        """
        self.logger.info("Validating migration integrity...")

        validation_results = {
            "leads_validation": {},
            "research_articles_validation": {},
            "overall_success": True,
            "timestamp": datetime.now().isoformat(),
        }

        try:
            # Validate leads migration
            leads_collection = self.db[self.modern_collections["leads"]]

            total_leads = leads_collection.count_documents({})
            migrated_from_researchers = leads_collection.count_documents(
                {"migrated_from": "researchers_input"}
            )
            migrated_from_authors = leads_collection.count_documents(
                {"migrated_from": "scientific_authors"}
            )
            migrated_from_personnel = leads_collection.count_documents(
                {"migrated_from": "extracted_personnel_data_v4"}
            )

            validation_results["leads_validation"] = {
                "total_leads": total_leads,
                "from_researchers_input": migrated_from_researchers,
                "from_scientific_authors": migrated_from_authors,
                "from_extracted_personnel": migrated_from_personnel,
                "total_migrated": migrated_from_researchers
                + migrated_from_authors
                + migrated_from_personnel,
            }

            # Validate research articles migration
            articles_collection = self.db[self.modern_collections["research_articles"]]

            total_articles = articles_collection.count_documents({})
            migrated_articles = articles_collection.count_documents(
                {"migrated_from": "scientific_articles"}
            )

            validation_results["research_articles_validation"] = {
                "total_research_articles": total_articles,
                "from_scientific_articles": migrated_articles,
            }

            # Check for any critical validation failures
            total_expected_migrations = sum(
                [
                    self.stats["researchers_input_to_leads"]["migrated"],
                    self.stats["scientific_authors_to_leads"]["migrated"],
                    self.stats["extracted_personnel_to_leads"]["migrated"],
                    self.stats["scientific_articles_to_research_articles"]["migrated"],
                ]
            )

            total_actual_migrations = (
                migrated_from_researchers
                + migrated_from_authors
                + migrated_from_personnel
                + migrated_articles
            )

            if total_actual_migrations < total_expected_migrations:
                validation_results["overall_success"] = False
                self.logger.error(
                    f"Migration integrity check failed: Expected {total_expected_migrations}, Found {total_actual_migrations}"
                )

            self.logger.info(
                f"Migration integrity validation completed: {validation_results}"
            )
            return validation_results

        except Exception as e:
            self.logger.error(f"Migration integrity validation failed: {e}")
            validation_results["overall_success"] = False
            validation_results["error"] = str(e)
            return validation_results

    def run_full_migration(self) -> Dict[str, Any]:
        """
        Execute the complete legacy data migration process.

        Returns:
            Complete migration results including statistics and validation
        """
        migration_start = time.time()
        self.logger.info("=" * 70)
        self.logger.info("STARTING COMPREHENSIVE LEGACY DATA MIGRATION")
        self.logger.info(f"Dry run mode: {'ENABLED' if self.dry_run else 'DISABLED'}")
        self.logger.info("=" * 70)

        # Step 1: Validate prerequisites
        if not self.validate_prerequisites():
            return {"success": False, "error": "Prerequisites validation failed"}

        # Step 2: Create modern collection indexes
        if not self.create_modern_collection_indexes():
            return {
                "success": False,
                "error": "Failed to create modern collection indexes",
            }

        # Step 3: Execute all migrations
        migration_results = {}

        try:
            migration_results[
                "researchers_input_to_leads"
            ] = self.migrate_researchers_input_to_leads()
            migration_results[
                "scientific_articles_to_research_articles"
            ] = self.migrate_scientific_articles_to_research_articles()
            migration_results[
                "scientific_authors_to_leads"
            ] = self.migrate_scientific_authors_to_leads()
            migration_results[
                "extracted_personnel_to_leads"
            ] = self.migrate_extracted_personnel_to_leads()

            # Step 4: Validate migration integrity
            validation_results = self.validate_migration_integrity()
            migration_results["validation"] = validation_results

            # Calculate summary statistics
            total_processed = sum(stats["processed"] for stats in self.stats.values())
            total_migrated = sum(stats["migrated"] for stats in self.stats.values())
            total_overwritten = sum(
                stats["overwritten"] for stats in self.stats.values()
            )
            total_errors = sum(stats["errors"] for stats in self.stats.values())

            migration_duration = time.time() - migration_start

            # Final summary
            self.logger.info("=" * 70)
            self.logger.info("LEGACY DATA MIGRATION COMPLETED")
            self.logger.info("=" * 70)
            self.logger.info(f"Total documents processed: {total_processed:,}")
            self.logger.info(f"Total documents migrated: {total_migrated:,}")
            self.logger.info(f"Total documents overwritten: {total_overwritten:,}")
            self.logger.info(f"Total errors: {total_errors:,}")
            self.logger.info(f"Migration duration: {migration_duration:.1f} seconds")
            self.logger.info(
                f"Migration integrity: {'✓ PASSED' if validation_results['overall_success'] else '✗ FAILED'}"
            )

            if self.dry_run:
                self.logger.info(
                    "NOTE: This was a DRY RUN - no actual data was migrated"
                )

            migration_results["summary"] = {
                "total_processed": total_processed,
                "total_migrated": total_migrated,
                "total_overwritten": total_overwritten,
                "total_errors": total_errors,
                "duration_seconds": migration_duration,
                "success": validation_results["overall_success"] and total_errors == 0,
                "dry_run": self.dry_run,
            }

            return migration_results

        except Exception as e:
            self.logger.error(f"Critical error during migration execution: {e}")
            return {
                "success": False,
                "error": str(e),
                "partial_results": migration_results,
            }


def main():
    """Main entry point for the legacy data migration script."""
    parser = argparse.ArgumentParser(
        description="Migrate legacy OptoBioLabs data to modern collections",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Migration Details:
  researchers_input -> leads
  scientific_articles -> research_articles
  scientific_authors -> leads
  extracted_personnel_data_v4 -> leads

Examples:
  python scripts/migrate_legacy_data.py --dry-run
  python scripts/migrate_legacy_data.py --batch-size 500 --verbose
  python scripts/migrate_legacy_data.py --dry-run --verbose
        """,
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Analyze migration without making changes",
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=1000,
        help="Number of documents to process per batch (default: 1000)",
    )

    parser.add_argument(
        "--verbose", action="store_true", help="Enable verbose DEBUG logging"
    )

    args = parser.parse_args()

    # Setup logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    setup_logging(level=log_level)
    logger = logging.getLogger(__name__)

    # Create and run migrator
    try:
        migrator = LegacyDataMigrator(dry_run=args.dry_run, batch_size=args.batch_size)

        results = migrator.run_full_migration()

        if results.get("success", False):
            logger.info("✅ Migration completed successfully")
            sys.exit(0)
        else:
            logger.error("❌ Migration failed")
            if "error" in results:
                logger.error(f"Error: {results['error']}")
            sys.exit(1)

    except KeyboardInterrupt:
        logger.info("Migration interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
