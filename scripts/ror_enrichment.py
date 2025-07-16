#!/usr/bin/env python3
"""
ROR Batch Processing Script (Phase 4 of ROR Integration)

This script provides comprehensive batch processing capabilities for ROR enrichment
and deduplication operations on existing organization data.

Modes:
- enrich: Enrich existing organizations with ROR data
- deduplicate: Find and merge duplicate organizations using ROR data
- full: Run enrichment followed by deduplication

Safety: Default dry-run mode prevents accidental data changes.
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add src directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.services.organization_linking import OrganizationLinkingService
from src.shared import mongo_handler
from src.shared.logging_setup import setup_logging

# Try to import tqdm for progress bars, fall back to basic progress if not available
try:
    from tqdm import tqdm

    TQDM_AVAILABLE = True
except ImportError:
    TQDM_AVAILABLE = False
    print("Note: tqdm not available, using basic progress indicators")

logger = logging.getLogger(__name__)


class ROREnrichmentProcessor:
    """Handles ROR enrichment and deduplication batch processing."""

    def __init__(
        self, dry_run: bool = True, verbose: bool = False, limit: Optional[int] = None
    ):
        """
        Initialize the ROR enrichment processor.

        Args:
            dry_run: If True, preview changes without applying them
            verbose: Enable detailed logging output
            limit: Process only N organizations (for testing)
        """
        self.dry_run = dry_run
        self.verbose = verbose
        self.limit = limit
        self.organization_service = OrganizationLinkingService()

        # Statistics tracking
        self.stats = {
            "total_processed": 0,
            "ror_matches_found": 0,
            "ror_enriched": 0,
            "organizations_merged": 0,
            "errors": 0,
            "skipped": 0,
            "processing_time": 0.0,
        }

        # Detailed reports for dry-run mode
        self.enrichment_report = []
        self.deduplication_report = []
        self.error_report = []

        logger.info(
            f"ROR Enrichment Processor initialized (dry_run={dry_run}, limit={limit})"
        )

    def _progress_iterator(self, items: List[Any], desc: str = "Processing"):
        """Create progress iterator with tqdm if available, else basic progress."""
        if TQDM_AVAILABLE:
            # Import tqdm here to avoid unbound variable warning
            from tqdm import tqdm

            return tqdm(items, desc=desc, disable=not self.verbose)
        else:
            # Basic progress without tqdm
            total = len(items)
            for i, item in enumerate(items, 1):
                if self.verbose and i % max(1, total // 20) == 0:
                    print(f"{desc}: {i}/{total} ({(i/total)*100:.1f}%)")
                yield item

    def _get_organizations_without_ror(self) -> List[Dict[str, Any]]:
        """Get organizations that don't have ROR data yet."""
        try:
            # Find organizations without ror_id
            query_filter = {
                "$or": [
                    {"ror_id": {"$exists": False}},
                    {"ror_id": None},
                    {"ror_id": ""},
                ]
            }

            organizations = mongo_handler.get_organizations_by_filter(query_filter)

            if self.limit:
                organizations = organizations[: self.limit]

            logger.info(f"Found {len(organizations)} organizations without ROR data")
            return organizations

        except Exception as e:
            logger.error(f"Error finding organizations without ROR data: {e}")
            return []

    def _get_all_organizations(self) -> List[Dict[str, Any]]:
        """Get all organizations for deduplication."""
        try:
            organizations = mongo_handler.get_organizations_by_filter({})

            if self.limit:
                organizations = organizations[: self.limit]

            logger.info(f"Found {len(organizations)} total organizations")
            return organizations

        except Exception as e:
            logger.error(f"Error finding organizations: {e}")
            return []

    def enrich_organizations(self) -> Dict[str, Any]:
        """
        Process existing organizations for ROR enrichment.

        Returns:
            Statistics dictionary with processing results
        """
        logger.info("=" * 60)
        logger.info("STARTING ROR ENRICHMENT PROCESS")
        logger.info("=" * 60)

        start_time = datetime.now()

        # Get organizations that need ROR enrichment
        organizations = self._get_organizations_without_ror()

        if not organizations:
            logger.info("No organizations found that need ROR enrichment")
            return self.stats

        logger.info(f"Processing {len(organizations)} organizations for ROR enrichment")
        if self.dry_run:
            logger.info("DRY RUN MODE: No changes will be applied")

        # Process each organization
        for org in self._progress_iterator(organizations, "Enriching organizations"):
            org_id = "unknown"
            org_name = "unknown"

            try:
                self.stats["total_processed"] += 1

                org_id = str(org["_id"])
                org_name = org.get("name", "Unknown")

                logger.debug(f"Processing organization: {org_name} (ID: {org_id})")

                if not self.dry_run:
                    # Perform actual ROR enrichment
                    success = self.organization_service.enrich_organization_with_ror(
                        org_id, org_name
                    )

                    if success:
                        self.stats["ror_enriched"] += 1
                        self.stats["ror_matches_found"] += 1
                        logger.info(f"✓ Enriched: {org_name}")
                    else:
                        logger.info(f"✗ No ROR match: {org_name}")
                else:
                    # Dry run: simulate ROR lookup
                    from src.services.ror_client import (
                        search_organization_by_affiliation,
                    )

                    try:
                        ror_data = search_organization_by_affiliation(org_name)

                        enrichment_entry = {
                            "organization_id": org_id,
                            "organization_name": org_name,
                            "ror_match_found": bool(ror_data),
                            "ror_data": ror_data,
                        }

                        self.enrichment_report.append(enrichment_entry)

                        if ror_data:
                            self.stats["ror_matches_found"] += 1
                            logger.info(
                                f"✓ ROR match found: {org_name} -> {ror_data['canonical_name']}"
                            )
                        else:
                            logger.info(f"✗ No ROR match: {org_name}")

                    except Exception as e:
                        logger.warning(f"ROR lookup failed for {org_name}: {e}")
                        self.enrichment_report.append(
                            {
                                "organization_id": org_id,
                                "organization_name": org_name,
                                "ror_match_found": False,
                                "error": str(e),
                            }
                        )

            except Exception as e:
                self.stats["errors"] += 1
                error_entry = {
                    "organization_id": org_id,
                    "organization_name": org_name,
                    "error": str(e),
                    "phase": "enrichment",
                }
                self.error_report.append(error_entry)
                logger.error(f"Error processing organization {org_name}: {e}")
                continue

        # Calculate processing time
        end_time = datetime.now()
        self.stats["processing_time"] = (end_time - start_time).total_seconds()

        logger.info("=" * 60)
        logger.info("ROR ENRICHMENT COMPLETED")
        logger.info("=" * 60)
        self._log_enrichment_summary()

        return self.stats

    def deduplicate_organizations(self) -> Dict[str, Any]:
        """
        Find and merge duplicate organizations using ROR data.

        Returns:
            Statistics dictionary with deduplication results
        """
        logger.info("=" * 60)
        logger.info("STARTING ROR DEDUPLICATION PROCESS")
        logger.info("=" * 60)

        start_time = datetime.now()

        if not self.dry_run:
            # Use the enhanced service method for actual deduplication
            dedup_stats = self.organization_service.deduplicate_organizations_with_ror(
                dry_run=False
            )

            # Update our stats
            self.stats["organizations_merged"] = dedup_stats.get(
                "organizations_merged", 0
            )
            self.stats["total_processed"] = dedup_stats.get(
                "total_organizations_checked", 0
            )

            if "error" in dedup_stats:
                self.stats["errors"] += 1
                self.error_report.append(
                    {"phase": "deduplication", "error": dedup_stats["error"]}
                )

        else:
            # Dry run: use service method to preview duplicates
            dedup_stats = self.organization_service.deduplicate_organizations_with_ror(
                dry_run=True
            )

            # Store detailed information for reporting
            self.deduplication_report = {
                "ror_duplicate_groups": dedup_stats.get("ror_duplicate_details", []),
                "ai_duplicates": dedup_stats.get("ai_duplicate_details", []),
                "ror_confirmed_duplicates": dedup_stats.get(
                    "ror_confirmed_duplicates", 0
                ),
                "total_organizations_checked": dedup_stats.get(
                    "total_organizations_checked", 0
                ),
            }

            self.stats["total_processed"] = dedup_stats.get(
                "total_organizations_checked", 0
            )

            if "error" in dedup_stats:
                self.stats["errors"] += 1
                self.error_report.append(
                    {"phase": "deduplication", "error": dedup_stats["error"]}
                )

        # Calculate processing time
        end_time = datetime.now()
        self.stats["processing_time"] = (end_time - start_time).total_seconds()

        logger.info("=" * 60)
        logger.info("ROR DEDUPLICATION COMPLETED")
        logger.info("=" * 60)
        self._log_deduplication_summary()

        return self.stats

    def process_full(self) -> Dict[str, Any]:
        """
        Run full processing: enrichment followed by deduplication.

        Returns:
            Combined statistics dictionary
        """
        logger.info("=" * 80)
        logger.info("STARTING FULL ROR PROCESSING (ENRICHMENT + DEDUPLICATION)")
        logger.info("=" * 80)

        # Run enrichment first
        enrichment_stats = self.enrich_organizations()

        # Reset some stats for deduplication phase
        enrichment_total = self.stats["total_processed"]
        enrichment_time = self.stats["processing_time"]

        # Run deduplication
        dedup_stats = self.deduplicate_organizations()

        # Combine stats
        self.stats["enrichment_processed"] = enrichment_total
        self.stats["enrichment_time"] = enrichment_time
        self.stats["deduplication_processed"] = dedup_stats.get("total_processed", 0)
        self.stats["deduplication_time"] = dedup_stats.get("processing_time", 0)
        self.stats["total_processing_time"] = enrichment_time + dedup_stats.get(
            "processing_time", 0
        )

        logger.info("=" * 80)
        logger.info("FULL ROR PROCESSING COMPLETED")
        logger.info("=" * 80)
        self._log_full_summary()

        return self.stats

    def _log_enrichment_summary(self):
        """Log summary of enrichment process."""
        logger.info(f"Organizations processed: {self.stats['total_processed']}")
        logger.info(f"ROR matches found: {self.stats['ror_matches_found']}")
        logger.info(f"Organizations enriched: {self.stats['ror_enriched']}")
        logger.info(f"Errors encountered: {self.stats['errors']}")
        logger.info(f"Processing time: {self.stats['processing_time']:.2f} seconds")

        if self.dry_run:
            logger.info("DRY RUN: No actual changes were made")

    def _log_deduplication_summary(self):
        """Log summary of deduplication process."""
        logger.info(f"Organizations processed: {self.stats['total_processed']}")
        logger.info(f"Organizations merged: {self.stats['organizations_merged']}")
        logger.info(f"Errors encountered: {self.stats['errors']}")
        logger.info(f"Processing time: {self.stats['processing_time']:.2f} seconds")

        if self.dry_run:
            logger.info("DRY RUN: No actual changes were made")

    def _log_full_summary(self):
        """Log summary of full processing."""
        logger.info(
            f"Enrichment - Organizations processed: {self.stats.get('enrichment_processed', 0)}"
        )
        logger.info(
            f"Enrichment - ROR matches found: {self.stats['ror_matches_found']}"
        )
        logger.info(
            f"Enrichment - Organizations enriched: {self.stats['ror_enriched']}"
        )
        logger.info(
            f"Deduplication - Organizations processed: {self.stats.get('deduplication_processed', 0)}"
        )
        logger.info(
            f"Deduplication - Organizations merged: {self.stats['organizations_merged']}"
        )
        logger.info(f"Total errors: {self.stats['errors']}")
        logger.info(
            f"Total processing time: {self.stats.get('total_processing_time', 0):.2f} seconds"
        )

        if self.dry_run:
            logger.info("DRY RUN: No actual changes were made")

    def generate_report(self, report_file: Optional[str] = None) -> Dict[str, Any]:
        """
        Generate comprehensive report of processing results.

        Args:
            report_file: Optional file path to save report

        Returns:
            Report dictionary
        """
        report = {
            "metadata": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "dry_run": self.dry_run,
                "limit": self.limit,
                "verbose": self.verbose,
            },
            "statistics": self.stats,
            "enrichment_details": self.enrichment_report,
            "deduplication_details": self.deduplication_report,
            "errors": self.error_report,
        }

        if report_file:
            try:
                # Ensure report directory exists
                report_path = Path(report_file)
                report_path.parent.mkdir(parents=True, exist_ok=True)

                with open(report_file, "w", encoding="utf-8") as f:
                    json.dump(report, f, indent=2, ensure_ascii=False)

                logger.info(f"Detailed report saved to: {report_file}")

            except Exception as e:
                logger.error(f"Failed to save report to {report_file}: {e}")

        return report

    def validate_before_processing(self) -> bool:
        """
        Validate system state before processing.

        Returns:
            True if validation passes, False otherwise
        """
        try:
            # Test MongoDB connection
            mongo_handler.get_mongo_client().admin.command("ping")
            logger.info("✓ MongoDB connection successful")

            # Check organizations collection exists and has data
            orgs_count = mongo_handler.get_organizations_collection().count_documents(
                {}
            )
            if orgs_count == 0:
                logger.error("✗ No organizations found in database")
                return False

            logger.info(f"✓ Found {orgs_count} organizations in database")

            # Test ROR API availability
            from src.services.ror_client import search_organization_by_affiliation

            test_result = search_organization_by_affiliation("Test University")
            logger.info("✓ ROR API connection successful")

            return True

        except Exception as e:
            logger.error(f"✗ Validation failed: {e}")
            return False


def confirm_destructive_operation(mode: str, dry_run: bool) -> bool:
    """
    Confirm destructive operations with user.

    Args:
        mode: Processing mode
        dry_run: Whether this is a dry run

    Returns:
        True if user confirms, False otherwise
    """
    if dry_run:
        return True  # No confirmation needed for dry runs

    destructive_modes = ["deduplicate", "full"]
    if mode not in destructive_modes:
        return True  # Non-destructive operations don't need confirmation

    print(f"\n{'='*60}")
    print("⚠️  DESTRUCTIVE OPERATION WARNING ⚠️")
    print(f"{'='*60}")
    print(f"You are about to run '{mode}' mode without dry-run.")
    print("This will make permanent changes to your database:")

    if mode in ["deduplicate", "full"]:
        print("- Organizations may be merged and deleted")
        print("- Person-organization links will be updated")
        print("- Changes cannot be easily undone")

    print(f"\nRECOMMENDATION:")
    print("1. Create a database backup before proceeding")
    print("2. Run with --dry-run first to preview changes")
    print("3. Test on a small dataset using --limit")

    print(f"\n{'='*60}")

    while True:
        response = input("Do you want to continue? (yes/no): ").lower().strip()
        if response in ["yes", "y"]:
            print("Proceeding with operation...")
            return True
        elif response in ["no", "n"]:
            print("Operation cancelled.")
            return False
        else:
            print("Please enter 'yes' or 'no'")


def main():
    """Main CLI entry point with argument parsing."""
    parser = argparse.ArgumentParser(
        description="ROR Batch Processing Script - Enrich and deduplicate organizations",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Preview enrichment changes
  python scripts/ror_enrichment.py --mode=enrich --dry-run

  # Actually enrich first 100 organizations
  python scripts/ror_enrichment.py --mode=enrich --limit=100

  # Preview deduplication changes with detailed output
  python scripts/ror_enrichment.py --mode=deduplicate --dry-run --verbose

  # Full processing with report
  python scripts/ror_enrichment.py --mode=full --report-file=reports/ror_processing.json

SAFETY: Operations default to dry-run mode. Use without --dry-run to apply changes.
BACKUP: Always backup your database before running destructive operations.
        """,
    )

    parser.add_argument(
        "--mode",
        choices=["enrich", "deduplicate", "full"],
        required=True,
        help="Processing mode: enrich (add ROR data), deduplicate (merge duplicates), full (both)",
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

    parser.add_argument(
        "--limit", type=int, help="Process only N organizations (for testing)"
    )

    parser.add_argument(
        "--verbose", action="store_true", help="Enable detailed logging output"
    )

    parser.add_argument(
        "--report-file", help="Save detailed report to file (JSON format)"
    )

    parser.add_argument("--log-file", help="Save logs to file (in addition to console)")

    args = parser.parse_args()

    # Determine dry-run mode
    dry_run = args.dry_run and not args.no_dry_run

    # Setup logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    setup_logging(level=log_level, log_file=args.log_file)

    logger.info("ROR Batch Processing Script Started")
    logger.info(f"Mode: {args.mode}")
    logger.info(f"Dry run: {dry_run}")
    logger.info(f"Limit: {args.limit or 'None'}")
    logger.info(f"Verbose: {args.verbose}")

    try:
        # Initialize processor
        processor = ROREnrichmentProcessor(
            dry_run=dry_run, verbose=args.verbose, limit=args.limit
        )

        # Validate system before processing
        if not processor.validate_before_processing():
            logger.error("System validation failed. Exiting.")
            sys.exit(1)

        # Confirm destructive operations
        if not confirm_destructive_operation(args.mode, dry_run):
            logger.info("Operation cancelled by user.")
            sys.exit(0)

        # Execute processing based on mode
        if args.mode == "enrich":
            stats = processor.enrich_organizations()
        elif args.mode == "deduplicate":
            stats = processor.deduplicate_organizations()
        elif args.mode == "full":
            stats = processor.process_full()
        else:
            logger.error(f"Unknown mode: {args.mode}")
            sys.exit(1)

        # Generate and save report
        report = processor.generate_report(args.report_file)

        # Final summary
        logger.info("\n" + "=" * 60)
        logger.info("FINAL SUMMARY")
        logger.info("=" * 60)

        if dry_run:
            logger.info("DRY RUN COMPLETED - No changes were made to the database")
            logger.info(
                "Review the output above and run without --dry-run to apply changes"
            )
        else:
            logger.info(
                "PROCESSING COMPLETED - Changes have been applied to the database"
            )

        logger.info(
            f"Total processing time: {stats.get('processing_time', stats.get('total_processing_time', 0)):.2f} seconds"
        )

        if stats.get("errors", 0) > 0:
            logger.warning(
                f"⚠️  {stats['errors']} errors encountered during processing"
            )
            logger.warning("Check the logs and error report for details")

        if args.report_file:
            logger.info(f"📄 Detailed report saved to: {args.report_file}")

        logger.info("ROR Batch Processing Script Completed Successfully")

    except KeyboardInterrupt:
        logger.info("Processing interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error during processing: {e}")
        logger.exception("Full error details:")
        sys.exit(1)


if __name__ == "__main__":
    main()
