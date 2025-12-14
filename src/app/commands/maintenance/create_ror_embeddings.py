"""
ROR embeddings creation command.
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


def create_ror_embeddings(
    limit: int = typer.Option(
        1000, "--limit", "-n", help="Maximum number of organizations to process"
    ),
    batch_size: int = typer.Option(
        100, "--batch-size", "-b", help="Batch size for processing"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose output"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Show what would be done without executing"
    ),
):
    """
    Create ROR embeddings for organizations.
    """
    ui_command_header(
        "ROR Embeddings Creation", "Create ROR embeddings for organizations"
    )
    ui_info(f"Limit: {limit} | Batch size: {batch_size}")

    if verbose:
        setup_logging(level=logging.DEBUG)
        logger.setLevel(logging.DEBUG)

    try:
        if dry_run:
            ui_info("🔍 DRY RUN: Would create ROR embeddings")
            ui_info(f"  - Process up to {limit} organizations")
            ui_info(f"  - Using batch size of {batch_size}")
            return

        ui_step("Starting ROR embeddings creation...")

        # Import and run the creation service
        from services.create_ror_embeddings import ROREmbeddingsCreationService

        service = ROREmbeddingsCreationService()
        result = service.create_embeddings(limit=limit, batch_size=batch_size)

        ui_ok(
            f"✅ ROR embeddings creation completed | organizations_processed={result.get('organizations_processed', 0)}"
        )

    except Exception as e:
        ui_err(f"❌ ROR embeddings creation failed: {e}")
        if verbose:
            logger.exception("Detailed error information:")
        raise typer.Exit(1)
