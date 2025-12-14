"""
CLI command to canonicalize existing papers in the database.

Migrates papers from multi-source enriched format to canonical format.
"""

import logging
import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from datetime import datetime

from db.connection import get_db
from operations.document_canonicalization import canonicalize_papers

logger = logging.getLogger(__name__)
console = Console()


def canonicalize_existing_papers_command(
    limit: int = typer.Option(
        None, "--limit", "-l", help="Maximum number of papers to process (default: all)"
    ),
    skip: int = typer.Option(
        0, "--skip", "-s", help="Number of papers to skip (for pagination)"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Preview changes without saving to database"
    ),
    batch_size: int = typer.Option(
        100, "--batch-size", "-b", help="Number of papers to process per batch"
    ),
    only_unconverted: bool = typer.Option(
        True, "--only-unconverted/--all", help="Only process papers without canonical format"
    ),
) -> None:
    """
    Canonicalize existing papers in the database.

    This command migrates papers from the old multi-source enriched format
    to the new canonical format. It:

    1. Reads papers with semantic_scholar, pubmed, openalex data
    2. Merges sources using intelligent conflict detection
    3. Creates unified canonical documents
    4. Updates papers in place (or dry-run to preview)

    Examples:
        # Migrate all papers
        optoleads maintenance canonicalize-papers

        # Preview first 10 papers
        optoleads maintenance canonicalize-papers --limit 10 --dry-run

        # Process in batches of 50
        optoleads maintenance canonicalize-papers --batch-size 50

        # Process papers 100-200
        optoleads maintenance canonicalize-papers --skip 100 --limit 100

        # Process ALL papers (including already canonical)
        optoleads maintenance canonicalize-papers --all
    """
    console.print("\n[bold cyan]Canonicalizing Existing Papers[/bold cyan]\n")

    console.print(Panel(
        f"[cyan]Skip:[/cyan] {skip} papers\n"
        f"[cyan]Limit:[/cyan] {limit if limit else 'All papers'}\n"
        f"[cyan]Batch size:[/cyan] {batch_size}\n"
        f"[cyan]Dry run:[/cyan] {'Yes (preview only)' if dry_run else 'No (will save)'}\n"
        f"[cyan]Filter:[/cyan] {'Only unconverted papers' if only_unconverted else 'All papers'}",
        title="⚙️  Configuration",
        border_style="cyan"
    ))

    try:
        # Connect to database
        db = get_db()
        papers_collection = db["articles"]

        # Build query filter
        query_filter = {}

        # Only process papers that have enrichment data but not canonical format
        if only_unconverted:
            query_filter = {
                "$and": [
                    # Has enrichment sources
                    {"enrichment_sources": {"$exists": True, "$ne": []}},
                    # Does NOT have canonical format
                    {"canonical_id": {"$exists": False}},
                ]
            }

        # Count total matching papers
        total_papers = papers_collection.count_documents(query_filter)
        console.print(f"\n[dim]Total papers matching filter: {total_papers}[/dim]")

        if total_papers == 0:
            console.print("[yellow]No papers found to canonicalize.[/yellow]\n")
            console.print("[dim]Tip: Use --all to process papers that might already be canonical.[/dim]\n")
            return

        # Calculate actual papers to process
        papers_to_process = total_papers - skip
        if limit:
            papers_to_process = min(papers_to_process, limit)

        console.print(f"[green]Will process {papers_to_process} papers...[/green]\n")

        # Fetch papers in batches
        stats = {
            "total_processed": 0,
            "total_canonicalized": 0,
            "total_conflicts": 0,
            "total_errors": 0,
            "total_updated": 0,
        }

        cursor = papers_collection.find(query_filter).skip(skip)
        if limit:
            cursor = cursor.limit(limit)

        # Process in batches
        batch = []
        batch_num = 0

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:

            task = progress.add_task(
                f"[cyan]Canonicalizing papers...",
                total=papers_to_process
            )

            for paper in cursor:
                batch.append(paper)

                # Process when batch is full or at end
                if len(batch) >= batch_size:
                    batch_num += 1
                    progress.update(
                        task,
                        description=f"[cyan]Processing batch {batch_num}..."
                    )

                    # Canonicalize batch
                    canonical_papers, batch_stats = canonicalize_papers(batch)

                    stats["total_processed"] += len(batch)
                    stats["total_canonicalized"] += batch_stats["canonicalized"]
                    stats["total_conflicts"] += batch_stats["conflicts_detected"]
                    stats["total_errors"] += batch_stats["errors"]

                    # Update database unless dry-run
                    if not dry_run:
                        for canonical_paper in canonical_papers:
                            try:
                                # Update in place
                                papers_collection.replace_one(
                                    {"_id": canonical_paper["_id"]},
                                    canonical_paper
                                )
                                stats["total_updated"] += 1
                            except Exception as e:
                                logger.error(f"Error updating paper {canonical_paper.get('_id')}: {e}")
                                stats["total_errors"] += 1

                    # Update progress
                    progress.update(task, advance=len(batch))

                    # Clear batch
                    batch = []

            # Process remaining papers in last batch
            if batch:
                batch_num += 1
                progress.update(
                    task,
                    description=f"[cyan]Processing final batch {batch_num}..."
                )

                canonical_papers, batch_stats = canonicalize_papers(batch)

                stats["total_processed"] += len(batch)
                stats["total_canonicalized"] += batch_stats["canonicalized"]
                stats["total_conflicts"] += batch_stats["conflicts_detected"]
                stats["total_errors"] += batch_stats["errors"]

                if not dry_run:
                    for canonical_paper in canonical_papers:
                        try:
                            papers_collection.replace_one(
                                {"_id": canonical_paper["_id"]},
                                canonical_paper
                            )
                            stats["total_updated"] += 1
                        except Exception as e:
                            logger.error(f"Error updating paper {canonical_paper.get('_id')}: {e}")
                            stats["total_errors"] += 1

                progress.update(task, advance=len(batch))

            progress.update(task, completed=papers_to_process)

        # Display results
        console.print("\n")

        if dry_run:
            console.print(Panel(
                f"[bold yellow]Dry Run Complete - No Changes Saved[/bold yellow]\n\n"
                f"[cyan]Papers processed:[/cyan] {stats['total_processed']}\n"
                f"[cyan]Papers canonicalized:[/cyan] {stats['total_canonicalized']}\n"
                f"[cyan]Merge conflicts detected:[/cyan] {stats['total_conflicts']}\n"
                f"[cyan]Errors:[/cyan] {stats['total_errors']}\n\n"
                f"[dim]Run without --dry-run to save changes[/dim]",
                title="📊 Preview Results",
                border_style="yellow"
            ))
        else:
            console.print(Panel(
                f"[bold green]Migration Complete![/bold green]\n\n"
                f"[cyan]Papers processed:[/cyan] {stats['total_processed']}\n"
                f"[cyan]Papers canonicalized:[/cyan] {stats['total_canonicalized']}\n"
                f"[cyan]Papers updated in DB:[/cyan] {stats['total_updated']}\n"
                f"[cyan]Merge conflicts detected:[/cyan] {stats['total_conflicts']}\n"
                f"[cyan]Errors:[/cyan] {stats['total_errors']}",
                title="📊 Migration Results",
                border_style="green"
            ))

        # Show warnings about conflicts if any
        if stats['total_conflicts'] > 0:
            console.print(f"\n[yellow]⚠️  {stats['total_conflicts']} papers have merge conflicts[/yellow]")
            console.print("[dim]Review the 'merge_metadata.conflicts' field in these papers[/dim]")

        console.print()

    except Exception as e:
        console.print(f"\n[bold red]Error:[/bold red] {e}")
        logger.error(f"Error canonicalizing papers: {e}", exc_info=True)
        raise typer.Exit(1)
