"""
CLI command to build researcher relationships from existing papers in the database.

This command processes papers that are already stored in MongoDB and extracts
relationships between researchers (co-authors, institutional connections).
"""

import logging
import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from datetime import datetime

from db.connection import get_db
from operations.relationship_building import build_relationships_from_papers

logger = logging.getLogger(__name__)
console = Console()


def build_relationships_command(
    limit: int = typer.Option(
        None, "--limit", "-l", help="Maximum number of papers to process (default: all)"
    ),
    skip: int = typer.Option(
        0, "--skip", "-s", help="Number of papers to skip (for pagination)"
    ),
    coauthors_only: bool = typer.Option(
        False, "--coauthors-only", help="Only extract co-author relationships"
    ),
    institutions_only: bool = typer.Option(
        False, "--institutions-only", help="Only extract institutional relationships"
    ),
) -> None:
    """
    Build researcher relationships from existing papers in the database.

    This command analyzes papers stored in MongoDB and extracts:
    - Co-author relationships (from multi-author papers)
    - Institutional relationships (from shared affiliations)

    Uses enriched data from Semantic Scholar, PubMed, and OpenAlex to create
    a comprehensive knowledge graph of researcher connections.

    Examples:
        # Process all papers
        optoleads leads build-relationships

        # Process first 100 papers
        optoleads leads build-relationships --limit 100

        # Only extract co-author relationships
        optoleads leads build-relationships --coauthors-only

        # Process papers 100-200 (pagination)
        optoleads leads build-relationships --skip 100 --limit 100
    """
    console.print("\n[bold cyan]Building Researcher Relationship Graph[/bold cyan]\n")

    # Determine what to extract
    include_coauthors = not institutions_only
    include_institutions = not coauthors_only

    console.print(Panel(
        f"[cyan]Extract co-author relationships:[/cyan] {'Yes' if include_coauthors else 'No'}\n"
        f"[cyan]Extract institutional relationships:[/cyan] {'Yes' if include_institutions else 'No'}\n"
        f"[cyan]Skip:[/cyan] {skip} papers\n"
        f"[cyan]Limit:[/cyan] {limit if limit else 'All papers'}",
        title="⚙️  Configuration",
        border_style="cyan"
    ))

    try:
        # Connect to database
        db = get_db()
        papers_collection = db["articles"]

        # Count total papers
        query_filter = {}
        total_papers = papers_collection.count_documents(query_filter)
        console.print(f"\n[dim]Total papers in database: {total_papers}[/dim]\n")

        # Fetch papers
        papers_cursor = papers_collection.find(query_filter).skip(skip)
        if limit:
            papers_cursor = papers_cursor.limit(limit)

        papers = list(papers_cursor)

        if not papers:
            console.print("[yellow]No papers found to process.[/yellow]\n")
            return

        console.print(f"[green]Processing {len(papers)} papers...[/green]\n")

        # Process papers with progress bar
        with Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(),
            console=console
        ) as progress:
            task = progress.add_task(
                f"[cyan]Building relationships from {len(papers)} papers...",
                total=len(papers)
            )

            # Build relationships
            stats = build_relationships_from_papers(
                papers,
                include_coauthors=include_coauthors,
                include_institutions=include_institutions,
            )

            progress.update(task, completed=len(papers))

        # Display results
        console.print("\n")
        console.print(Panel(
            f"[bold green]Success![/bold green]\n\n"
            f"[cyan]Papers processed:[/cyan] {stats['papers_processed']}\n"
            f"[cyan]Co-author relationships:[/cyan] {stats['coauthor_relationships']}\n"
            f"[cyan]Institutional relationships:[/cyan] {stats['institutional_relationships']}\n"
            f"[cyan]Total relationships:[/cyan] {stats['total_relationships']}\n"
            f"[cyan]Errors:[/cyan] {stats['errors']}",
            title="📊 Results",
            border_style="green"
        ))

        # Show next steps
        console.print("\n[bold]View relationships:[/bold]")
        console.print("  optoleads leads view-clusters")
        console.print("  optoleads leads relationship-stats")
        console.print()

    except Exception as e:
        console.print(f"\n[bold red]Error:[/bold red] {e}")
        logger.error(f"Error building relationships: {e}", exc_info=True)
        raise typer.Exit(1)


# Register the command
build_relationships_app = typer.Typer()
build_relationships_app.command("build-relationships")(build_relationships_command)
