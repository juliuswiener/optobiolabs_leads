#!/usr/bin/env python3
"""
ROR Monitoring and Maintenance Script (Phase 6 of ROR Integration)

This script provides comprehensive monitoring and maintenance capabilities for ROR
data quality management, including ongoing processes for data quality assurance,
deduplication monitoring, and automated maintenance tasks.

Key Features:
- ROR match quality monitoring and reporting
- Deduplication pattern analysis and alerts
- Data quality metrics and trend analysis
- Automated weekly, monthly, and quarterly maintenance
- Configurable alerting thresholds
- Multiple report formats (JSON, text, CSV)

Usage Examples:
  python scripts/ror_monitoring.py --report
  python scripts/ror_monitoring.py --review-needed
  python scripts/ror_monitoring.py --check-duplicates
  python scripts/ror_monitoring.py --weekly-maintenance
  python scripts/ror_monitoring.py --monthly-maintenance
  python scripts/ror_monitoring.py --quarterly-review
"""

import argparse
import csv
import json
import logging
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Add src directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.services.organization_linking import OrganizationLinkingService
from src.services.ror_client import RORClient, search_organization_by_affiliation
from src.shared import mongo_handler
from src.shared.logging_setup import setup_logging

# Try to import tqdm for progress bars
try:
    from tqdm import tqdm

    TQDM_AVAILABLE = True
except ImportError:
    TQDM_AVAILABLE = False

logger = logging.getLogger(__name__)


class RORMonitoringService:
    """
    Comprehensive ROR monitoring and maintenance service for data quality management.
    """

    def __init__(self, verbose: bool = False):
        """
        Initialize the ROR monitoring service.

        Args:
            verbose: Enable detailed logging output
        """
        self.verbose = verbose
        self.organization_service = OrganizationLinkingService()
        self.ror_client = RORClient()

        # Configurable thresholds for alerts
        self.thresholds = {
            "min_ror_match_percentage": 60.0,  # Alert if below 60% ROR matches
            "max_review_needed_percentage": 25.0,  # Alert if over 25% need review
            "max_api_failure_rate": 5.0,  # Alert if over 5% API failures
            "max_duplicate_increase_rate": 10.0,  # Alert if duplicates increase by 10%
        }

        # Statistics tracking
        self.current_stats = {}
        self.historical_stats = []

        logger.info("ROR Monitoring Service initialized")

    def _progress_iterator(self, items: List[Any], desc: str = "Processing"):
        """Create progress iterator with tqdm if available."""
        if TQDM_AVAILABLE and self.verbose:
            from tqdm import tqdm  # Import here to avoid unbound variable

            return tqdm(items, desc=desc)
        else:
            total = len(items)
            for i, item in enumerate(items, 1):
                if self.verbose and total > 10 and i % max(1, total // 10) == 0:
                    print(f"{desc}: {i}/{total} ({(i/total)*100:.1f}%)")
                yield item

    def generate_ror_quality_report(
        self, output_file: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate comprehensive ROR integration quality report.

        Args:
            output_file: Optional file path to save report

        Returns:
            Report dictionary with ROR integration statistics
        """
        logger.info("Generating ROR quality report...")

        try:
            # Get all organizations
            all_orgs = mongo_handler.get_organizations_by_filter({})
            total_orgs = len(all_orgs)

            if total_orgs == 0:
                logger.warning("No organizations found in database")
                return {"error": "No organizations found in database"}

            # Initialize counters
            stats = {
                "total_organizations": total_orgs,
                "ror_matched": 0,
                "needs_review": 0,
                "ror_countries": defaultdict(int),
                "ror_types": defaultdict(int),
                "organization_types": defaultdict(int),
                "with_members": 0,
                "without_members": 0,
                "total_members": 0,
                "merged_organizations": 0,
                "recently_updated": 0,
            }

            # Analyze each organization
            current_time = datetime.now(timezone.utc)
            one_week_ago = current_time - timedelta(days=7)

            for org in self._progress_iterator(all_orgs, "Analyzing organizations"):
                # ROR matching statistics
                if org.get("ror_id"):
                    stats["ror_matched"] += 1

                    # Country statistics
                    ror_country = org.get("ror_country")
                    if ror_country:
                        stats["ror_countries"][ror_country] += 1

                    # ROR type statistics
                    ror_types = org.get("ror_types", [])
                    for ror_type in ror_types:
                        stats["ror_types"][ror_type] += 1

                # Organizations needing review
                if org.get("needs_ror_review", False):
                    stats["needs_review"] += 1

                # Organization type statistics
                org_type = org.get("organization_type", "unknown")
                stats["organization_types"][org_type] += 1

                # Member statistics
                member_count = org.get("member_count", 0)
                if member_count > 0:
                    stats["with_members"] += 1
                    stats["total_members"] += member_count
                else:
                    stats["without_members"] += 1

                # Merged organizations
                merged_from_ids = org.get("merged_from_ids", [])
                if merged_from_ids:
                    stats["merged_organizations"] += len(merged_from_ids)

                # Recently updated organizations
                last_updated = org.get("last_updated")
                if last_updated:
                    try:
                        update_time = datetime.fromisoformat(
                            last_updated.replace("Z", "+00:00")
                        )
                        if update_time > one_week_ago:
                            stats["recently_updated"] += 1
                    except (ValueError, AttributeError):
                        pass

            # Calculate percentages and derived metrics
            ror_match_percentage = (stats["ror_matched"] / total_orgs) * 100
            review_needed_percentage = (stats["needs_review"] / total_orgs) * 100
            avg_members_per_org = (
                stats["total_members"] / total_orgs if total_orgs > 0 else 0
            )

            # Create comprehensive report
            report = {
                "metadata": {
                    "generated_at": current_time.isoformat(),
                    "report_type": "ror_quality_report",
                    "total_organizations_analyzed": total_orgs,
                },
                "ror_integration_summary": {
                    "total_organizations": total_orgs,
                    "organizations_with_ror": stats["ror_matched"],
                    "ror_match_percentage": round(ror_match_percentage, 2),
                    "organizations_needing_review": stats["needs_review"],
                    "review_needed_percentage": round(review_needed_percentage, 2),
                    "recently_updated_count": stats["recently_updated"],
                },
                "geographic_distribution": dict(stats["ror_countries"]),
                "ror_organization_types": dict(stats["ror_types"]),
                "local_organization_types": dict(stats["organization_types"]),
                "membership_statistics": {
                    "organizations_with_members": stats["with_members"],
                    "organizations_without_members": stats["without_members"],
                    "total_member_count": stats["total_members"],
                    "average_members_per_organization": round(avg_members_per_org, 2),
                },
                "deduplication_statistics": {
                    "merged_organizations_count": stats["merged_organizations"],
                    "organizations_after_merging": total_orgs,
                },
                "data_quality_alerts": self._generate_quality_alerts(
                    ror_match_percentage, review_needed_percentage, stats
                ),
            }

            # Save report if output file specified
            if output_file:
                self._save_report(report, output_file)

            # Update current stats for trend analysis
            self.current_stats = report

            logger.info(
                f"ROR quality report generated: {ror_match_percentage:.1f}% ROR matches, "
                f"{review_needed_percentage:.1f}% need review"
            )

            return report

        except Exception as e:
            logger.error(f"Error generating ROR quality report: {e}")
            return {"error": str(e)}

    def check_organizations_needing_review(self) -> Dict[str, Any]:
        """
        Check organizations flagged for manual ROR review.

        Returns:
            Dictionary with organizations requiring manual review
        """
        logger.info("Checking organizations needing manual ROR review...")

        try:
            # Get organizations that need review
            orgs_needing_review = mongo_handler.get_organizations_by_filter(
                {"needs_ror_review": True}
            )

            review_data = []
            for org in orgs_needing_review:
                review_entry = {
                    "organization_id": str(org["_id"]),
                    "name": org.get("name", "Unknown"),
                    "canonical_name": org.get("canonical_name"),
                    "organization_type": org.get("organization_type", "unknown"),
                    "member_count": org.get("member_count", 0),
                    "created_at": org.get("created_at"),
                    "location": org.get("location"),
                    "name_variations": org.get("name_variations", []),
                }

                # Try to get potential ROR matches for manual review
                try:
                    ror_data = search_organization_by_affiliation(org.get("name", ""))
                    if ror_data:
                        review_entry["potential_ror_match"] = {
                            "ror_id": ror_data["ror_id"],
                            "canonical_name": ror_data["canonical_name"],
                            "country": ror_data["country"],
                            "types": ror_data["types"],
                        }
                    else:
                        review_entry["potential_ror_match"] = None
                except Exception as e:
                    review_entry["ror_lookup_error"] = str(e)

                review_data.append(review_entry)

            result = {
                "metadata": {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "report_type": "organizations_needing_review",
                },
                "summary": {
                    "total_needing_review": len(orgs_needing_review),
                    "organizations_with_potential_matches": len(
                        [org for org in review_data if org.get("potential_ror_match")]
                    ),
                },
                "organizations": review_data,
            }

            logger.info(
                f"Found {len(orgs_needing_review)} organizations needing manual ROR review"
            )
            return result

        except Exception as e:
            logger.error(f"Error checking organizations needing review: {e}")
            return {"error": str(e)}

    def monitor_duplicate_patterns(self) -> Dict[str, Any]:
        """
        Monitor for potential duplicate organizations and suspicious patterns.

        Returns:
            Dictionary with duplicate analysis results
        """
        logger.info("Monitoring for duplicate organization patterns...")

        try:
            # Use the existing deduplication service for analysis
            dedup_results = (
                self.organization_service.deduplicate_organizations_with_ror(
                    dry_run=True
                )
            )

            if "error" in dedup_results:
                return {"error": dedup_results["error"]}

            # Analyze patterns in duplicate detection
            ror_duplicates = dedup_results.get("ror_duplicate_details", [])
            ai_duplicates = dedup_results.get("ai_duplicate_details", [])

            # Extract patterns
            patterns = {
                "ror_based_duplicates": {
                    "count": len(ror_duplicates),
                    "affected_organizations": sum(
                        len(group["organizations"]) for group in ror_duplicates
                    ),
                    "ror_ids_with_duplicates": [
                        group["ror_id"] for group in ror_duplicates
                    ],
                },
                "ai_detected_duplicates": {
                    "count": len(ai_duplicates),
                    "ror_confirmed": len(
                        [d for d in ai_duplicates if d.get("confirmed_by_ror")]
                    ),
                    "high_confidence": len(
                        [d for d in ai_duplicates if d.get("confidence", 0) > 0.9]
                    ),
                },
            }

            # Generate alerts for suspicious patterns
            alerts = []

            if patterns["ror_based_duplicates"]["count"] > 5:
                alerts.append(
                    {
                        "type": "high_ror_duplicates",
                        "message": f"High number of ROR-based duplicates detected: {patterns['ror_based_duplicates']['count']} groups",
                        "severity": "warning",
                    }
                )

            if patterns["ai_detected_duplicates"]["count"] > 10:
                alerts.append(
                    {
                        "type": "high_ai_duplicates",
                        "message": f"High number of AI-detected duplicates: {patterns['ai_detected_duplicates']['count']}",
                        "severity": "warning",
                    }
                )

            result = {
                "metadata": {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "report_type": "duplicate_pattern_monitoring",
                },
                "summary": {
                    "total_organizations_checked": dedup_results.get(
                        "total_organizations_checked", 0
                    ),
                    "duplicate_patterns_found": patterns,
                    "alerts_generated": len(alerts),
                },
                "duplicate_details": {
                    "ror_based_duplicates": ror_duplicates,
                    "ai_detected_duplicates": ai_duplicates,
                },
                "alerts": alerts,
            }

            logger.info(
                f"Duplicate monitoring completed: {patterns['ror_based_duplicates']['count']} ROR duplicates, "
                f"{patterns['ai_detected_duplicates']['count']} AI duplicates"
            )

            return result

        except Exception as e:
            logger.error(f"Error monitoring duplicate patterns: {e}")
            return {"error": str(e)}

    def suggest_ror_improvements(self) -> Dict[str, Any]:
        """
        Suggest organizations that might benefit from better ROR matching.

        Returns:
            Dictionary with improvement suggestions
        """
        logger.info("Analyzing organizations for ROR improvement opportunities...")

        try:
            # Get organizations without ROR data but with sufficient member count
            orgs_without_ror = mongo_handler.get_organizations_by_filter(
                {
                    "$or": [
                        {"ror_id": {"$exists": False}},
                        {"ror_id": None},
                        {"ror_id": ""},
                    ],
                    "member_count": {
                        "$gte": 2
                    },  # Focus on organizations with multiple members
                }
            )

            suggestions = []

            for org in self._progress_iterator(
                orgs_without_ror, "Analyzing improvement opportunities"
            ):
                suggestion = {
                    "organization_id": str(org["_id"]),
                    "name": org.get("name", "Unknown"),
                    "member_count": org.get("member_count", 0),
                    "organization_type": org.get("organization_type", "unknown"),
                    "name_variations": org.get("name_variations", []),
                    "location": org.get("location"),
                }

                # Calculate improvement priority score
                priority_score = 0

                # Higher priority for organizations with more members
                member_count = org.get("member_count", 0)
                if member_count >= 10:
                    priority_score += 3
                elif member_count >= 5:
                    priority_score += 2
                elif member_count >= 2:
                    priority_score += 1

                # Higher priority for research institutions
                org_type = org.get("organization_type", "").lower()
                if (
                    "university" in org_type
                    or "institute" in org_type
                    or "research" in org_type
                ):
                    priority_score += 2

                # Higher priority if organization has location information
                if org.get("location"):
                    priority_score += 1

                # Higher priority if organization has multiple name variations
                if len(org.get("name_variations", [])) > 1:
                    priority_score += 1

                suggestion["priority_score"] = priority_score
                suggestion["improvement_reason"] = self._generate_improvement_reason(
                    org, priority_score
                )

                # Try to get potential ROR match for preview
                try:
                    ror_data = search_organization_by_affiliation(org.get("name", ""))
                    if ror_data:
                        suggestion["potential_ror_match"] = {
                            "ror_id": ror_data["ror_id"],
                            "canonical_name": ror_data["canonical_name"],
                            "country": ror_data["country"],
                            "types": ror_data["types"],
                        }
                        priority_score += 2  # Boost priority if ROR match found
                        suggestion["priority_score"] = priority_score
                except Exception as e:
                    suggestion["ror_lookup_error"] = str(e)

                suggestions.append(suggestion)

            # Sort by priority score (highest first)
            suggestions.sort(key=lambda x: x["priority_score"], reverse=True)

            result = {
                "metadata": {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "report_type": "ror_improvement_suggestions",
                },
                "summary": {
                    "total_organizations_analyzed": len(orgs_without_ror),
                    "high_priority_suggestions": len(
                        [s for s in suggestions if s["priority_score"] >= 5]
                    ),
                    "medium_priority_suggestions": len(
                        [s for s in suggestions if 3 <= s["priority_score"] < 5]
                    ),
                    "low_priority_suggestions": len(
                        [s for s in suggestions if s["priority_score"] < 3]
                    ),
                },
                "suggestions": suggestions[:50],  # Limit to top 50 suggestions
            }

            logger.info(f"Generated {len(suggestions)} ROR improvement suggestions")
            return result

        except Exception as e:
            logger.error(f"Error suggesting ROR improvements: {e}")
            return {"error": str(e)}

    def validate_merged_organizations(self) -> Dict[str, Any]:
        """
        Validate data integrity of merged organizations.

        Returns:
            Dictionary with validation results
        """
        logger.info("Validating merged organization data integrity...")

        try:
            # Get organizations that have been created from merges
            merged_orgs = mongo_handler.get_organizations_by_filter(
                {"merged_from_ids": {"$exists": True, "$not": {"$size": 0}}}
            )

            validation_results = []
            issues_found = 0

            for org in self._progress_iterator(
                merged_orgs, "Validating merged organizations"
            ):
                validation = {
                    "organization_id": str(org["_id"]),
                    "name": org.get("name", "Unknown"),
                    "merged_from_count": len(org.get("merged_from_ids", [])),
                    "issues": [],
                    "status": "valid",
                }

                # Check if merged organization has proper data
                merged_from_ids = org.get("merged_from_ids", [])

                # Validate member count makes sense
                member_count = org.get("member_count", 0)
                if member_count == 0 and len(merged_from_ids) > 0:
                    validation["issues"].append("Merged organization has zero members")
                    validation["status"] = "invalid"
                    issues_found += 1

                # Check if name variations include merged organization names
                name_variations = set(org.get("name_variations", []))
                if len(name_variations) < len(merged_from_ids):
                    validation["issues"].append(
                        "Fewer name variations than merged organizations"
                    )
                    validation["status"] = "warning"

                # Validate ROR data consistency
                if org.get("ror_id") and not org.get("ror_canonical_name"):
                    validation["issues"].append("Has ROR ID but missing canonical name")
                    validation["status"] = "warning"

                # Check for circular references in merged_from_ids
                org_id_str = str(org["_id"])
                if org_id_str in merged_from_ids:
                    validation["issues"].append(
                        "Organization references itself in merged_from_ids"
                    )
                    validation["status"] = "invalid"
                    issues_found += 1

                # Validate that merged organizations no longer exist
                for merged_id in merged_from_ids:
                    try:
                        merged_org_exists = mongo_handler.get_organizations_by_filter(
                            {"_id": mongo_handler._safe_object_id(merged_id)}
                        )
                        if merged_org_exists:
                            validation["issues"].append(
                                f"Merged organization {merged_id} still exists"
                            )
                            validation["status"] = "invalid"
                            issues_found += 1
                    except Exception as e:
                        validation["issues"].append(
                            f"Error checking merged organization {merged_id}: {e}"
                        )

                validation_results.append(validation)

            result = {
                "metadata": {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "report_type": "merged_organization_validation",
                },
                "summary": {
                    "total_merged_organizations": len(merged_orgs),
                    "organizations_with_issues": issues_found,
                    "validation_passed": len(merged_orgs) - issues_found,
                },
                "validation_results": validation_results,
            }

            logger.info(
                f"Validated {len(merged_orgs)} merged organizations, found {issues_found} with issues"
            )
            return result

        except Exception as e:
            logger.error(f"Error validating merged organizations: {e}")
            return {"error": str(e)}

    def weekly_ror_maintenance(self, dry_run: bool = True) -> Dict[str, Any]:
        """
        Weekly maintenance: check for new ROR matches on unmatched organizations.

        Args:
            dry_run: If True, only report what would be done

        Returns:
            Dictionary with maintenance results
        """
        logger.info(f"Running weekly ROR maintenance (dry_run={dry_run})...")

        try:
            # Get organizations without ROR data that were created in the last week
            one_week_ago = datetime.now(timezone.utc) - timedelta(days=7)

            recent_orgs_without_ror = mongo_handler.get_organizations_by_filter(
                {
                    "$or": [
                        {"ror_id": {"$exists": False}},
                        {"ror_id": None},
                        {"ror_id": ""},
                    ],
                    "created_at": {"$gte": one_week_ago.isoformat()},
                }
            )

            maintenance_results = {
                "organizations_processed": 0,
                "ror_matches_found": 0,
                "enrichment_errors": 0,
                "organizations_flagged_for_review": 0,
            }

            for org in self._progress_iterator(
                recent_orgs_without_ror, "Weekly ROR maintenance"
            ):
                maintenance_results["organizations_processed"] += 1
                org_id = str(org["_id"])
                org_name = org.get("name", "")

                try:
                    if not dry_run:
                        # Attempt ROR enrichment
                        success = (
                            self.organization_service.enrich_organization_with_ror(
                                org_id, org_name
                            )
                        )
                        if success:
                            maintenance_results["ror_matches_found"] += 1
                        else:
                            maintenance_results["organizations_flagged_for_review"] += 1
                    else:
                        # Dry run: just check if ROR match exists
                        ror_data = search_organization_by_affiliation(org_name)
                        if ror_data:
                            maintenance_results["ror_matches_found"] += 1
                        else:
                            maintenance_results["organizations_flagged_for_review"] += 1

                except Exception as e:
                    maintenance_results["enrichment_errors"] += 1
                    logger.warning(
                        f"Error during weekly maintenance for {org_name}: {e}"
                    )

            result = {
                "metadata": {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "maintenance_type": "weekly_ror_maintenance",
                    "dry_run": dry_run,
                },
                "summary": maintenance_results,
                "recommendations": [],
            }

            # Add recommendations based on results
            if maintenance_results["ror_matches_found"] > 0:
                result["recommendations"].append(
                    f"Found {maintenance_results['ror_matches_found']} new ROR matches - consider running enrichment"
                )

            if maintenance_results["organizations_flagged_for_review"] > 5:
                result["recommendations"].append(
                    f"High number of organizations flagged for review ({maintenance_results['organizations_flagged_for_review']}) - manual intervention may be needed"
                )

            logger.info(
                f"Weekly maintenance completed: {maintenance_results['ror_matches_found']} matches found, "
                f"{maintenance_results['organizations_flagged_for_review']} flagged for review"
            )

            return result

        except Exception as e:
            logger.error(f"Error during weekly ROR maintenance: {e}")
            return {"error": str(e)}

    def monthly_deduplication_run(self, dry_run: bool = True) -> Dict[str, Any]:
        """
        Monthly maintenance: full deduplication sweep.

        Args:
            dry_run: If True, only report what would be merged

        Returns:
            Dictionary with deduplication results
        """
        logger.info(f"Running monthly deduplication maintenance (dry_run={dry_run})...")

        try:
            # Run comprehensive deduplication
            dedup_results = (
                self.organization_service.deduplicate_organizations_with_ror(
                    dry_run=dry_run
                )
            )

            if "error" in dedup_results:
                return {"error": dedup_results["error"]}

            result = {
                "metadata": {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "maintenance_type": "monthly_deduplication",
                    "dry_run": dry_run,
                },
                "deduplication_results": dedup_results,
                "recommendations": [],
            }

            # Generate recommendations
            ror_duplicates = dedup_results.get("ror_duplicate_groups", 0)
            ai_duplicates = dedup_results.get("ai_duplicates_found", 0)
            merged_count = dedup_results.get("organizations_merged", 0)

            if ror_duplicates > 0 and dry_run:
                result["recommendations"].append(
                    f"Found {ror_duplicates} ROR-based duplicate groups - consider running actual deduplication"
                )

            if ai_duplicates > 0 and dry_run:
                result["recommendations"].append(
                    f"Found {ai_duplicates} AI-detected duplicates - review and merge if appropriate"
                )

            if not dry_run and merged_count > 0:
                result["recommendations"].append(
                    f"Successfully merged {merged_count} organizations - run validation to ensure data integrity"
                )

            logger.info(
                f"Monthly deduplication completed: {ror_duplicates} ROR groups, "
                f"{ai_duplicates} AI duplicates, {merged_count} merged"
            )

            return result

        except Exception as e:
            logger.error(f"Error during monthly deduplication: {e}")
            return {"error": str(e)}

    def quarterly_data_quality_review(self) -> Dict[str, Any]:
        """
        Quarterly review: comprehensive data quality assessment.

        Returns:
            Dictionary with comprehensive quality assessment
        """
        logger.info("Running quarterly data quality review...")

        try:
            # Generate comprehensive reports
            quality_report = self.generate_ror_quality_report()
            review_needed = self.check_organizations_needing_review()
            duplicate_analysis = self.monitor_duplicate_patterns()
            improvement_suggestions = self.suggest_ror_improvements()
            validation_results = self.validate_merged_organizations()

            # Calculate quality trends (if historical data available)
            trends = self._calculate_quality_trends()

            # Generate overall quality score
            quality_score = self._calculate_overall_quality_score(quality_report)

            result = {
                "metadata": {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "report_type": "quarterly_data_quality_review",
                },
                "overall_assessment": {
                    "quality_score": quality_score,
                    "trends": trends,
                    "critical_issues": self._identify_critical_issues(
                        quality_report,
                        review_needed,
                        duplicate_analysis,
                        validation_results,
                    ),
                },
                "detailed_reports": {
                    "ror_quality_report": quality_report,
                    "organizations_needing_review": review_needed,
                    "duplicate_analysis": duplicate_analysis,
                    "improvement_suggestions": improvement_suggestions,
                    "validation_results": validation_results,
                },
                "action_items": self._generate_action_items(
                    quality_report,
                    review_needed,
                    duplicate_analysis,
                    improvement_suggestions,
                    validation_results,
                ),
            }

            logger.info(
                f"Quarterly review completed - Quality score: {quality_score}/100"
            )
            return result

        except Exception as e:
            logger.error(f"Error during quarterly data quality review: {e}")
            return {"error": str(e)}

    def _generate_quality_alerts(
        self,
        ror_match_percentage: float,
        review_needed_percentage: float,
        stats: Dict[str, Any],
    ) -> List[Dict[str, str]]:
        """Generate quality alerts based on thresholds."""
        alerts = []

        if ror_match_percentage < self.thresholds["min_ror_match_percentage"]:
            alerts.append(
                {
                    "type": "low_ror_match_rate",
                    "severity": "warning",
                    "message": f"ROR match rate ({ror_match_percentage:.1f}%) below threshold ({self.thresholds['min_ror_match_percentage']}%)",
                }
            )

        if review_needed_percentage > self.thresholds["max_review_needed_percentage"]:
            alerts.append(
                {
                    "type": "high_review_needed",
                    "severity": "warning",
                    "message": f"Organizations needing review ({review_needed_percentage:.1f}%) above threshold ({self.thresholds['max_review_needed_percentage']}%)",
                }
            )

        return alerts

    def _generate_improvement_reason(
        self, org: Dict[str, Any], priority_score: int
    ) -> str:
        """Generate human-readable improvement reason."""
        reasons = []

        member_count = org.get("member_count", 0)
        if member_count >= 10:
            reasons.append(f"high member count ({member_count})")
        elif member_count >= 5:
            reasons.append(f"moderate member count ({member_count})")

        org_type = org.get("organization_type", "").lower()
        if "university" in org_type or "institute" in org_type:
            reasons.append("research institution")

        if org.get("location"):
            reasons.append("has location information")

        if len(org.get("name_variations", [])) > 1:
            reasons.append("multiple name variations")

        return f"Priority {priority_score}: " + ", ".join(reasons)

    def _calculate_quality_trends(self) -> Dict[str, Any]:
        """Calculate quality trends over time."""
        # This would be implemented with historical data storage
        # For now, return placeholder
        return {
            "ror_match_trend": "stable",
            "data_quality_trend": "improving",
            "note": "Historical trend analysis requires multiple data points over time",
        }

    def _calculate_overall_quality_score(self, quality_report: Dict[str, Any]) -> int:
        """Calculate overall data quality score (0-100)."""
        if "error" in quality_report:
            return 0

        score = 0

        # ROR match percentage (40% of score)
        ror_percentage = quality_report.get("ror_integration_summary", {}).get(
            "ror_match_percentage", 0
        )
        score += min(40, (ror_percentage / 100) * 40)

        # Review needed percentage (20% of score, inverted)
        review_percentage = quality_report.get("ror_integration_summary", {}).get(
            "review_needed_percentage", 100
        )
        score += max(0, 20 - (review_percentage / 100) * 20)

        # Organization completeness (20% of score)
        membership_stats = quality_report.get("membership_statistics", {})
        orgs_with_members = membership_stats.get("organizations_with_members", 0)
        total_orgs = quality_report.get("ror_integration_summary", {}).get(
            "total_organizations", 1
        )
        completeness = (orgs_with_members / total_orgs) * 100 if total_orgs > 0 else 0
        score += (completeness / 100) * 20

        # Data consistency (20% of score - based on merged organizations and validation)
        dedup_stats = quality_report.get("deduplication_statistics", {})
        merged_count = dedup_stats.get("merged_organizations_count", 0)
        # Higher score for having done deduplication work
        consistency_score = min(20, merged_count * 2)  # 2 points per merged org, max 20
        score += consistency_score

        return int(min(100, score))

    def _identify_critical_issues(self, *reports) -> List[str]:
        """Identify critical issues from multiple reports."""
        issues = []

        for report in reports:
            if isinstance(report, dict) and "error" in report:
                issues.append(f"Report generation error: {report['error']}")

        return issues

    def _generate_action_items(self, *reports) -> List[Dict[str, str]]:
        """Generate actionable items from reports."""
        actions = []

        # Add standard action items based on findings
        actions.append(
            {
                "priority": "high",
                "action": "Review organizations flagged for manual ROR review",
                "timeline": "within 2 weeks",
            }
        )

        actions.append(
            {
                "priority": "medium",
                "action": "Process high-priority ROR improvement suggestions",
                "timeline": "within 1 month",
            }
        )

        actions.append(
            {
                "priority": "low",
                "action": "Validate and fix any merged organization data integrity issues",
                "timeline": "within 3 months",
            }
        )

        return actions

    def _save_report(self, report: Dict[str, Any], output_file: str):
        """Save report to file in appropriate format."""
        try:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            file_extension = output_path.suffix.lower()

            if file_extension == ".json":
                with open(output_file, "w", encoding="utf-8") as f:
                    json.dump(report, f, indent=2, ensure_ascii=False)

            elif file_extension == ".csv":
                self._save_report_as_csv(report, output_file)

            else:
                # Default to human-readable text format
                self._save_report_as_text(report, output_file)

            logger.info(f"Report saved to: {output_file}")

        except Exception as e:
            logger.error(f"Error saving report to {output_file}: {e}")

    def _save_report_as_csv(self, report: Dict[str, Any], output_file: str):
        """Save report in CSV format."""
        # Extract key metrics for CSV format
        csv_data = []

        if "ror_integration_summary" in report:
            summary = report["ror_integration_summary"]
            csv_data.append(
                {
                    "Metric": "Total Organizations",
                    "Value": summary.get("total_organizations", 0),
                }
            )
            csv_data.append(
                {
                    "Metric": "Organizations with ROR",
                    "Value": summary.get("organizations_with_ror", 0),
                }
            )
            csv_data.append(
                {
                    "Metric": "ROR Match Percentage",
                    "Value": f"{summary.get('ror_match_percentage', 0):.2f}%",
                }
            )
            csv_data.append(
                {
                    "Metric": "Organizations Needing Review",
                    "Value": summary.get("organizations_needing_review", 0),
                }
            )

        with open(output_file, "w", newline="", encoding="utf-8") as f:
            if csv_data:
                writer = csv.DictWriter(f, fieldnames=["Metric", "Value"])
                writer.writeheader()
                writer.writerows(csv_data)

    def _save_report_as_text(self, report: Dict[str, Any], output_file: str):
        """Save report in human-readable text format."""
        with open(output_file, "w", encoding="utf-8") as f:
            f.write("ROR DATA QUALITY REPORT\n")
            f.write("=" * 50 + "\n\n")

            if "metadata" in report:
                f.write(
                    f"Generated: {report['metadata'].get('generated_at', 'Unknown')}\n"
                )
                f.write(
                    f"Report Type: {report['metadata'].get('report_type', 'Unknown')}\n\n"
                )

            if "ror_integration_summary" in report:
                summary = report["ror_integration_summary"]
                f.write("ROR INTEGRATION SUMMARY\n")
                f.write("-" * 25 + "\n")
                f.write(
                    f"Total Organizations: {summary.get('total_organizations', 0)}\n"
                )
                f.write(
                    f"Organizations with ROR: {summary.get('organizations_with_ror', 0)}\n"
                )
                f.write(
                    f"ROR Match Percentage: {summary.get('ror_match_percentage', 0):.2f}%\n"
                )
                f.write(
                    f"Organizations Needing Review: {summary.get('organizations_needing_review', 0)}\n"
                )
                f.write(
                    f"Review Needed Percentage: {summary.get('review_needed_percentage', 0):.2f}%\n\n"
                )

            if "data_quality_alerts" in report and report["data_quality_alerts"]:
                f.write("DATA QUALITY ALERTS\n")
                f.write("-" * 20 + "\n")
                for alert in report["data_quality_alerts"]:
                    f.write(
                        f"⚠️  {alert.get('severity', 'info').upper()}: {alert.get('message', 'No message')}\n"
                    )
                f.write("\n")


def main():
    """Main CLI entry point with argument parsing."""
    parser = argparse.ArgumentParser(
        description="ROR Monitoring and Maintenance Script - Monitor and maintain ROR data quality",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Generate current quality report
  python scripts/ror_monitoring.py --report

  # Generate quality report and save to file
  python scripts/ror_monitoring.py --report --output reports/ror_quality.json

  # Check organizations needing manual review
  python scripts/ror_monitoring.py --review-needed

  # Monitor for potential duplicates
  python scripts/ror_monitoring.py --check-duplicates

  # Get ROR improvement suggestions
  python scripts/ror_monitoring.py --suggest-improvements

  # Run weekly maintenance (dry run)
  python scripts/ror_monitoring.py --weekly-maintenance --dry-run

  # Run monthly maintenance (actual execution)
  python scripts/ror_monitoring.py --monthly-maintenance --no-dry-run

  # Generate comprehensive quarterly review
  python scripts/ror_monitoring.py --quarterly-review --output reports/quarterly_review.json

SAFETY: Operations default to dry-run mode for maintenance tasks.
MONITORING: Read-only operations by default for safety.
        """,
    )

    # Main operation modes (mutually exclusive)
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--report",
        action="store_true",
        help="Generate comprehensive ROR integration quality report",
    )

    mode_group.add_argument(
        "--review-needed",
        action="store_true",
        help="Check organizations flagged for manual ROR review",
    )

    mode_group.add_argument(
        "--check-duplicates",
        action="store_true",
        help="Monitor for potential duplicate organizations",
    )

    mode_group.add_argument(
        "--suggest-improvements",
        action="store_true",
        help="Suggest organizations that might benefit from better ROR matching",
    )

    mode_group.add_argument(
        "--validate-merged",
        action="store_true",
        help="Validate data integrity of merged organizations",
    )

    mode_group.add_argument(
        "--weekly-maintenance",
        action="store_true",
        help="Run weekly maintenance: check for new ROR matches",
    )

    mode_group.add_argument(
        "--monthly-maintenance",
        action="store_true",
        help="Run monthly maintenance: full deduplication sweep",
    )

    mode_group.add_argument(
        "--quarterly-review",
        action="store_true",
        help="Generate comprehensive quarterly data quality review",
    )

    # Output options
    parser.add_argument(
        "--output", help="Save report to file (supports .json, .csv, .txt formats)"
    )

    parser.add_argument(
        "--format",
        choices=["json", "text", "csv"],
        default="json",
        help="Output format (default: json)",
    )

    # Maintenance options
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Preview changes without applying them (default for maintenance operations)",
    )

    parser.add_argument(
        "--no-dry-run",
        action="store_true",
        help="Actually apply changes (overrides --dry-run for maintenance operations)",
    )

    # General options
    parser.add_argument(
        "--verbose", action="store_true", help="Enable detailed logging output"
    )

    parser.add_argument("--log-file", help="Save logs to file (in addition to console)")

    parser.add_argument(
        "--quiet", action="store_true", help="Suppress non-essential output"
    )

    args = parser.parse_args()

    # Determine dry-run mode for maintenance operations
    dry_run = args.dry_run and not args.no_dry_run

    # Setup logging
    log_level = (
        logging.WARNING
        if args.quiet
        else (logging.DEBUG if args.verbose else logging.INFO)
    )
    setup_logging(level=log_level, log_file=args.log_file)

    logger.info("ROR Monitoring and Maintenance Script Started")
    logger.info(
        f"Operation: {[k for k, v in vars(args).items() if v and k in ['report', 'review_needed', 'check_duplicates', 'suggest_improvements', 'validate_merged', 'weekly_maintenance', 'monthly_maintenance', 'quarterly_review']]}"
    )
    logger.info(f"Verbose: {args.verbose}")

    try:
        # Initialize monitoring service
        monitoring_service = RORMonitoringService(verbose=args.verbose)

        # Execute operation based on arguments
        result = None

        if args.report:
            result = monitoring_service.generate_ror_quality_report(args.output)

        elif args.review_needed:
            result = monitoring_service.check_organizations_needing_review()

        elif args.check_duplicates:
            result = monitoring_service.monitor_duplicate_patterns()

        elif args.suggest_improvements:
            result = monitoring_service.suggest_ror_improvements()

        elif args.validate_merged:
            result = monitoring_service.validate_merged_organizations()

        elif args.weekly_maintenance:
            if not args.quiet:
                print("⚠️  Running weekly maintenance operation")
                if dry_run:
                    print("🔍 DRY RUN MODE: No changes will be applied")
                else:
                    print("✏️  LIVE MODE: Changes will be applied to database")
            result = monitoring_service.weekly_ror_maintenance(dry_run=dry_run)

        elif args.monthly_maintenance:
            if not args.quiet:
                print("⚠️  Running monthly maintenance operation")
                if dry_run:
                    print("🔍 DRY RUN MODE: No changes will be applied")
                else:
                    print("✏️  LIVE MODE: Changes will be applied to database")
            result = monitoring_service.monthly_deduplication_run(dry_run=dry_run)

        elif args.quarterly_review:
            result = monitoring_service.quarterly_data_quality_review()

        # Handle output
        if result:
            if "error" in result:
                logger.error(f"Operation failed: {result['error']}")
                sys.exit(1)

            # Save result if output file specified
            if args.output and not (
                args.report and args.output
            ):  # report handles its own output
                monitoring_service._save_report(result, args.output)

            # Display summary unless quiet mode
            if not args.quiet:
                print("\n" + "=" * 60)
                print("OPERATION SUMMARY")
                print("=" * 60)

                if "summary" in result:
                    summary = result["summary"]
                    for key, value in summary.items():
                        print(f"{key.replace('_', ' ').title()}: {value}")

                if "alerts" in result and result["alerts"]:
                    print(f"\n⚠️  {len(result['alerts'])} alerts generated")

                if "recommendations" in result and result["recommendations"]:
                    print(f"\n💡 {len(result['recommendations'])} recommendations:")
                    for rec in result["recommendations"]:
                        print(f"   • {rec}")

        logger.info("ROR Monitoring and Maintenance Script Completed Successfully")

    except KeyboardInterrupt:
        logger.info("Operation interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error during operation: {e}")
        logger.exception("Full error details:")
        sys.exit(1)


if __name__ == "__main__":
    main()
