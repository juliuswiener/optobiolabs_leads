"""
Link researchers to their publications via ObjectIds.
"""

from __future__ import annotations

import logging
import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table
from rich.panel import Panel

from db.connection import get_db
from operations.researcher_publication_linking import migrate_all_publication_links
from shared.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def link_publications_command(
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Show what would be done without making changes"
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Verbose output"
    ),
):
    """
    Link researchers to their publications via ObjectIds.

    This command:
    1. Matches article authors to researchers using identifiers (Semantic Scholar, ORCID, OpenAlex)
    2. Populates the publication_ids field in researcher documents
    3. Updates publication statistics

    Matching is done by:
    - Semantic Scholar ID (highest priority)
    - ORCID
    - OpenAlex ID
    - Name matching (lowest priority)

    Examples:
        # Perform the migration
        optoleads maintenance link-publications

        # Dry run to see what would happen
        optoleads maintenance link-publications --dry-run

        # Verbose output
        optoleads maintenance link-publications -v
    """
    console = Console()

    if verbose:
        setup_logging(level="DEBUG", console_level="DEBUG")
    else:
        setup_logging(level="INFO", console_level="INFO")

    console.print(
        Panel(
            f"[bold cyan]Link Researchers to Publications[/bold cyan]\n"
            f"Mode: {'[yellow]DRY RUN[/yellow]' if dry_run else '[green]LIVE[/green]'}",
            border_style="cyan",
        )
    )

    try:
        db = get_db()

        # Check current state
        articles_count = db.articles.count_documents({})
        researchers_count = db.researchers.count_documents({})

        console.print(f"\n[cyan]Database Status:[/cyan]")
        console.print(f"  Articles: {articles_count:,}")
        console.print(f"  Researchers: {researchers_count:,}")

        if articles_count == 0:
            console.print("\n[yellow]⚠ No articles found in database.[/yellow]")
            console.print("Run 'optoleads fetch papers' to fetch articles first.\n")
            return

        if researchers_count == 0:
            console.print("\n[yellow]⚠ No researchers found in database.[/yellow]")
            console.print("Run researcher discovery workflows first.\n")
            return

        # Run migration
        console.print(f"\n[cyan]{'Analyzing' if dry_run else 'Processing'} articles...[/cyan]\n")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task = progress.add_task(
                f"{'Analyzing' if dry_run else 'Linking'} publications...",
                total=articles_count
            )

            stats = migrate_all_publication_links(db, dry_run=dry_run)

            progress.update(task, completed=articles_count)

        # Display results
        results_table = Table(show_header=True, header_style="bold magenta")
        results_table.add_column("Metric", style="cyan", width=30)
        results_table.add_column("Value", justify="right")

        results_table.add_row("Articles Processed", f"{stats['articles_processed']:,}")
        results_table.add_row("Researchers Linked", f"{stats['researchers_linked']:,}")
        results_table.add_row("Links Created", f"{stats['links_created']:,}")

        avg_links = (
            stats['links_created'] / stats['researchers_linked']
            if stats['researchers_linked'] > 0
            else 0
        )
        results_table.add_row("Avg Publications per Researcher", f"{avg_links:.1f}")

        console.print("\n", results_table, "\n")

        if dry_run:
            console.print(
                "[yellow]This was a dry run. No changes were made.[/yellow]"
            )
            console.print(
                "Run without --dry-run to perform the actual migration.\n"
            )
        else:
            console.print(
                f"[green]✓ Successfully linked {stats['links_created']} publications "
                f"to {stats['researchers_linked']} researchers![/green]\n"
            )

            # Show next steps
            console.print("[bold cyan]Next Steps:[/bold cyan]")
            console.print(
                "  • New articles will be automatically linked when fetched"
            )
            console.print(
                "  • Run 'optoleads maintenance db-health --collection researchers' to check data quality"
            )
            console.print()

    except KeyboardInterrupt:
        console.print("\n[yellow]Migration interrupted by user[/yellow]")
        raise typer.Exit(code=130)
    except Exception as e:
        logger.error(f"Migration failed: {e}", exc_info=True)
        console.print(f"[bold red]Error:[/bold red] {e}")
        raise typer.Exit(code=1)
