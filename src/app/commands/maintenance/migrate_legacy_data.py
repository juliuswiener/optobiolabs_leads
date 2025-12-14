"""
Legacy data migration command.
"""

import logging
import typer

from app.helpers.ui_helpers import (
    ui_command_header,
    ui_info,
    ui_ok,
    ui_err,
    ui_step,
)
from shared.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def migrate_legacy_data(
    limit: int = typer.Option(
        1000, "--limit", "-n", help="Maximum number of documents to migrate"
    ),
    batch_size: int = typer.Option(
        100, "--batch-size", "-b", help="Batch size for migration"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose output"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Show what would be done without executing"
    ),
):
    """
    Migrate legacy data to new format.
    """
    ui_command_header("Legacy Data Migration", "Migrate legacy data to new format")
    ui_info(f"Limit: {limit} | Batch size: {batch_size}")

    if verbose:
        setup_logging(level=logging.DEBUG)
        logger.setLevel(logging.DEBUG)

    try:
        if dry_run:
            ui_info("🔍 DRY RUN: Would migrate legacy data")
            ui_info(f"  - Migrate up to {limit} documents")
            ui_info(f"  - Using batch size of {batch_size}")
            return

        ui_step("Starting legacy data migration...")

        # NOTE: The migration service exists but is only a stub (does nothing)
        # TODO: Implement actual migration logic if needed
        ui_info("⚠️  Legacy data migration service is a placeholder stub")
        ui_info("No actual migration logic is implemented - this command does nothing")


        ui_ok("ℹ️  Command executed (no-op - stub implementation)")

    except Exception as e:
        ui_err(f"❌ Legacy data migration failed: {e}")
        if verbose:
            logger.exception("Detailed error information:")
        raise typer.Exit(1)
