"""
ROR monitoring command.
"""

import logging
import typer

from app.helpers.ui_helpers import (
    ui_command_header,
    ui_info,
    ui_err,
    ui_step,
)
from shared.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def ror_monitoring(
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose output"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Show what would be done without executing"
    ),
):
    """
    Monitor ROR data and identify issues.
    """
    ui_command_header("ROR Monitoring", "Monitor ROR data quality and identify issues")

    if verbose:
        setup_logging(level=logging.DEBUG)
        logger.setLevel(logging.DEBUG)

    try:
        if dry_run:
            ui_info("🔍 DRY RUN: Would perform ROR monitoring")
            return

        ui_step("Starting ROR monitoring process...")

        # TODO: Implement ROR monitoring with Prefect flow
        ui_info("⚠️  Not yet implemented - pending migration to Prefect flows")
        ui_info("This command will monitor ROR data quality when implemented")

    except Exception as e:
        ui_err(f"❌ ROR monitoring failed: {e}")
        if verbose:
            logger.exception("Detailed error information:")
        raise typer.Exit(1)
