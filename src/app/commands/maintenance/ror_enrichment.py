"""
ROR enrichment command.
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


def ror_enrichment(
    limit: int = typer.Option(
        100, "--limit", "-n", help="Maximum number of organizations to process"
    ),
    batch_size: int = typer.Option(
        10, "--batch-size", "-b", help="Batch size for processing"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose output"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Show what would be done without executing"
    ),
):
    """
    Enrich organizations with ROR data.
    """
    ui_command_header("ROR Enrichment", "Enrich organizations with ROR identifiers")
    ui_info(f"Limit: {limit} | Batch size: {batch_size}")

    if verbose:
        setup_logging(level=logging.DEBUG)
        logger.setLevel(logging.DEBUG)

    try:
        if dry_run:
            ui_info("🔍 DRY RUN: Would perform ROR enrichment")
            ui_info(f"  - Process up to {limit} organizations")
            ui_info(f"  - Using batch size of {batch_size}")
            return

        ui_step("Starting ROR enrichment process...")

        # Import and run the enrichment flow
        from workflows.data_quality_flows import link_organizations_flow

        result = link_organizations_flow(limit=limit)

        ui_ok(
            f"✅ ROR enrichment completed | processed={result.get('processed', 0)}, linked={result.get('linked', 0)}"
        )

    except Exception as e:
        ui_err(f"❌ ROR enrichment failed: {e}")
        if verbose:
            logger.exception("Detailed error information:")
        raise typer.Exit(1)
