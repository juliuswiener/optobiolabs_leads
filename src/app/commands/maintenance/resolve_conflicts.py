"""
Merge conflict resolution command for OptoLeads.

This command provides an interactive interface to resolve merge conflicts
that occur during paper canonicalization in the fetch workflow.
"""

from __future__ import annotations

import logging
from typing import Optional

import typer
from rich.console import Console

from operations.merge_conflict_resolver import resolve_conflicts_cli
from shared.logging_setup import setup_logging
from .resolve_email_conflicts import resolve_email_conflicts_command

logger = logging.getLogger(__name__)


def resolve_conflicts(
    collection: str = typer.Option("articles", "--collection", "-c", help="MongoDB collection to check"),
    limit: Optional[int] = typer.Option(None, "--limit", "-l", help="Maximum number of conflicts to process"),
    auto: bool = typer.Option(False, "--auto", "-a", help="Auto-resolve conflicts without prompts"),
    resolve_emails: bool = typer.Option(True, "--resolve-emails/--no-resolve-emails", help="Also resolve email conflicts"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
):
    """
    Resolve merge conflicts and email conflicts.

    This command provides an interactive interface to:
    1. Resolve merge conflicts from paper canonicalization
    2. Resolve email-to-author matching conflicts (uncertain + unmatched)

    Merge Conflict Resolution Options:
    - Merge Anyway: Merge records, preferring non-null values
    - Keep Left: Keep the existing record
    - Keep Right: Use the incoming record
    - Manual: Choose field-by-field
    - Skip: Skip for now

    Email Conflict Resolution:
    - Uncertain matches: Emails matched with 0.5-0.8 confidence
    - Unmatched emails: Emails that couldn't be auto-matched
    - Options: Assign to author, skip, or discard

    Examples:
        # Resolve both merge and email conflicts
        optoleads maintenance resolve-conflicts

        # Only merge conflicts, skip emails
        optoleads maintenance resolve-conflicts --no-resolve-emails

        # Limit to 10 conflicts
        optoleads maintenance resolve-conflicts --limit 10

        # Auto-resolve merge conflicts only
        optoleads maintenance resolve-conflicts --auto --no-resolve-emails

        # Check specific collection
        optoleads maintenance resolve-conflicts --collection leads
    """
    console = Console()

    if verbose:
        setup_logging(level="DEBUG", console_level="DEBUG")
    else:
        setup_logging(level="INFO", console_level="INFO")

    try:
        # Step 1: Execute merge conflict resolution
        console.print("[bold cyan]Step 1: Resolving Merge Conflicts[/bold cyan]\n")
        result = resolve_conflicts_cli(
            collection=collection,
            limit=limit,
            auto=auto
        )

        # Display merge conflict results
        if result["resolved"] > 0:
            console.print(f"\n[green]✓ Resolved {result['resolved']} merge conflicts[/green]")
        elif result["total"] == 0:
            console.print(f"\n[green]✓ No merge conflicts found![/green]")
        else:
            console.print(f"\n[yellow]⚠ {result['skipped']} merge conflicts skipped[/yellow]")

        # Step 2: Execute email conflict resolution (if enabled)
        if resolve_emails and not auto:
            console.print("\n" + "="*60)
            console.print("[bold cyan]Step 2: Resolving Email Conflicts[/bold cyan]\n")

            # Call email resolution command
            resolve_email_conflicts_command(
                limit=limit if limit else 10,
                paper_id=None,
                auto_skip=False
            )
        elif resolve_emails and auto:
            console.print("\n[dim]Skipping email resolution (not compatible with --auto mode)[/dim]")

    except KeyboardInterrupt:
        console.print("\n[yellow]Conflict resolution interrupted by user[/yellow]")
        raise typer.Exit(code=130)
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        console.print(f"[bold red]Error:[/bold red] {e}")
        raise typer.Exit(code=1)
