"""
Rescore research leads using Prefect flows.

This command recalculates fit and completeness scores for existing leads
using the rescore_all_leads_flow from Package 4.
"""

from __future__ import annotations

import json
import logging
import os

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from workflows.scoring_flow import batch_score_leads_flow, rescore_all_leads_flow
from shared.logging_setup import setup_logging
from operations.database import find_leads

logger = logging.getLogger(__name__)


def rescore_fit(
    limit: int = typer.Option(0, "--limit", "-l", help="Max leads to process (0 = all)"),
    query: str = typer.Option(
        "{}", "--query", "-q", help="JSON filter for selecting leads"
    ),
    topic: str = typer.Option(
        "optogenetics",
        "--topic",
        "-t",
        help="Research topic for fit evaluation",
    ),
    db_name: str = typer.Option(
        "", "--db-name", help="Override MongoDB database name (env MONGO_DB_NAME)"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose output"),
) -> None:
    """
    Recalculate fit and completeness scores for existing leads.

    This command rescores leads using Prefect flows for:
    - Fit scoring (LLM-based topic relevance)
    - Completeness scoring (data quality)

    Examples:
        # Rescore all leads
        optoleads leads rescore

        # Rescore first 100 leads
        optoleads leads rescore --limit 100

        # Rescore specific leads using MongoDB query
        optoleads leads rescore --query '{"affiliation":{"$regex":"Stanford","$options":"i"}}'
    """
    console = Console()

    if db_name:
        os.environ["MONGO_DB_NAME"] = db_name

    if verbose:
        setup_logging(level="DEBUG", console_level="DEBUG")
    else:
        setup_logging(level="INFO", console_level="CRITICAL")

    # Display command header
    console.print(
        Panel(
            f"[bold cyan]Lead Rescoring[/bold cyan]\n"
            f"Topic: {topic}\n"
            f"Limit: {limit if limit > 0 else 'all leads'}",
            border_style="cyan",
        )
    )

    try:
        # Parse query
        query_filter = json.loads(query)

        # Determine which flow to use
        if query == "{}":
            # Default: rescore all leads
            console.print("\n[cyan]Rescoring all leads...[/cyan]\n")

            with Progress(
                SpinnerColumn(),
                "[progress.description]{task.description}",
                BarColumn(),
                TextColumn("[bold green]{task.completed}"),
                console=console,
            ) as progress:
                task = progress.add_task("Rescoring leads...", total=None)

                result = rescore_all_leads_flow(
                    limit=limit if limit > 0 else 1000,
                    target_topic=topic,
                )

                progress.update(task, completed=result.get("total", 0))

        else:
            # Custom query: find specific leads and rescore
            console.print(f"\n[cyan]Finding leads with query:[/cyan] {query_filter}\n")

            # Get leads matching query
            leads_data = find_leads(query=query_filter, limit=limit if limit > 0 else 0)

            if not leads_data:
                console.print("[yellow]No leads found matching query.[/yellow]")
                return

            console.print(f"[cyan]Found {len(leads_data)} leads to rescore[/cyan]\n")

            # Prepare lead IDs for batch rescoring
            lead_ids = [str(lead["_id"]) for lead in leads_data]

            with Progress(
                SpinnerColumn(),
                "[progress.description]{task.description}",
                BarColumn(),
                "[progress.percentage]{task.percentage:>3.0f}%",
                TextColumn("[bold green]{task.completed}/{task.total}"),
                console=console,
            ) as progress:
                task = progress.add_task("Rescoring leads...", total=len(lead_ids))

                result = batch_score_leads_flow(
                    lead_ids=lead_ids,
                    calculate_fit=True,
                    calculate_completeness=True,
                    target_topic=topic,
                    save_to_db=True,
                )

                progress.update(task, completed=result.get("total", 0))

        # Display results
        _display_summary(result, topic, console)

    except json.JSONDecodeError:
        console.print(f"[bold red]Error:[/bold red] Invalid JSON query: {query}")
        raise typer.Exit(code=1)
    except KeyboardInterrupt:
        console.print("\n[yellow]Rescoring interrupted by user[/yellow]")
        raise typer.Exit(code=130)
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        console.print(
            Panel(
                f"[bold red]Unexpected error:[/bold red]\n{e}",
                border_style="red",
            )
        )
        raise typer.Exit(code=1)


def _display_summary(data: dict, topic: str, console: Console) -> None:
    """
    Display final summary panel.

    Args:
        data: Result data with statistics
        topic: Research topic
        console: Rich console
    """
    summary_table = Table(show_header=True, header_style="bold magenta")
    summary_table.add_column("Metric", style="dim", width=25)
    summary_table.add_column("Value", justify="right")

    total = data.get("total", 0)
    successful = data.get("successful", 0)
    failed = data.get("failed", 0)

    summary_table.add_row("Total Processed", f"{total:,}")
    summary_table.add_row("Successfully Rescored", f"[green]{successful:,}[/green]")
    summary_table.add_row("Failed", f"[red]{failed:,}[/red]")
    summary_table.add_row("", "")  # Separator
    summary_table.add_row("Research Topic", f"[cyan]{topic}[/cyan]")

    console.print(
        "\n",
        Panel(
            summary_table,
            title="[bold green]Lead Rescoring Complete[/bold green]",
            border_style="green",
        ),
    )
