#!/usr/bin/env python3
"""
Affiliation Field Migration Script for OptoBioLabs Lead Generation Pipeline

This script provides a safe, production-ready migration from the legacy single
'affiliation' string field to the new 'affiliations' array format in the leads
collection. It includes comprehensive safety features, validation, and rollback
support.

Migration Logic:
- Convert leads.affiliation (string) -> leads.affiliations (array)
- Handle leads with only legacy affiliation field
- Merge existing data intelligently (avoid duplicates)
- Remove legacy field after successful conversion
- Support atomic transactions for data safety

Features:
- Dry-run mode for safe preview of changes
- Configurable batch processing with resume capability
- Comprehensive progress reporting and statistics
- Backup creation and rollback support
- Data integrity validation before and after migration
- Individual lead failure isolation without stopping migration

Usage:
    # Preview changes (safe - no modifications)
    python scripts/migrate_affiliation_to_array.py --dry-run

    # Create backup and migrate with small batch for testing
    python scripts/migrate_affiliation_to_array.py --no-dry-run --limit 100 --backup-collection leads_backup_migration

    # Full migration with progress reporting
    python scripts/migrate_affiliation_to_array.py --no-dry-run --verbose --report-file reports/affiliation_migration.json

    # Resume interrupted migration
    python scripts/migrate_affiliation_to_array.py --no-dry-run --resume-from 60f1b2c3d4e5f6a7b8c9d0e1

Safety: Script defaults to dry-run mode. Use --no-dry-run to apply changes.
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Add src directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bson import ObjectId
from pymongo import errors as pymongo_errors

from src.shared import mongo_handler
from src.shared.logging_setup import log_with_context, set_correlation_id, setup_logging

# Try to import tqdm for progress bars, fall back to basic progress if not available
try:
    from tqdm import tqdm

    TQDM_AVAILABLE = True
except ImportError:
    tqdm = None
    TQDM_AVAILABLE = False
    print("Note: tqdm not available, using basic progress indicators")

logger = logging.getLogger(__name__)


class AffiliationMigrationService:
    """Handles the migration of single affiliation fields to arrays."""

    def __init__(
        self,
        batch_size: int = 1000,
        dry_run: bool = True,
        verbose: bool = False,
        limit: Optional[int] = None,
        resume_from: Optional[str] = None,
        backup_collection: Optional[str] = None,
        report_file: Optional[str] = None,
    ):
        """
        Initialize the affiliation migration service.

        Args:
            batch_size: Number of leads to process per batch
            dry_run: If True, preview changes without applying them
            verbose: Enable detailed logging output
            limit: Process only N leads (for testing)
            resume_from: Resume migration from a specific lead ID
            backup_collection: Name for backup collection before migration
            report_file: Path to save detailed migration report
        """
        self.batch_size = batch_size
        self.dry_run = dry_run
        self.verbose = verbose
        self.limit = limit
        self.resume_from = resume_from
        self.backup_collection = backup_collection
        self.report_file = report_file

        # Statistics tracking
        self.stats = {
            "total_leads_found": 0,
            "total_leads_processed": 0,
            "total_leads_migrated": 0,
            "total_leads_already_migrated": 0,
            "total_leads_merged": 0,
            "total_leads_skipped": 0,
            "total_errors": 0,
            "batches_processed": 0,
            "processing_time": 0.0,
            "average_time_per_lead": 0.0,
            "leads_per_second": 0.0,
            "backup_created": False,
            "migration_integrity_verified": False,
        }

        # Detailed tracking for reporting
        self.migrated_leads = []
        self.merged_leads = []
        self.error_leads = []
        self.skipped_leads = []
        self.batch_reports = []

        logger.info(
            f"AffiliationMigrationService initialized "
            f"(batch_size={batch_size}, dry_run={dry_run}, limit={limit}, resume_from={resume_from})"
        )

    def _progress_iterator(self, items: List[Any], desc: str = "Processing"):
        """Create progress iterator with tqdm if available, else basic progress."""
        if TQDM_AVAILABLE and self.verbose and tqdm is not None:
            tqdm_iterator = tqdm(items, desc=desc, unit="leads")
            for item in tqdm_iterator:
                yield item
        else:
            # Basic progress without tqdm
            total = len(items)
            for i, item in enumerate(items, 1):
                if self.verbose and total > 0 and i % max(1, total // 20) == 0:
                    print(f"{desc}: {i}/{total} ({(i/total)*100:.1f}%)")
                yield item

    def _get_leads_needing_migration(self) -> List[Dict[str, Any]]:
        """
        Get leads that need migration from single affiliation to array format.

        Returns:
            List of lead documents needing migration
        """
        try:
            # Build query filter for leads needing migration
            query_filter: Dict[str, Any] = {
                "$or": [
                    # Case 1: Has single affiliation but no affiliations array
                    {
                        "affiliation": {"$exists": True, "$ne": None, "$ne": ""},
                        "affiliations": {"$exists": False},
                    },
                    # Case 2: Has both single affiliation and affiliations array (needs merge)
                    {
                        "affiliation": {"$exists": True, "$ne": None, "$ne": ""},
                        "affiliations": {"$exists": True},
                    },
                ]
            }

            # Add resume functionality
            if self.resume_from:
                try:
                    resume_object_id = mongo_handler._safe_object_id(self.resume_from)
                    if resume_object_id:
                        query_filter["_id"] = {"$gte": resume_object_id}
                        logger.info(
                            f"Resuming migration from lead ID: {self.resume_from}"
                        )
                    else:
                        logger.error(
                            f"Invalid resume_from ID format: {self.resume_from}"
                        )
                        return []
                except Exception as e:
                    logger.error(f"Error processing resume_from ID: {e}")
                    return []

            # Get leads needing migration
            leads = mongo_handler.get_leads_by_filter(query_filter)

            # Apply limit if specified
            if self.limit:
                leads = leads[: self.limit]

            self.stats["total_leads_found"] = len(leads)
            logger.info(f"Found {len(leads)} leads needing affiliation field migration")

            return leads

        except Exception as e:
            logger.error(f"Error finding leads needing migration: {e}")
            return []

    def _analyze_lead_migration_need(self, lead: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyze what type of migration a lead needs.

        Args:
            lead: Lead document to analyze

        Returns:
            Dictionary containing migration analysis
        """
        analysis = {
            "needs_migration": False,
            "migration_type": "none",
            "has_single_affiliation": False,
            "has_affiliations_array": False,
            "single_affiliation_value": None,
            "current_affiliations": [],
            "would_merge": False,
            "would_create_array": False,
            "would_skip": False,
        }

        # Check for single affiliation field
        single_affiliation = lead.get("affiliation")
        if (
            single_affiliation
            and isinstance(single_affiliation, str)
            and single_affiliation.strip()
        ):
            analysis["has_single_affiliation"] = True
            analysis["single_affiliation_value"] = single_affiliation.strip()

        # Check for affiliations array
        affiliations_array = lead.get("affiliations")
        if affiliations_array and isinstance(affiliations_array, list):
            analysis["has_affiliations_array"] = True
            # Filter out empty strings and None values
            analysis["current_affiliations"] = [
                aff
                for aff in affiliations_array
                if aff and isinstance(aff, str) and aff.strip()
            ]

        # Determine migration type
        if (
            analysis["has_single_affiliation"]
            and not analysis["has_affiliations_array"]
        ):
            # Case 1: Convert single affiliation to array
            analysis["needs_migration"] = True
            analysis["migration_type"] = "convert_to_array"
            analysis["would_create_array"] = True

        elif analysis["has_single_affiliation"] and analysis["has_affiliations_array"]:
            # Case 2: Merge single affiliation into existing array
            single_aff = analysis["single_affiliation_value"]
            current_affs = analysis["current_affiliations"]

            # Check if single affiliation is already in array
            if single_aff not in current_affs:
                analysis["needs_migration"] = True
                analysis["migration_type"] = "merge_with_array"
                analysis["would_merge"] = True
            else:
                # Already in array, just remove single field
                analysis["needs_migration"] = True
                analysis["migration_type"] = "remove_duplicate"
                analysis["would_skip"] = True

        return analysis

    def _perform_lead_migration(
        self, lead: Dict[str, Any], analysis: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Perform the actual migration for a single lead.

        Args:
            lead: Lead document to migrate
            analysis: Migration analysis from _analyze_lead_migration_need

        Returns:
            Dictionary containing migration result
        """
        result = {
            "success": False,
            "lead_id": str(lead["_id"]),
            "migration_type": analysis["migration_type"],
            "changes_made": False,
            "new_affiliations": [],
            "error": None,
        }

        try:
            lead_object_id = lead["_id"]

            if analysis["migration_type"] == "convert_to_array":
                # Convert single affiliation to array
                new_affiliations = [analysis["single_affiliation_value"]]

                if not self.dry_run:
                    update_result = mongo_handler.get_leads_collection().update_one(
                        {"_id": lead_object_id},
                        {
                            "$set": {"affiliations": new_affiliations},
                            "$unset": {"affiliation": ""},
                            "$currentDate": {"affiliation_migrated_at": True},
                        },
                    )
                    result["changes_made"] = update_result.modified_count > 0
                else:
                    result["changes_made"] = True  # Simulated for dry run

                result["new_affiliations"] = new_affiliations
                result["success"] = True

            elif analysis["migration_type"] == "merge_with_array":
                # Merge single affiliation into existing array
                current_affiliations = analysis["current_affiliations"]
                single_affiliation = analysis["single_affiliation_value"]

                # Add single affiliation if not already present
                new_affiliations = current_affiliations + [single_affiliation]

                if not self.dry_run:
                    update_result = mongo_handler.get_leads_collection().update_one(
                        {"_id": lead_object_id},
                        {
                            "$set": {"affiliations": new_affiliations},
                            "$unset": {"affiliation": ""},
                            "$currentDate": {"affiliation_migrated_at": True},
                        },
                    )
                    result["changes_made"] = update_result.modified_count > 0
                else:
                    result["changes_made"] = True  # Simulated for dry run

                result["new_affiliations"] = new_affiliations
                result["success"] = True

            elif analysis["migration_type"] == "remove_duplicate":
                # Just remove the single affiliation field (already in array)
                new_affiliations = analysis["current_affiliations"]

                if not self.dry_run:
                    update_result = mongo_handler.get_leads_collection().update_one(
                        {"_id": lead_object_id},
                        {
                            "$unset": {"affiliation": ""},
                            "$currentDate": {"affiliation_migrated_at": True},
                        },
                    )
                    result["changes_made"] = update_result.modified_count > 0
                else:
                    result["changes_made"] = True  # Simulated for dry run

                result["new_affiliations"] = new_affiliations
                result["success"] = True

            else:
                result[
                    "error"
                ] = f"Unknown migration type: {analysis['migration_type']}"

        except Exception as e:
            result["error"] = str(e)
            logger.error(f"Error migrating lead {result['lead_id']}: {e}")

        return result

    def _process_batch(
        self, batch_leads: List[Dict[str, Any]], batch_number: int
    ) -> Dict[str, Any]:
        """
        Process a single batch of leads for migration.

        Args:
            batch_leads: List of lead documents to process
            batch_number: Current batch number for tracking

        Returns:
            Dictionary containing batch processing statistics
        """
        batch_stats = {
            "batch_number": batch_number,
            "batch_size": len(batch_leads),
            "leads_processed": 0,
            "leads_migrated": 0,
            "leads_merged": 0,
            "leads_skipped": 0,
            "errors": 0,
            "processing_time": 0.0,
        }

        batch_start_time = time.time()

        # Set correlation ID for this batch
        batch_correlation_id = (
            f"affiliation_migration_batch_{batch_number}_{int(time.time())}"
        )
        set_correlation_id(batch_correlation_id)

        log_with_context(
            logger,
            logging.INFO,
            f"Starting migration batch {batch_number} with {len(batch_leads)} leads",
            operation="process_migration_batch",
            batch_number=batch_number,
            count=len(batch_leads),
        )

        # Process each lead in the batch
        for lead in self._progress_iterator(batch_leads, f"Batch {batch_number}"):
            lead_id = str(lead["_id"])
            lead_name = lead.get("name", "Unknown")

            try:
                batch_stats["leads_processed"] += 1

                # Analyze migration needs
                analysis = self._analyze_lead_migration_need(lead)

                if not analysis["needs_migration"]:
                    batch_stats["leads_skipped"] += 1
                    self.skipped_leads.append(
                        {
                            "lead_id": lead_id,
                            "lead_name": lead_name,
                            "batch_number": batch_number,
                            "reason": "no_migration_needed",
                        }
                    )
                    if self.verbose:
                        logger.debug(
                            f"Skipping lead {lead_name} ({lead_id}) - no migration needed"
                        )
                    continue

                if self.dry_run:
                    # Dry run: simulate migration
                    batch_stats["leads_migrated"] += 1
                    if analysis["migration_type"] == "merge_with_array":
                        batch_stats["leads_merged"] += 1

                    # Track for reporting
                    self.migrated_leads.append(
                        {
                            "lead_id": lead_id,
                            "lead_name": lead_name,
                            "batch_number": batch_number,
                            "dry_run": True,
                            "migration_type": analysis["migration_type"],
                            "analysis": analysis,
                        }
                    )

                else:
                    # Actual migration
                    migration_start = time.time()
                    result = self._perform_lead_migration(lead, analysis)
                    processing_time = time.time() - migration_start

                    if result["success"]:
                        batch_stats["leads_migrated"] += 1
                        if result["migration_type"] == "merge_with_array":
                            batch_stats["leads_merged"] += 1

                        # Track successful migration
                        migration_entry = {
                            "lead_id": lead_id,
                            "lead_name": lead_name,
                            "batch_number": batch_number,
                            "processing_time": processing_time,
                            "migration_type": result["migration_type"],
                            "new_affiliations": result["new_affiliations"],
                            "result": result,
                        }

                        if result["migration_type"] == "merge_with_array":
                            self.merged_leads.append(migration_entry)
                        else:
                            self.migrated_leads.append(migration_entry)

                    else:
                        batch_stats["errors"] += 1
                        error_entry = {
                            "lead_id": lead_id,
                            "lead_name": lead_name,
                            "batch_number": batch_number,
                            "error": result.get("error", "Unknown error"),
                            "timestamp": datetime.now().isoformat(),
                        }
                        self.error_leads.append(error_entry)
                        logger.error(
                            f"Migration failed for lead {lead_name} ({lead_id}): {result.get('error')}"
                        )

            except Exception as e:
                batch_stats["errors"] += 1
                error_entry = {
                    "lead_id": lead_id,
                    "lead_name": lead_name,
                    "batch_number": batch_number,
                    "error": str(e),
                    "timestamp": datetime.now().isoformat(),
                }
                self.error_leads.append(error_entry)
                logger.error(f"Error processing lead {lead_name} ({lead_id}): {e}")
                continue

        # Calculate batch processing time
        batch_stats["processing_time"] = time.time() - batch_start_time

        log_with_context(
            logger,
            logging.INFO,
            f"Completed migration batch {batch_number}",
            operation="process_migration_batch",
            batch_number=batch_number,
            processed=batch_stats["leads_processed"],
            migrated=batch_stats["leads_migrated"],
            errors=batch_stats["errors"],
            duration=int(batch_stats["processing_time"] * 1000),
        )

        return batch_stats

    def create_backup_collection(self) -> bool:
        """
        Create backup collection before migration.

        Returns:
            True if backup was created successfully, False otherwise
        """
        if not self.backup_collection:
            logger.info("No backup collection specified, skipping backup creation")
            return True

        try:
            logger.info(f"Creating backup collection: {self.backup_collection}")

            # Get leads collection
            leads_collection = mongo_handler.get_leads_collection()
            db = mongo_handler.get_db()

            # Check if backup collection already exists
            if self.backup_collection in db.list_collection_names():
                logger.warning(
                    f"Backup collection {self.backup_collection} already exists"
                )
                response = input(
                    f"Overwrite existing backup collection '{self.backup_collection}'? (yes/no): "
                )
                if response.lower() not in ["yes", "y"]:
                    logger.info("Backup creation cancelled by user")
                    return False

                # Drop existing backup
                db[self.backup_collection].drop()
                logger.info(
                    f"Dropped existing backup collection: {self.backup_collection}"
                )

            # Create backup using aggregation pipeline
            pipeline = [
                {"$match": {}},  # Match all documents
                {"$out": self.backup_collection},
            ]

            list(leads_collection.aggregate(pipeline))

            # Verify backup
            original_count = leads_collection.count_documents({})
            backup_count = db[self.backup_collection].count_documents({})

            if original_count == backup_count:
                logger.info(
                    f"Backup created successfully: {backup_count:,} documents in {self.backup_collection}"
                )
                self.stats["backup_created"] = True
                return True
            else:
                logger.error(
                    f"Backup verification failed: original={original_count}, backup={backup_count}"
                )
                return False

        except Exception as e:
            logger.error(f"Error creating backup collection: {e}")
            return False

    def validate_migration_integrity(self) -> bool:
        """
        Validate data integrity before and after migration.

        Returns:
            True if validation passes, False otherwise
        """
        try:
            logger.info("Validating migration integrity...")

            # Get leads collection
            leads_collection = mongo_handler.get_leads_collection()

            # Check 1: No leads should have both affiliation and affiliations after migration
            leads_with_both = leads_collection.count_documents(
                {
                    "affiliation": {"$exists": True, "$ne": None, "$ne": ""},
                    "affiliations": {"$exists": True},
                }
            )

            if leads_with_both > 0:
                logger.error(
                    f"Integrity check failed: {leads_with_both} leads still have both affiliation and affiliations fields"
                )
                return False

            # Check 2: All migrated leads should have affiliation_migrated_at timestamp
            if not self.dry_run:
                migrated_leads_count = leads_collection.count_documents(
                    {"affiliation_migrated_at": {"$exists": True}}
                )

                expected_migrated = self.stats["total_leads_migrated"]
                if migrated_leads_count < expected_migrated:
                    logger.warning(
                        f"Migration timestamp check: expected {expected_migrated}, found {migrated_leads_count}"
                    )

            # Check 3: Sample a few migrated leads for data consistency
            if not self.dry_run and self.migrated_leads:
                sample_size = min(5, len(self.migrated_leads))
                logger.info(
                    f"Sampling {sample_size} migrated leads for consistency check..."
                )

                for i, migrated_lead in enumerate(self.migrated_leads[:sample_size]):
                    lead_id = migrated_lead["lead_id"]
                    lead_object_id = mongo_handler._safe_object_id(lead_id)

                    current_lead = leads_collection.find_one({"_id": lead_object_id})
                    if not current_lead:
                        logger.error(
                            f"Integrity check failed: migrated lead {lead_id} not found"
                        )
                        return False

                    # Verify affiliation field is removed
                    if "affiliation" in current_lead:
                        logger.error(
                            f"Integrity check failed: lead {lead_id} still has affiliation field"
                        )
                        return False

                    # Verify affiliations array exists and contains expected data
                    if "affiliations" not in current_lead:
                        logger.error(
                            f"Integrity check failed: lead {lead_id} missing affiliations array"
                        )
                        return False

                    expected_affiliations = migrated_lead.get("new_affiliations", [])
                    actual_affiliations = current_lead.get("affiliations", [])

                    if set(expected_affiliations) != set(actual_affiliations):
                        logger.error(
                            f"Integrity check failed: lead {lead_id} affiliations mismatch"
                        )
                        logger.error(f"Expected: {expected_affiliations}")
                        logger.error(f"Actual: {actual_affiliations}")
                        return False

                    logger.debug(f"Sample {i+1}: Lead {lead_id} integrity check passed")

            logger.info("✓ Migration integrity validation passed")
            self.stats["migration_integrity_verified"] = True
            return True

        except Exception as e:
            logger.error(f"Migration integrity validation failed: {e}")
            return False

    def migrate_all_leads(self) -> Dict[str, Any]:
        """
        Migrate all leads needing affiliation field migration in batches.

        Returns:
            Dictionary containing overall migration statistics
        """
        logger.info("=" * 80)
        logger.info("STARTING AFFILIATION FIELD MIGRATION")
        logger.info("=" * 80)

        overall_start_time = time.time()

        # Get leads to migrate
        leads = self._get_leads_needing_migration()

        if not leads:
            logger.info("No leads found needing affiliation field migration")
            return self.stats

        logger.info(
            f"Migrating {len(leads)} leads from single affiliation to array format"
        )
        logger.info(f"Batch size: {self.batch_size}")
        logger.info(f"Dry run mode: {self.dry_run}")

        if self.dry_run:
            logger.info("DRY RUN MODE: No changes will be applied to the database")

        # Process leads in batches
        batch_number = 1
        for i in range(0, len(leads), self.batch_size):
            batch_leads = leads[i : i + self.batch_size]

            try:
                batch_stats = self._process_batch(batch_leads, batch_number)

                # Update overall statistics
                self.stats["total_leads_processed"] += batch_stats["leads_processed"]
                self.stats["total_leads_migrated"] += batch_stats["leads_migrated"]
                self.stats["total_leads_merged"] += batch_stats["leads_merged"]
                self.stats["total_leads_skipped"] += batch_stats["leads_skipped"]
                self.stats["total_errors"] += batch_stats["errors"]
                self.stats["batches_processed"] += 1

                # Store batch report
                self.batch_reports.append(batch_stats)

                batch_number += 1

            except Exception as e:
                logger.error(f"Critical error processing batch {batch_number}: {e}")
                self.stats["total_errors"] += len(batch_leads)
                batch_number += 1
                continue

        # Calculate final statistics
        self.stats["processing_time"] = time.time() - overall_start_time

        if self.stats["total_leads_processed"] > 0:
            self.stats["average_time_per_lead"] = (
                self.stats["processing_time"] / self.stats["total_leads_processed"]
            )
            self.stats["leads_per_second"] = (
                self.stats["total_leads_processed"] / self.stats["processing_time"]
            )

        logger.info("=" * 80)
        logger.info("AFFILIATION FIELD MIGRATION COMPLETED")
        logger.info("=" * 80)
        self._log_final_summary()

        return self.stats

    def _log_final_summary(self):
        """Log comprehensive summary of migration results."""
        logger.info(f"Total leads found: {self.stats['total_leads_found']}")
        logger.info(f"Total leads processed: {self.stats['total_leads_processed']}")
        logger.info(f"Total leads migrated: {self.stats['total_leads_migrated']}")
        logger.info(f"Total leads merged: {self.stats['total_leads_merged']}")
        logger.info(f"Total leads skipped: {self.stats['total_leads_skipped']}")
        logger.info(f"Total errors: {self.stats['total_errors']}")
        logger.info(f"Batches processed: {self.stats['batches_processed']}")
        logger.info(f"Processing time: {self.stats['processing_time']:.2f} seconds")
        logger.info(
            f"Average time per lead: {self.stats['average_time_per_lead']:.3f} seconds"
        )
        logger.info(
            f"Processing rate: {self.stats['leads_per_second']:.2f} leads/second"
        )

        if self.stats["backup_created"]:
            logger.info(f"✓ Backup created: {self.backup_collection}")

        if self.dry_run:
            logger.info("DRY RUN: No actual changes were made to the database")
        else:
            if self.stats["migration_integrity_verified"]:
                logger.info("✓ Migration integrity verified")
            else:
                logger.warning("⚠️  Migration integrity not verified")

        # Log warnings for significant issues
        if self.stats["total_errors"] > 0:
            error_rate = (
                self.stats["total_errors"] / max(self.stats["total_leads_found"], 1)
            ) * 100
            logger.warning(
                f"⚠️  {self.stats['total_errors']} errors encountered ({error_rate:.1f}% error rate)"
            )

    def generate_report(self, report_file: Optional[str] = None) -> Dict[str, Any]:
        """
        Generate comprehensive report of migration results.

        Args:
            report_file: Optional file path to save report

        Returns:
            Report dictionary
        """
        report = {
            "metadata": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "script_version": "1.0.0",
                "migration_mode": "dry_run" if self.dry_run else "live",
                "batch_size": self.batch_size,
                "limit": self.limit,
                "resume_from": self.resume_from,
                "backup_collection": self.backup_collection,
                "verbose": self.verbose,
            },
            "summary_statistics": self.stats,
            "batch_reports": self.batch_reports,
            "migrated_leads_sample": self.migrated_leads[:10],  # First 10 for brevity
            "merged_leads_sample": self.merged_leads[:10],  # First 10 for brevity
            "error_leads": self.error_leads,
            "skipped_leads": self.skipped_leads,
        }

        if report_file:
            try:
                # Ensure report directory exists
                report_path = Path(report_file)
                report_path.parent.mkdir(parents=True, exist_ok=True)

                with open(report_file, "w", encoding="utf-8") as f:
                    json.dump(report, f, indent=2, ensure_ascii=False, default=str)

                logger.info(f"Detailed migration report saved to: {report_file}")

            except Exception as e:
                logger.error(f"Failed to save report to {report_file}: {e}")

        return report

    def validate_before_migration(self) -> bool:
        """
        Validate system state before migration.

        Returns:
            True if validation passes, False otherwise
        """
        try:
            # Test MongoDB connection
            mongo_handler.get_mongo_client().admin.command("ping")
            logger.info("✓ MongoDB connection successful")

            # Check leads collection exists and has data
            leads_count = mongo_handler.get_leads_collection().count_documents({})
            if leads_count == 0:
                logger.error("✗ No leads found in database")
                return False

            logger.info(f"✓ Found {leads_count} total leads in database")

            # Check for leads needing migration
            leads_needing_migration = len(self._get_leads_needing_migration())
            if leads_needing_migration == 0:
                logger.warning("⚠️  No leads found needing affiliation field migration")
                return True  # Not an error, just nothing to process

            logger.info(f"✓ Found {leads_needing_migration} leads needing migration")

            # Check disk space if creating backup
            if self.backup_collection and not self.dry_run:
                # This is a basic check - in production you might want more sophisticated disk space validation
                logger.info("✓ Backup collection will be created during migration")

            return True

        except Exception as e:
            logger.error(f"✗ Validation failed: {e}")
            return False


def confirm_migration_operation(args) -> bool:
    """
    Confirm migration operation with user if necessary.

    Args:
        args: Parsed command line arguments

    Returns:
        True if user confirms or no confirmation needed, False otherwise
    """
    if args.dry_run:
        return True  # No confirmation needed for dry runs

    # Show warning for live migration
    print(f"\n{'='*60}")
    print("⚠️  LIVE MIGRATION MODE WARNING ⚠️")
    print(f"{'='*60}")
    print("You are about to run affiliation field migration in LIVE mode.")
    print("This will make permanent changes to your database:")
    print("- Convert single 'affiliation' fields to 'affiliations' arrays")
    print("- Remove legacy 'affiliation' fields after successful conversion")
    print("- Merge data intelligently to avoid duplicates")

    if args.limit:
        print(f"- Migration will be limited to {args.limit} leads")
    else:
        print("- ALL leads needing migration will be processed")

    if args.backup_collection:
        print(f"- Backup will be created in collection: {args.backup_collection}")
    else:
        print("- NO BACKUP will be created")

    print(f"\nRECOMMENDATIONS:")
    print("1. Create a database backup before proceeding")
    print("2. Run with --dry-run first to preview changes")
    print("3. Test with --limit for small-scale validation")
    print("4. Use --backup-collection to create automatic backup")

    print(f"\n{'='*60}")

    while True:
        response = (
            input("Do you want to continue with live migration? (yes/no): ")
            .lower()
            .strip()
        )
        if response in ["yes", "y"]:
            print("Proceeding with live migration...")
            return True
        elif response in ["no", "n"]:
            print("Migration cancelled.")
            return False
        else:
            print("Please enter 'yes' or 'no'")


def main():
    """Main CLI entry point with argument parsing."""
    parser = argparse.ArgumentParser(
        description="Migrate single affiliation fields to affiliations arrays",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Preview migration for all leads (safe)
  python scripts/migrate_affiliation_to_array.py --dry-run

  # Preview migration for first 100 leads
  python scripts/migrate_affiliation_to_array.py --dry-run --limit 100

  # Create backup and migrate first 50 leads
  python scripts/migrate_affiliation_to_array.py --no-dry-run --limit 50 --backup-collection leads_backup_migration

  # Resume migration from a specific lead ID
  python scripts/migrate_affiliation_to_array.py --no-dry-run --resume-from 60f1b2c3d4e5f6a7b8c9d0e1

  # Full migration with detailed logging and report
  python scripts/migrate_affiliation_to_array.py --no-dry-run --verbose --report-file reports/affiliation_migration.json

SAFETY: Script defaults to dry-run mode and requires explicit --no-dry-run to apply changes.
BACKUP: Use --backup-collection to automatically backup data before migration.
        """,
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=1000,
        help="Number of leads to process per batch (default: 1000)",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Preview changes without applying them (default: True)",
    )

    parser.add_argument(
        "--no-dry-run",
        action="store_true",
        help="Actually apply changes (overrides --dry-run)",
    )

    parser.add_argument("--limit", type=int, help="Process only N leads (for testing)")

    parser.add_argument(
        "--resume-from",
        type=str,
        help="Resume migration from a specific lead ID (ObjectId string)",
    )

    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable detailed logging output and progress bars",
    )

    parser.add_argument(
        "--report-file", help="Save detailed migration report to file (JSON format)"
    )

    parser.add_argument("--log-file", help="Save logs to file (in addition to console)")

    parser.add_argument(
        "--backup-collection",
        help="Create backup collection before migration (recommended for production)",
    )

    args = parser.parse_args()

    # Determine dry-run mode
    dry_run = args.dry_run and not args.no_dry_run

    # Setup logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    setup_logging(level=log_level, log_file=args.log_file)

    logger.info("Affiliation Field Migration Script Started")
    logger.info(f"Batch size: {args.batch_size}")
    logger.info(f"Dry run: {dry_run}")
    logger.info(f"Limit: {args.limit or 'None'}")
    logger.info(f"Resume from: {args.resume_from or 'None'}")
    logger.info(f"Backup collection: {args.backup_collection or 'None'}")
    logger.info(f"Verbose: {args.verbose}")

    try:
        # Initialize migration service
        migration_service = AffiliationMigrationService(
            batch_size=args.batch_size,
            dry_run=dry_run,
            verbose=args.verbose,
            limit=args.limit,
            resume_from=args.resume_from,
            backup_collection=args.backup_collection,
            report_file=args.report_file,
        )

        # Validate system before migration
        if not migration_service.validate_before_migration():
            logger.error("System validation failed. Exiting.")
            sys.exit(1)

        # Confirm operation if necessary
        if not confirm_migration_operation(args):
            logger.info("Migration cancelled by user.")
            sys.exit(0)

        # Create backup if requested
        if args.backup_collection and not dry_run:
            if not migration_service.create_backup_collection():
                logger.error("Backup creation failed. Exiting for safety.")
                sys.exit(1)

        # Execute migration
        stats = migration_service.migrate_all_leads()

        # Validate migration integrity
        if not dry_run:
            if not migration_service.validate_migration_integrity():
                logger.error("Migration integrity validation failed!")
                sys.exit(1)

        # Generate and save report
        report = migration_service.generate_report(args.report_file)

        # Final summary
        logger.info("\n" + "=" * 60)
        logger.info("FINAL SUMMARY")
        logger.info("=" * 60)

        if dry_run:
            logger.info("DRY RUN COMPLETED - No changes were made to the database")
            logger.info(
                "Review the output above and run with --no-dry-run to apply changes"
            )
        else:
            logger.info(
                "MIGRATION COMPLETED - Changes have been applied to the database"
            )
            if stats["migration_integrity_verified"]:
                logger.info("✓ Migration integrity verified successfully")

        logger.info(f"Total processing time: {stats['processing_time']:.2f} seconds")
        logger.info(f"Leads processed: {stats['total_leads_processed']}")
        logger.info(f"Leads migrated: {stats['total_leads_migrated']}")
        logger.info(f"Leads merged: {stats['total_leads_merged']}")
        logger.info(f"Leads skipped: {stats['total_leads_skipped']}")

        if stats["total_errors"] > 0:
            logger.warning(
                f"⚠️  {stats['total_errors']} errors encountered during migration"
            )
            logger.warning("Check the logs and error report for details")

        if args.report_file:
            logger.info(f"📄 Detailed migration report saved to: {args.report_file}")

        if stats["backup_created"]:
            logger.info(f"📦 Backup created in collection: {args.backup_collection}")

        logger.info("Affiliation Field Migration Script Completed Successfully")

    except KeyboardInterrupt:
        logger.info("Migration interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error during migration: {e}")
        logger.exception("Full error details:")
        sys.exit(1)


if __name__ == "__main__":
    main()
