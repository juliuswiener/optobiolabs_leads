"""
Validation and helper functions for CLI commands.
"""

import os
import logging
import typer

logger = logging.getLogger(__name__)


def validate_parallel_params(max_workers: int, default_max: int) -> dict:
    """Validate and return parallel processing parameters."""
    if max_workers <= 0:
        # Auto-detect based on CPU cores
        cpu_count = os.cpu_count() or 1
        max_workers = min(cpu_count, default_max)

    return {"max_workers": max_workers}


def confirm_large_operation(total_items: int, threshold: int, item_type: str) -> bool:
    """Confirm large operations with user."""
    if total_items <= threshold:
        return True

    typer.secho("\n⚠️  Large Operation Warning", fg=typer.colors.YELLOW, bold=True)
    typer.secho(
        f"   This will process {total_items} {item_type}.", fg=typer.colors.WHITE
    )
    return typer.confirm("   Continue?", default=True)


def estimate_duration(operation_type: str, count: int, parallel: bool) -> str:
    """Estimate operation duration based on type and count."""
    if operation_type == "api_fetch":
        base_time_per_item = 0.5  # seconds per API call
        if parallel:
            base_time_per_item = 0.1

        estimated_seconds = count * base_time_per_item

        if estimated_seconds < 60:
            return f"{estimated_seconds:.0f}s"
        elif estimated_seconds < 3600:
            return f"{estimated_seconds/60:.1f}min"
        else:
            return f"{estimated_seconds/3600:.1f}h"

    if operation_type == "web_crawl":
        base_time_per_item = 2.0  # seconds per page
        if parallel:
            base_time_per_item = 0.5

        estimated_seconds = count * base_time_per_item

        if estimated_seconds < 60:
            return f"{estimated_seconds:.0f}s"
        elif estimated_seconds < 3600:
            return f"{estimated_seconds/60:.1f}min"
        else:
            return f"{estimated_seconds/3600:.1f}h"

    if operation_type == "file_process":
        base_time_per_item = 0.1  # seconds per file
        if parallel:
            base_time_per_item = 0.05

        estimated_seconds = count * base_time_per_item

        if estimated_seconds < 60:
            return f"{estimated_seconds:.0f}s"
        elif estimated_seconds < 3600:
            return f"{estimated_seconds/60:.1f}min"
        else:
            return f"{estimated_seconds/3600:.1f}h"

    return "Unknown"


def configure_output_verbosity(verbose: bool) -> None:
    """
    Reduce noisy third-party logging unless --verbose is set.
    """
    level = logging.DEBUG if verbose else logging.WARNING
    logging.getLogger().setLevel(level)
    # Quiet chatty libraries unless verbose
    for name in ("google_genai", "httpx", "urllib3", "pymongo", "asyncio"):
        logging.getLogger(name).setLevel(logging.DEBUG if verbose else logging.ERROR)
