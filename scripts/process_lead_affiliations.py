#!/usr/bin/env python3
"""
Lead Affiliation Batch Processing Script - Enhanced User Experience

This script provides comprehensive batch processing capabilities for processing
lead affiliations using the AffiliationProcessingService. It handles the complete
workflow of parsing affiliations, creating organization records, and linking
leads to their organizations.

Enhanced Features:
- Human-readable output with structured information display
- Debug mode with detailed AI processing insights and limitations
- Real-time progress indicators and live statistics
- Multiple output modes: default, verbose, debug, quiet
- Visual hierarchy with clear sections and formatting
- Performance metrics and cache effectiveness reporting
- AI decision tracking with confidence scores
- Enhanced error context and troubleshooting information

Usage:
    # Clean, human-readable output (default mode)
    python scripts/process_lead_affiliations.py --dry-run --limit 100

    # Debug mode with detailed AI processing insights
    python scripts/process_lead_affiliations.py --debug --dry-run --limit 10

    # Quiet mode for automated environments
    python scripts/process_lead_affiliations.py --quiet --no-dry-run

    # Verbose mode with detailed but organized output
    python scripts/process_lead_affiliations.py --verbose --dry-run

Safety: Script defaults to dry-run mode for safety. Use --no-dry-run to apply changes.
"""

import argparse
import json
import logging
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

# Add src directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.services.affiliation_processing import AffiliationProcessingService
from src.shared import mongo_handler
from src.shared.logging_setup import log_with_context, set_correlation_id, setup_logging

# Try to import tqdm for progress bars, fall back to basic progress if not available
try:
    from tqdm import tqdm

    TQDM_AVAILABLE = True
except ImportError:
    tqdm = None  # Explicitly set to None to avoid unbound variable warnings
    TQDM_AVAILABLE = False

# Try to import colorama for cross-platform colored output
try:
    import colorama

    colorama.init(autoreset=True)  # Automatically reset colors after each print
    COLORAMA_AVAILABLE = True
    # Use colorama constants
    COLORS = {
        "RED": colorama.Fore.RED,
        "GREEN": colorama.Fore.GREEN,
        "YELLOW": colorama.Fore.YELLOW,
        "BLUE": colorama.Fore.BLUE,
        "MAGENTA": colorama.Fore.MAGENTA,
        "CYAN": colorama.Fore.CYAN,
        "WHITE": colorama.Fore.WHITE,
        "BRIGHT": colorama.Style.BRIGHT,
        "DIM": colorama.Style.DIM,
        "RESET": colorama.Style.RESET_ALL,
    }
except ImportError:
    # Fallback color constants if colorama is not available
    COLORAMA_AVAILABLE = False
    COLORS = {
        "RED": "",
        "GREEN": "",
        "YELLOW": "",
        "BLUE": "",
        "MAGENTA": "",
        "CYAN": "",
        "WHITE": "",
        "BRIGHT": "",
        "DIM": "",
        "RESET": "",
    }

# Constants for output formatting
TERMINAL_WIDTH = min(shutil.get_terminal_size().columns, 100)
SECTION_SEPARATOR = "═" * TERMINAL_WIDTH
SUBSECTION_SEPARATOR = "─" * TERMINAL_WIDTH


class OutputFormatter:
    """Handles formatted output for different verbosity modes."""

    def __init__(self, mode: str = "default", use_color: bool = True):
        """
        Initialize output formatter.

        Args:
            mode: Output mode - "default", "verbose", "debug", or "quiet"
            use_color: Whether to use colored output
        """
        self.mode = mode
        self.use_color = use_color and COLORAMA_AVAILABLE

    def _colorize(self, text: str, color: str) -> str:
        """Apply color to text if colors are enabled."""
        if not self.use_color:
            return text
        return f"{COLORS.get(color, '')}{text}{COLORS['RESET']}"

    def section_header(self, title: str, emoji: str = "") -> str:
        """Format a major section header."""
        if self.mode == "quiet":
            return ""

        header = f"\n{SECTION_SEPARATOR}\n"
        header += f"{emoji} {title}\n" if emoji else f"{title}\n"
        header += f"{SECTION_SEPARATOR}\n"

        return self._colorize(header, "CYAN")

    def subsection_header(self, title: str, emoji: str = "") -> str:
        """Format a subsection header."""
        if self.mode == "quiet":
            return ""

        header = f"\n{emoji} {title}\n" if emoji else f"\n{title}\n"
        return self._colorize(header, "YELLOW")

    def info_line(self, label: str, value: Union[str, int], indent: int = 0) -> str:
        """Format an information line."""
        if self.mode == "quiet":
            return ""

        prefix = "  " * indent + "├─ "
        line = f"{prefix}{label}: {value}\n"
        return line

    def success(self, message: str) -> str:
        """Format a success message."""
        if self.mode == "quiet":
            return ""
        return self._colorize(f"✅ {message}\n", "GREEN")

    def warning(self, message: str) -> str:
        """Format a warning message."""
        if self.mode == "quiet":
            return ""
        return self._colorize(f"⚠️  {message}\n", "YELLOW")

    def error(self, message: str) -> str:
        """Format an error message."""
        return self._colorize(f"❌ {message}\n", "RED")

    def debug_info(self, message: str, data: Any = None) -> str:
        """Format debug information (only shown in debug mode)."""
        if self.mode != "debug":
            return ""

        output = self._colorize(f"🔍 DEBUG: {message}\n", "MAGENTA")
        if data is not None:
            if isinstance(data, dict):
                for key, value in data.items():
                    output += f"    {key}: {value}\n"
            else:
                output += f"    {data}\n"
        return output

    def progress_update(
        self,
        current: int,
        total: int,
        item_name: str = "items",
        rate: Optional[float] = None,
    ) -> str:
        """Format a progress update."""
        if self.mode == "quiet":
            return ""

        percentage = (current / total * 100) if total > 0 else 0
        bar_length = 20
        filled_length = int(bar_length * current // total) if total > 0 else 0
        bar = "█" * filled_length + "░" * (bar_length - filled_length)

        progress_line = f"├─ Progress: [{bar}] {current}/{total} ({percentage:.1f}%)"

        if rate is not None:
            progress_line += f" - {rate:.1f} {item_name}/sec"

        return progress_line + "\n"


class DebugInfoCollector:
    """Collects and formats debug information for troubleshooting."""

    def __init__(self):
        self.ai_decisions = []
        self.performance_metrics = {}
        self.limitations = []
        self.processing_details = []

    def add_ai_decision(
        self,
        decision_type: str,
        input_data: str,
        output_data: Any,
        confidence: float,
        reasoning: str = "",
    ):
        """Record an AI decision for debug output."""
        self.ai_decisions.append(
            {
                "type": decision_type,
                "input": input_data[:200] + "..."
                if len(input_data) > 200
                else input_data,
                "output": str(output_data)[:200] + "..."
                if len(str(output_data)) > 200
                else str(output_data),
                "confidence": confidence,
                "reasoning": reasoning,
                "timestamp": datetime.now().isoformat(),
            }
        )

    def add_performance_metric(
        self, metric_name: str, value: Union[int, float], unit: str = ""
    ):
        """Record a performance metric."""
        self.performance_metrics[metric_name] = {"value": value, "unit": unit}

    def add_limitation(self, limitation_type: str, description: str, impact: str = ""):
        """Record a system limitation or issue."""
        self.limitations.append(
            {
                "type": limitation_type,
                "description": description,
                "impact": impact,
                "timestamp": datetime.now().isoformat(),
            }
        )

    def add_processing_detail(self, step: str, details: Dict[str, Any]):
        """Record detailed processing information."""
        self.processing_details.append(
            {"step": step, "details": details, "timestamp": datetime.now().isoformat()}
        )

    def format_debug_report(self, formatter: OutputFormatter) -> str:
        """Format collected debug information for output."""
        if formatter.mode != "debug":
            return ""

        report = formatter.subsection_header("🔍 DEBUG INFORMATION", "")

        # AI Decisions
        if self.ai_decisions:
            report += formatter.debug_info(
                "AI Decisions Made", f"Total: {len(self.ai_decisions)}"
            )
            for i, decision in enumerate(self.ai_decisions[-5:], 1):  # Show last 5
                report += formatter.debug_info(
                    f"Decision {i}: {decision['type']}",
                    {
                        "Input": decision["input"],
                        "Output": decision["output"],
                        "Confidence": f"{decision['confidence']:.3f}",
                        "Reasoning": decision["reasoning"] or "No reasoning provided",
                    },
                )

        # Performance Metrics
        if self.performance_metrics:
            report += formatter.debug_info("Performance Metrics")
            for metric, data in self.performance_metrics.items():
                report += formatter.debug_info(
                    f"{metric}: {data['value']} {data['unit']}"
                )

        # Limitations
        if self.limitations:
            report += formatter.debug_info(
                "System Limitations & Issues", f"Total: {len(self.limitations)}"
            )
            for limitation in self.limitations[-3:]:  # Show last 3
                report += formatter.debug_info(
                    f"{limitation['type']}: {limitation['description']}",
                    {"Impact": limitation["impact"]} if limitation["impact"] else None,
                )

        # Processing Details
        if self.processing_details:
            report += formatter.debug_info(
                "Processing Steps", f"Total: {len(self.processing_details)}"
            )
            for detail in self.processing_details[-3:]:  # Show last 3
                report += formatter.debug_info(
                    f"Step: {detail['step']}", detail["details"]
                )

        return report


logger = logging.getLogger(__name__)


class AffiliationBatchProcessor:
    """Handles batch processing of lead affiliations."""

    def __init__(
        self,
        batch_size: int = 100,
        dry_run: bool = True,
        verbose: bool = False,
        debug: bool = False,
        quiet: bool = False,
        limit: Optional[int] = None,
        resume_from: Optional[str] = None,
        force_reprocess: bool = False,
        processed_after: Optional[str] = None,
    ):
        """
        Initialize the affiliation batch processor.

        Args:
            batch_size: Number of leads to process per batch
            dry_run: If True, preview changes without applying them
            verbose: Enable detailed logging output
            debug: Enable debug mode with comprehensive processing insights
            quiet: Enable quiet mode with minimal output
            limit: Process only N leads (for testing)
            resume_from: Resume processing from a specific lead ID
            force_reprocess: If True, reprocess leads even if already processed
            processed_after: Process only leads processed after this date (YYYY-MM-DD)
        """
        self.batch_size = batch_size
        self.dry_run = dry_run
        self.verbose = verbose
        self.debug = debug
        self.quiet = quiet
        self.limit = limit
        self.resume_from = resume_from
        self.force_reprocess = force_reprocess
        self.processed_after = processed_after
        self.affiliation_service = AffiliationProcessingService()

        # Enhanced statistics tracking
        self.stats = {
            "total_leads_found": 0,
            "total_leads_processed": 0,
            "total_affiliations_processed": 0,
            "total_organizations_created": 0,
            "total_organizations_matched": 0,
            "total_links_created": 0,
            "total_migrations_performed": 0,
            "total_errors": 0,
            "total_skipped": 0,
            "total_already_processed": 0,
            "total_newly_processed": 0,
            "batches_processed": 0,
            "processing_time": 0.0,
            "average_time_per_lead": 0.0,
            "leads_per_second": 0.0,
            "cache_hit_rate": 0.0,
            "ai_confidence_avg": 0.0,
            "low_confidence_count": 0,
            "processing_mode": "dry_run" if dry_run else "live",
        }

        # Detailed tracking for reporting
        self.processed_leads = []
        self.error_leads = []
        self.skipped_leads = []
        self.batch_reports = []

        # Initialize additional attributes
        self.debug_collector = DebugInfoCollector()
        # Set formatter mode based on parameters
        if self.quiet:
            formatter_mode = "quiet"
        elif self.debug:
            formatter_mode = "debug"
        elif self.verbose:
            formatter_mode = "verbose"
        else:
            formatter_mode = "default"

        self.formatter = OutputFormatter(mode=formatter_mode)
        self.cache_hits = 0
        self.cache_misses = 0

        # Log initialization with enhanced formatting
        if not self.quiet:
            init_msg = f"Enhanced AffiliationBatchProcessor initialized"
            logger.info(init_msg)
            if self.debug:
                self.debug_collector.add_processing_detail(
                    "initialization",
                    {
                        "batch_size": batch_size,
                        "dry_run": dry_run,
                        "limit": limit,
                        "resume_from": resume_from,
                        "force_reprocess": force_reprocess,
                    },
                )

    def _display_processing_overview(self, leads: List[Dict[str, Any]]) -> None:
        """Display enhanced processing overview with human-readable formatting."""
        if self.quiet:
            return

        # Header
        mode_text = "SAFE MODE" if not self.force_reprocess else "FORCE REPROCESS"
        header = self.formatter.section_header(
            f"AFFILIATION PROCESSING - {mode_text}", "🔄"
        )
        print(header, end="")

        # Processing Overview
        overview = self.formatter.subsection_header("PROCESSING OVERVIEW", "📊")
        print(overview, end="")

        total_leads = len(leads)
        already_processed = self._count_already_processed_leads()
        new_leads = total_leads - already_processed
        estimated_time = self._estimate_processing_time(new_leads)

        print(self.formatter.info_line("Total leads found", f"{total_leads:,}"))
        if already_processed > 0:
            print(
                self.formatter.info_line(
                    "Already processed", f"{already_processed:,} (will skip)"
                )
            )
        print(self.formatter.info_line("New leads to process", f"{new_leads:,}"))
        if estimated_time:
            print(self.formatter.info_line("Estimated time", estimated_time))

        # Debug information
        if self.debug:
            debug_info = {
                "batch_size": self.batch_size,
                "dry_run_mode": self.dry_run,
                "processing_threshold": self.affiliation_service.confidence_threshold,
                "cache_enabled": True,
                "ai_model_used": "gemini",
            }
            self.debug_collector.add_processing_detail("overview_display", debug_info)

    def _count_already_processed_leads(self) -> int:
        """Count leads that have already been processed."""
        if self.force_reprocess:
            return 0

        try:
            # Query to count processed leads
            processed_query = {
                "$or": [
                    {"affiliations": {"$exists": True, "$not": {"$size": 0}}},
                    {"affiliation": {"$exists": True, "$ne": None, "$ne": ""}},
                ],
                "affiliation_processed": {"$exists": True},
            }

            processed_leads = mongo_handler.get_leads_by_filter(processed_query)
            return len(processed_leads)
        except Exception as e:
            logger.warning(f"Could not count processed leads: {e}")
            return 0

    def _estimate_processing_time(self, lead_count: int) -> Optional[str]:
        """Estimate processing time based on lead count and historical data."""
        if lead_count == 0:
            return None

        # Base estimate: ~2-5 seconds per lead depending on complexity
        avg_time_per_lead = 3.5 if not self.dry_run else 0.5
        total_seconds = lead_count * avg_time_per_lead

        if total_seconds < 60:
            return f"~{int(total_seconds)} seconds"
        elif total_seconds < 3600:
            return f"~{int(total_seconds / 60)} minutes"
        else:
            hours = int(total_seconds / 3600)
            minutes = int((total_seconds % 3600) / 60)
            return f"~{hours}h {minutes}m"

    def _display_real_time_status(
        self, current_lead: Dict[str, Any], progress: Dict[str, int]
    ) -> None:
        """Display real-time processing status with live updates."""
        if self.quiet:
            return

        lead_name = current_lead.get("name", "Unknown")
        lead_title = current_lead.get("current_title", "")
        affiliation_preview = self._get_affiliation_preview(current_lead)

        # Current processing status
        status = self.formatter.subsection_header("PROCESSING STATUS", "🏃")
        print(f"\r{status}", end="")

        print(self.formatter.info_line("Current", f"{lead_name} ({lead_title})"))
        if affiliation_preview:
            print(self.formatter.info_line("Affiliation", f'"{affiliation_preview}"'))

        # Progress bar
        total = progress["total"]
        current = progress["current"]
        rate = progress.get("rate", 0)

        if total > 0:
            progress_display = self.formatter.progress_update(
                current, total, "leads", rate
            )
            print(progress_display, end="")

    def _get_affiliation_preview(self, lead: Dict[str, Any]) -> str:
        """Get a preview of the lead's affiliation for display."""
        # Check for array format first
        if lead.get("affiliations") and isinstance(lead["affiliations"], list):
            affiliation = lead["affiliations"][0] if lead["affiliations"] else ""
        # Check for legacy single affiliation
        elif lead.get("affiliation") and isinstance(lead["affiliation"], str):
            affiliation = lead["affiliation"]
        else:
            return "No affiliation found"

        # Truncate for display
        if len(affiliation) > 60:
            return affiliation[:57] + "..."
        return affiliation

    def _display_live_statistics(self) -> None:
        """Display live statistics during processing."""
        if self.quiet:
            return

        stats_header = self.formatter.subsection_header("LIVE STATISTICS", "📈")
        print(stats_header, end="")

        # Processing counts
        print(
            self.formatter.info_line(
                "Processed",
                f"{self.stats['total_leads_processed']} | Skipped: {self.stats['total_skipped']} | Errors: {self.stats['total_errors']}",
            )
        )
        print(
            self.formatter.info_line(
                "Organizations",
                f"Created {self.stats['total_organizations_created']} | Matched {self.stats['total_organizations_matched']}",
            )
        )

        # Performance metrics
        if (
            self.stats["total_leads_processed"] > 0
            and self.stats["processing_time"] > 0
        ):
            cache_hit_rate = (
                self.cache_hits / max(self.cache_hits + self.cache_misses, 1)
            ) * 100
            avg_time = (
                self.stats["processing_time"] / self.stats["total_leads_processed"]
            )
            print(
                self.formatter.info_line(
                    "Cache hits",
                    f"{self.cache_hits}/{self.cache_hits + self.cache_misses} ({cache_hit_rate:.1f}%) | Avg time: {avg_time:.1f}s/lead",
                )
            )

        # Success rate
        if self.stats["total_leads_found"] > 0:
            success_rate = (
                (self.stats["total_leads_processed"] - self.stats["total_errors"])
                / self.stats["total_leads_found"]
            ) * 100
            print(self.formatter.info_line("Success rate", f"{success_rate:.1f}%"))

    def _enhanced_progress_iterator(self, items: List[Any], desc: str = "Processing"):
        """Enhanced progress iterator with real-time updates and debug info."""
        total = len(items)

        for i, item in enumerate(items, 1):
            # Update progress info
            progress_info = {
                "current": i,
                "total": total,
                "rate": self.stats.get("leads_per_second", 0),
            }

            # Display real-time status for current item
            if not self.quiet and hasattr(item, "get"):
                self._display_real_time_status(item, progress_info)

            # Yield the item for processing
            yield item

            # Update live statistics periodically
            if i % 5 == 0 or i == total:  # Update every 5 items or at the end
                self._display_live_statistics()

    def _progress_iterator(self, items: List[Any], desc: str = "Processing"):
        """Create progress iterator with tqdm if available, else basic progress."""
        if TQDM_AVAILABLE and self.verbose and tqdm is not None:
            # FIX: Yield items from tqdm iterator instead of returning tqdm object directly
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

    def _get_leads_with_affiliations(self) -> List[Dict[str, Any]]:
        """
        Get leads that have affiliation data and need processing.

        Returns:
            List of lead documents with affiliations
        """
        try:
            # Build query filter for leads with affiliations - use Dict[str, Any] typing
            query_filter: Dict[str, Any] = {
                "$or": [
                    # Leads with new array format
                    {"affiliations": {"$exists": True, "$not": {"$size": 0}}},
                    # Leads with legacy single affiliation field
                    {"affiliation": {"$exists": True, "$ne": None, "$ne": ""}},
                ]
            }

            # Add processing state filter unless force reprocess is enabled
            if not self.force_reprocess:
                # Only include leads that haven't been processed yet
                query_filter["affiliation_processed"] = {"$exists": False}

            # Add processed-after filter if specified
            if self.processed_after:
                try:
                    processed_after_date = datetime.fromisoformat(
                        self.processed_after
                    ).replace(tzinfo=timezone.utc)
                    if self.force_reprocess:
                        # Only reprocess leads processed after the specified date
                        query_filter["affiliation_processed"] = {
                            "$gte": processed_after_date
                        }
                    else:
                        logger.warning(
                            "--processed-after is only valid with --force-reprocess"
                        )
                except ValueError:
                    logger.error(
                        f"Invalid date format for --processed-after: {self.processed_after}"
                    )
                    return []

            # Add resume functionality
            if self.resume_from:
                try:
                    resume_object_id = mongo_handler._safe_object_id(self.resume_from)
                    if resume_object_id:
                        query_filter["_id"] = {"$gte": resume_object_id}
                        logger.info(
                            f"Resuming processing from lead ID: {self.resume_from}"
                        )
                    else:
                        logger.error(
                            f"Invalid resume_from ID format: {self.resume_from}"
                        )
                        return []
                except Exception as e:
                    logger.error(f"Error processing resume_from ID: {e}")
                    return []

            # Get leads with affiliations
            leads = mongo_handler.get_leads_by_filter(query_filter)

            # Apply limit if specified
            if self.limit:
                leads = leads[: self.limit]

            self.stats["total_leads_found"] = len(leads)
            logger.info(f"Found {len(leads)} leads with affiliations to process")

            return leads

        except Exception as e:
            logger.error(f"Error finding leads with affiliations: {e}")
            return []

    def _process_batch(
        self, batch_leads: List[Dict[str, Any]], batch_number: int
    ) -> Dict[str, Any]:
        """
        Process a single batch of leads.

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
            "affiliations_processed": 0,
            "organizations_created": 0,
            "organizations_matched": 0,
            "links_created": 0,
            "migrations_performed": 0,
            "errors": 0,
            "skipped": 0,
            "already_processed": 0,
            "newly_processed": 0,
            "processing_time": 0.0,
        }

        batch_start_time = time.time()

        # Set correlation ID for this batch
        batch_correlation_id = f"affiliation_batch_{batch_number}_{int(time.time())}"
        set_correlation_id(batch_correlation_id)

        log_with_context(
            logger,
            logging.INFO,
            f"Starting batch {batch_number} with {len(batch_leads)} leads",
            operation="process_batch",
            batch_number=batch_number,
            count=len(batch_leads),
        )

        # Process each lead in the batch
        for lead in self._progress_iterator(batch_leads, f"Batch {batch_number}"):
            lead_id = str(lead["_id"])
            lead_name = lead.get("name", "Unknown")

            try:
                # Check if lead is already processed (safety check)
                if (
                    not self.force_reprocess
                    and self.affiliation_service.is_lead_processed(lead_id)
                ):
                    batch_stats["already_processed"] += 1
                    batch_stats["skipped"] += 1

                    # Track for reporting
                    self.skipped_leads.append(
                        {
                            "lead_id": lead_id,
                            "lead_name": lead_name,
                            "batch_number": batch_number,
                            "reason": "already_processed",
                            "processing_timestamp": self.affiliation_service.get_processing_timestamp(
                                lead_id
                            ),
                        }
                    )

                    if self.verbose:
                        logger.debug(
                            f"Skipping already processed lead: {lead_name} ({lead_id})"
                        )
                    continue

                if self.dry_run:
                    # Dry run: simulate processing without making changes
                    dry_run_result = self._simulate_lead_processing(lead)
                    batch_stats["leads_processed"] += 1
                    batch_stats["affiliations_processed"] += dry_run_result.get(
                        "affiliations_count", 0
                    )

                    # Track for reporting
                    self.processed_leads.append(
                        {
                            "lead_id": lead_id,
                            "lead_name": lead_name,
                            "batch_number": batch_number,
                            "dry_run": True,
                            "simulated_result": dry_run_result,
                        }
                    )

                else:
                    # Actual processing
                    processing_start = time.time()
                    result = self.affiliation_service.process_lead_affiliations(lead_id)
                    processing_time = time.time() - processing_start

                    # Update batch statistics
                    batch_stats["leads_processed"] += 1
                    batch_stats["newly_processed"] += 1
                    batch_stats["affiliations_processed"] += result.get(
                        "affiliations_processed", 0
                    )
                    batch_stats["organizations_created"] += result.get(
                        "organizations_created", 0
                    )
                    batch_stats["organizations_matched"] += result.get(
                        "organizations_matched", 0
                    )
                    batch_stats["links_created"] += result.get("links_created", 0)
                    batch_stats["migrations_performed"] += (
                        1 if result.get("migration_performed", False) else 0
                    )
                    batch_stats["errors"] += result.get("errors", 0)

                    # Track for reporting
                    self.processed_leads.append(
                        {
                            "lead_id": lead_id,
                            "lead_name": lead_name,
                            "batch_number": batch_number,
                            "processing_time": processing_time,
                            "result": result,
                        }
                    )

                    if result.get("errors", 0) > 0:
                        logger.warning(
                            f"Lead {lead_name} ({lead_id}) processed with {result['errors']} errors"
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
            f"Completed batch {batch_number}",
            operation="process_batch",
            batch_number=batch_number,
            processed=batch_stats["leads_processed"],
            skipped=batch_stats["skipped"],
            errors=batch_stats["errors"],
            duration=int(batch_stats["processing_time"] * 1000),
        )

        return batch_stats

    def _simulate_lead_processing(self, lead: Dict[str, Any]) -> Dict[str, Any]:
        """
        Simulate lead processing for dry-run mode.

        Args:
            lead: Lead document to simulate processing for

        Returns:
            Dictionary with simulated processing results
        """
        simulation_result = {
            "affiliations_count": 0,
            "would_migrate": False,
            "affiliation_strings": [],
        }

        try:
            # Count affiliations that would be processed
            affiliations = []

            # Check for array format
            if lead.get("affiliations") and isinstance(lead["affiliations"], list):
                affiliations.extend(
                    [aff for aff in lead["affiliations"] if aff and aff.strip()]
                )

            # Check for legacy single affiliation
            if lead.get("affiliation") and isinstance(lead["affiliation"], str):
                affiliation = lead["affiliation"].strip()
                if affiliation:
                    affiliations.append(affiliation)
                    # Would need migration if we have single affiliation but no array
                    if not (
                        lead.get("affiliations")
                        and isinstance(lead["affiliations"], list)
                    ):
                        simulation_result["would_migrate"] = True

            simulation_result["affiliations_count"] = len(affiliations)
            simulation_result["affiliation_strings"] = affiliations[
                :3
            ]  # Store first 3 for reporting

        except Exception as e:
            logger.warning(f"Error simulating lead processing: {e}")

        return simulation_result

    def process_all_leads(self) -> Dict[str, Any]:
        """
        Process all leads with affiliations in batches.

        Returns:
            Dictionary containing overall processing statistics
        """
        logger.info("=" * 80)
        logger.info("STARTING LEAD AFFILIATION BATCH PROCESSING")
        logger.info("=" * 80)

        overall_start_time = time.time()

        # Get leads to process
        leads = self._get_leads_with_affiliations()

        if not leads:
            logger.info("No leads found with affiliations to process")
            return self.stats

        logger.info(f"Processing {len(leads)} leads with affiliations")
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
                self.stats["total_affiliations_processed"] += batch_stats[
                    "affiliations_processed"
                ]
                self.stats["total_organizations_created"] += batch_stats[
                    "organizations_created"
                ]
                self.stats["total_organizations_matched"] += batch_stats[
                    "organizations_matched"
                ]
                self.stats["total_links_created"] += batch_stats["links_created"]
                self.stats["total_migrations_performed"] += batch_stats[
                    "migrations_performed"
                ]
                self.stats["total_errors"] += batch_stats["errors"]
                self.stats["total_skipped"] += batch_stats["skipped"]
                self.stats["total_already_processed"] += batch_stats.get(
                    "already_processed", 0
                )
                self.stats["total_newly_processed"] += batch_stats.get(
                    "newly_processed", 0
                )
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
        logger.info("LEAD AFFILIATION BATCH PROCESSING COMPLETED")
        logger.info("=" * 80)
        self._log_final_summary()

        return self.stats

    def _log_final_summary(self):
        """Log comprehensive summary of processing results."""
        logger.info(f"Total leads found: {self.stats['total_leads_found']}")
        logger.info(f"Total leads processed: {self.stats['total_leads_processed']}")
        logger.info(
            f"Total already processed (skipped): {self.stats['total_already_processed']}"
        )
        logger.info(f"Total newly processed: {self.stats['total_newly_processed']}")
        logger.info(
            f"Total affiliations processed: {self.stats['total_affiliations_processed']}"
        )
        logger.info(
            f"Total organizations created: {self.stats['total_organizations_created']}"
        )
        logger.info(
            f"Total organizations matched: {self.stats['total_organizations_matched']}"
        )
        logger.info(
            f"Total organization links created: {self.stats['total_links_created']}"
        )
        logger.info(
            f"Total migrations performed: {self.stats['total_migrations_performed']}"
        )
        logger.info(f"Total errors: {self.stats['total_errors']}")
        logger.info(f"Batches processed: {self.stats['batches_processed']}")
        logger.info(f"Processing time: {self.stats['processing_time']:.2f} seconds")
        logger.info(
            f"Average time per lead: {self.stats['average_time_per_lead']:.3f} seconds"
        )
        logger.info(
            f"Processing rate: {self.stats['leads_per_second']:.2f} leads/second"
        )

        if self.dry_run:
            logger.info("DRY RUN: No actual changes were made to the database")

        # Log warnings for significant issues
        if self.stats["total_errors"] > 0:
            error_rate = (
                self.stats["total_errors"] / max(self.stats["total_leads_found"], 1)
            ) * 100
            logger.warning(
                f"⚠️  {self.stats['total_errors']} errors encountered ({error_rate:.1f}% error rate)"
            )

        # Log processing state information
        if self.force_reprocess:
            logger.info(
                f"🔄 FORCE REPROCESS mode enabled - processed {self.stats['total_newly_processed']} leads"
            )
        else:
            logger.info(
                f"🛡️  SAFE mode - skipped {self.stats['total_already_processed']} already processed leads"
            )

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
                "script_version": "1.0.0",
                "processing_mode": "dry_run" if self.dry_run else "live",
                "batch_size": self.batch_size,
                "limit": self.limit,
                "resume_from": self.resume_from,
                "verbose": self.verbose,
            },
            "summary_statistics": self.stats,
            "batch_reports": self.batch_reports,
            "processed_leads_sample": self.processed_leads[:10],  # First 10 for brevity
            "error_leads": self.error_leads,
            "skipped_leads": self.skipped_leads,
        }

        # Add service statistics if available
        try:
            service_stats = self.affiliation_service.get_processing_stats()
            report["service_statistics"] = service_stats
        except Exception as e:
            logger.warning(f"Could not get service statistics: {e}")

        if report_file:
            try:
                # Ensure report directory exists
                report_path = Path(report_file)
                report_path.parent.mkdir(parents=True, exist_ok=True)

                with open(report_file, "w", encoding="utf-8") as f:
                    json.dump(report, f, indent=2, ensure_ascii=False, default=str)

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

            # Check leads collection exists and has data
            leads_count = mongo_handler.get_leads_collection().count_documents({})
            if leads_count == 0:
                logger.error("✗ No leads found in database")
                return False

            logger.info(f"✓ Found {leads_count} total leads in database")

            # Check for leads with affiliations
            leads_with_affiliations = len(self._get_leads_with_affiliations())
            if leads_with_affiliations == 0:
                logger.warning("⚠️  No leads with affiliations found")
                return True  # Not an error, just nothing to process

            logger.info(f"✓ Found {leads_with_affiliations} leads with affiliations")

            # Test affiliation service
            test_stats = self.affiliation_service.get_processing_stats()
            logger.info("✓ AffiliationProcessingService is operational")

            return True

        except Exception as e:
            logger.error(f"✗ Validation failed: {e}")
            return False

    def _validate_reprocessing_impact(self) -> bool:
        """
        Validate and warn about reprocessing impact.

        Returns:
            True if user confirms or no confirmation needed, False otherwise
        """
        if not self.force_reprocess:
            return True  # No validation needed for safe mode

        try:
            # Count leads that would be reprocessed - use Dict[str, Any] typing
            reprocess_query: Dict[str, Any] = {
                "$or": [
                    {"affiliations": {"$exists": True, "$not": {"$size": 0}}},
                    {"affiliation": {"$exists": True, "$ne": None, "$ne": ""}},
                ]
            }

            # Add processed-after filter if specified
            if self.processed_after:
                processed_after_date = datetime.fromisoformat(
                    self.processed_after
                ).replace(tzinfo=timezone.utc)
                reprocess_query["affiliation_processed"] = {
                    "$gte": processed_after_date
                }
            else:
                # Count all leads that have been processed
                reprocess_query["affiliation_processed"] = {"$exists": True}

            # Apply resume filter if specified
            if self.resume_from:
                resume_object_id = mongo_handler._safe_object_id(self.resume_from)
                if resume_object_id:
                    reprocess_query["_id"] = {"$gte": resume_object_id}

            leads_to_reprocess = mongo_handler.get_leads_by_filter(reprocess_query)

            if self.limit:
                leads_to_reprocess = leads_to_reprocess[: self.limit]

            reprocess_count = len(leads_to_reprocess)

            if reprocess_count > 0:
                logger.warning(
                    f"🔄 REPROCESSING IMPACT: {reprocess_count} already processed leads will be reprocessed"
                )

                if self.processed_after:
                    logger.info(
                        f"These leads were processed after {self.processed_after}"
                    )
                else:
                    logger.info("These leads have already been processed previously")

                # Show sample of leads that will be reprocessed
                sample_size = min(5, reprocess_count)
                logger.info(
                    f"Sample of leads that will be reprocessed ({sample_size} of {reprocess_count}):"
                )
                for i, lead in enumerate(leads_to_reprocess[:sample_size]):
                    timestamp = lead.get("affiliation_processed", "Unknown")
                    logger.info(
                        f"  {i+1}. {lead.get('name', 'Unknown')} (processed: {timestamp})"
                    )

                if reprocess_count > sample_size:
                    logger.info(f"  ... and {reprocess_count - sample_size} more leads")
            else:
                logger.info(
                    "✓ No already processed leads found - reprocessing will not affect any existing data"
                )

            return True

        except Exception as e:
            logger.error(f"Error validating reprocessing impact: {e}")
            return False


def confirm_processing_operation(args) -> bool:
    """
    Confirm processing operation with user if necessary.

    Args:
        args: Parsed command line arguments

    Returns:
        True if user confirms or no confirmation needed, False otherwise
    """
    if args.dry_run:
        return True  # No confirmation needed for dry runs

    # Show warning for live processing
    print(f"\n{'='*60}")
    print("⚠️  LIVE PROCESSING MODE WARNING ⚠️")
    print(f"{'='*60}")
    print("You are about to run lead affiliation processing in LIVE mode.")
    print("This will make permanent changes to your database:")
    print("- Lead affiliations will be processed and organizations created")
    print("- Organization links will be established")
    print("- Data migration may occur (single affiliation -> array format)")

    if args.limit:
        print(f"- Processing will be limited to {args.limit} leads")
    else:
        print("- ALL leads with affiliations will be processed")

    # Show force reprocess warning
    if args.force_reprocess:
        print("\n🔄 FORCE REPROCESS MODE ENABLED:")
        print("- Will reprocess leads even if they have already been processed")
        print("- This may create duplicate organizations or links")
        if args.processed_after:
            print(f"- Only reprocessing leads processed after {args.processed_after}")
        else:
            print("- Will reprocess ALL leads with affiliations")
    else:
        print("\n🛡️  SAFE MODE ENABLED:")
        print("- Will skip leads that have already been processed")
        print("- Only new/unprocessed leads will be processed")

    print(f"\nRECOMMENDATIONS:")
    print("1. Create a database backup before proceeding")
    print("2. Run with --dry-run first to preview changes")
    print("3. Test with --limit for small-scale validation")
    if args.force_reprocess:
        print(
            "4. ⚠️  CAUTION: Force reprocess may create duplicates - ensure this is intentional"
        )

    print(f"\n{'='*60}")

    while True:
        response = (
            input("Do you want to continue with live processing? (yes/no): ")
            .lower()
            .strip()
        )
        if response in ["yes", "y"]:
            print("Proceeding with live processing...")
            return True
        elif response in ["no", "n"]:
            print("Operation cancelled.")
            return False
        else:
            print("Please enter 'yes' or 'no'")


def main():
    """Main CLI entry point with argument parsing."""
    parser = argparse.ArgumentParser(
        description="Lead Affiliation Batch Processing Script",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Preview processing for all leads (safe)
  python scripts/process_lead_affiliations.py --dry-run

  # Preview processing for first 100 leads
  python scripts/process_lead_affiliations.py --dry-run --limit 100

  # Actually process first 50 leads with small batches
  python scripts/process_lead_affiliations.py --no-dry-run --limit 50 --batch-size 10

  # Resume processing from a specific lead ID
  python scripts/process_lead_affiliations.py --resume-from 60f1b2c3d4e5f6a7b8c9d0e1

  # Force reprocess all leads (CAUTION: may create duplicates)
  python scripts/process_lead_affiliations.py --no-dry-run --force-reprocess

  # Reprocess only leads processed after a specific date
  python scripts/process_lead_affiliations.py --no-dry-run --force-reprocess --processed-after 2024-01-01

  # Full processing with detailed logging and report
  python scripts/process_lead_affiliations.py --no-dry-run --verbose --report-file reports/affiliation_processing.json

SAFETY: Script defaults to dry-run mode and safe processing. Use --no-dry-run to apply changes.
SAFETY: By default, already processed leads are skipped. Use --force-reprocess to override.
BACKUP: Always backup your database before running live processing.
        """,
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Number of leads to process per batch (default: 100)",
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
        help="Resume processing from a specific lead ID (ObjectId string)",
    )

    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable detailed logging output and progress bars",
    )

    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug mode with comprehensive AI processing insights and troubleshooting info",
    )

    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Enable quiet mode with minimal output (suitable for automated environments)",
    )

    parser.add_argument(
        "--report-file", help="Save detailed report to file (JSON format)"
    )

    parser.add_argument("--log-file", help="Save logs to file (in addition to console)")

    parser.add_argument(
        "--force-reprocess",
        action="store_true",
        help="Force reprocessing of leads even if they have already been processed",
    )

    parser.add_argument(
        "--processed-after",
        help="Only reprocess leads that were processed after this date (YYYY-MM-DD format, requires --force-reprocess)",
    )

    args = parser.parse_args()

    # Validate arguments
    if args.processed_after and not args.force_reprocess:
        parser.error("--processed-after requires --force-reprocess")

    # Determine dry-run mode
    dry_run = args.dry_run and not args.no_dry_run

    # Setup logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    setup_logging(level=log_level, log_file=args.log_file)

    logger.info("Lead Affiliation Batch Processing Script Started")
    logger.info(f"Batch size: {args.batch_size}")
    logger.info(f"Dry run: {dry_run}")
    logger.info(f"Limit: {args.limit or 'None'}")
    logger.info(f"Resume from: {args.resume_from or 'None'}")
    logger.info(f"Verbose: {args.verbose}")

    try:
        # Initialize processor
        processor = AffiliationBatchProcessor(
            batch_size=args.batch_size,
            dry_run=dry_run,
            verbose=args.verbose,
            debug=args.debug,
            quiet=args.quiet,
            limit=args.limit,
            resume_from=args.resume_from,
            force_reprocess=args.force_reprocess,
            processed_after=args.processed_after,
        )

        # Validate system before processing
        if not processor.validate_before_processing():
            logger.error("System validation failed. Exiting.")
            sys.exit(1)

        # Validate reprocessing impact
        if not processor._validate_reprocessing_impact():
            logger.error("Reprocessing impact validation failed. Exiting.")
            sys.exit(1)

        # Confirm operation if necessary
        if not confirm_processing_operation(args):
            logger.info("Operation cancelled by user.")
            sys.exit(0)

        # Execute processing
        stats = processor.process_all_leads()

        # Generate and save report
        report = processor.generate_report(args.report_file)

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
                "PROCESSING COMPLETED - Changes have been applied to the database"
            )

        logger.info(f"Total processing time: {stats['processing_time']:.2f} seconds")
        logger.info(f"Leads processed: {stats['total_leads_processed']}")
        logger.info(f"Already processed (skipped): {stats['total_already_processed']}")
        logger.info(f"Newly processed: {stats['total_newly_processed']}")
        logger.info(f"Organizations created: {stats['total_organizations_created']}")
        logger.info(f"Organizations matched: {stats['total_organizations_matched']}")
        logger.info(f"Organization links created: {stats['total_links_created']}")

        if stats["total_errors"] > 0:
            logger.warning(
                f"⚠️  {stats['total_errors']} errors encountered during processing"
            )
            logger.warning("Check the logs and error report for details")

        if args.report_file:
            logger.info(f"📄 Detailed report saved to: {args.report_file}")

        logger.info("Lead Affiliation Batch Processing Script Completed Successfully")

    except KeyboardInterrupt:
        logger.info("Processing interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error during processing: {e}")
        logger.exception("Full error details:")
        sys.exit(1)


if __name__ == "__main__":
    main()
