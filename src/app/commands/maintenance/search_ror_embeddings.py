"""
ROR embeddings search command.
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


def search_ror_embeddings(
    query: str = typer.Option(
        ..., "--query", "-q", help="Search query for ROR embeddings"
    ),
    limit: int = typer.Option(
        10, "--limit", "-n", help="Maximum number of results to return"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose output"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Show what would be done without executing"
    ),
):
    """
    Search ROR embeddings for organizations.
    """
    ui_command_header(
        "ROR Embeddings Search", "Search ROR embeddings for organizations"
    )
    ui_info(f"Query: {query} | Limit: {limit}")

    if verbose:
        setup_logging(level=logging.DEBUG)
        logger.setLevel(logging.DEBUG)

    try:
        if dry_run:
            ui_info("🔍 DRY RUN: Would search ROR embeddings")
            ui_info(f"  - Query: {query}")
            ui_info(f"  - Limit: {limit}")
            return

        ui_step("Starting ROR embeddings search...")

        # Import and run the search service
        from services.search_ror_embeddings import ROREmbeddingsSearchService

        service = ROREmbeddingsSearchService()
        result = service.search(query=query, limit=limit)

        ui_ok(
            f"✅ ROR embeddings search completed | results_found={len(result.get('results', []))}"
        )

    except Exception as e:
        ui_err(f"❌ ROR embeddings search failed: {e}")
        if verbose:
            logger.exception("Detailed error information:")
        raise typer.Exit(1)
