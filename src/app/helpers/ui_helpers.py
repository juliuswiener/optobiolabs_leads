"""
UI helper functions for the CLI application.
"""

import typer
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def ui_info(msg: str):
    """Display info message."""
    try:
        typer.secho(msg, fg=typer.colors.BRIGHT_WHITE)
    except Exception:
        print(msg)


def ui_ok(msg: str):
    """Display success message."""
    try:
        typer.secho(msg, fg=typer.colors.GREEN)
    except Exception:
        print(msg)


def ui_warn(msg: str):
    """Display warning message."""
    try:
        typer.secho(msg, fg=typer.colors.YELLOW)
    except Exception:
        print(msg)


def ui_err(msg: str):
    """Display error message."""
    try:
        typer.secho(msg, fg=typer.colors.RED)
    except Exception:
        print(msg)


def ui_step(step: str, detail: Optional[str] = None):
    """Display step message."""
    base = f"• {step}"
    if detail:
        base += f": {detail}"
    try:
        typer.secho(base, fg=typer.colors.CYAN)
    except Exception:
        print(base)


def ui_command_header(title: str, description: str) -> None:
    """Display a command header with title and description."""
    try:
        typer.secho(f"\n🚀 {title}", fg=typer.colors.BRIGHT_CYAN, bold=True)
        typer.secho(f"   {description}", fg=typer.colors.WHITE)
    except Exception:
        print(f"\n🚀 {title}")
        print(f"   {description}")


def ui_data_source(name: str, url: str) -> None:
    """Display data source information."""
    try:
        typer.secho(f"📡 Source: {name}", fg=typer.colors.BLUE)
        typer.secho(f"   {url}", fg=typer.colors.WHITE)
    except Exception:
        print(f"📡 Source: {name}")
        print(f"   {url}")


def ui_processing_info(
    query: str,
    target: str,
    operations: str,
    storage: str,
    parallel_info: str,
    estimated_time: str,
) -> None:
    """Display processing information."""
    try:
        typer.secho("\n📊 Processing Details:", fg=typer.colors.YELLOW)
        typer.secho(f"   Query: {query}", fg=typer.colors.WHITE)
        typer.secho(f"   Target: {target}", fg=typer.colors.WHITE)
        typer.secho(f"   Operations: {operations}", fg=typer.colors.WHITE)
        typer.secho(f"   Storage: {storage}", fg=typer.colors.WHITE)
        typer.secho(f"   Parallel: {parallel_info}", fg=typer.colors.WHITE)
        typer.secho(f"   Estimated: {estimated_time}", fg=typer.colors.WHITE)
    except Exception:
        print("\n📊 Processing Details:")
        print(f"   Query: {query}")
        print(f"   Target: {target}")
        print(f"   Operations: {operations}")
        print(f"   Storage: {storage}")
        print(f"   Parallel: {parallel_info}")
        print(f"   Estimated: {estimated_time}")


def ui_results_summary(fetched: int, stored: int, duplicates: int = 0) -> None:
    """Display results summary."""
    try:
        typer.secho("\n📈 Results Summary:", fg=typer.colors.GREEN, bold=True)
        typer.secho(f"   ✅ Fetched: {fetched} papers", fg=typer.colors.GREEN)
        typer.secho(f"   💾 Stored: {stored} papers", fg=typer.colors.GREEN)
        if duplicates > 0:
            typer.secho(
                f"   🔄 Skipped: {duplicates} duplicates", fg=typer.colors.YELLOW
            )
    except Exception:
        print("\n📈 Results Summary:")
        print(f"   ✅ Fetched: {fetched} papers")
        print(f"   💾 Stored: {stored} papers")
        if duplicates > 0:
            print(f"   🔄 Skipped: {duplicates} duplicates")
