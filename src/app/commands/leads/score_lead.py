"""
Score research leads for fit with target research topic using Prefect flows.

This command calculates fit scores for leads using the batch_score_leads_flow
and score_unscored_leads_flow from Package 4.
"""

from __future__ import annotations

import json
import logging

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn
from rich.table import Table
from rich.panel import Panel

from workflows.scoring_flow import batch_score_leads_flow, score_unscored_leads_flow
from operations.database import find_leads
from shared.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def score_lead_command(
    limit: int = typer.Option(
        0, "--limit", "-l", help="Max leads to process (0 = all unscored)"
    ),
    query: str = typer.Option(
        "{}", "--query", "-q", help="JSON filter for selecting leads"
    ),
    overwrite: bool = typer.Option(
        False, "--overwrite", help="Recompute scores even if they exist"
    ),
    topic: str = typer.Option(
        "optogenetics",
        "--topic",
        "-t",
        help="Research topic for fit evaluation",
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose output with detailed logging"
    ),
) -> None:
    """
    Calculate fit scores for research leads using Prefect flows.

    This command scores leads based on:
    - Research topic relevance (via LLM feature extraction)
    - Data completeness scoring

    Examples:
        # Score 100 unscored leads for optogenetics
        optoleads leads score-lead --limit 100 --topic optogenetics

        # Score all leads without existing scores
        optoleads leads score-lead

        # Rescore specific leads using MongoDB query
        optoleads leads score-lead --query '{"affiliation":{"$regex":"Stanford","$options":"i"}}' --overwrite
    """
    console = Console()

    if verbose:
        setup_logging(level="DEBUG", console_level="DEBUG")
    else:
        setup_logging(level="INFO", console_level="CRITICAL")

    # Display command header
    console.print(
        Panel(
            f"[bold cyan]Lead Fit Scoring[/bold cyan]\n"
            f"Topic: {topic}\n"
            f"Limit: {limit if limit > 0 else 'all unscored'} | Overwrite: {overwrite}",
            border_style="cyan",
        )
    )

    try:
        # Parse query
        query_filter = json.loads(query)

        # Determine which flow to use
        if not overwrite and query == "{}":
            # Default: score unscored leads
            console.print("\n[cyan]Scoring leads without scores...[/cyan]\n")

            with Progress(
                SpinnerColumn(),
                "[progress.description]{task.description}",
                BarColumn(),
                TextColumn("[bold green]{task.completed}"),
                console=console,
            ) as progress:
                task = progress.add_task("Scoring leads...", total=None)

                result = score_unscored_leads_flow(
                    limit=limit if limit > 0 else 100,
                    calculate_fit=True,
                    calculate_completeness=True,
                    target_topic=topic,
                )

                progress.update(task, completed=result.get("total", 0))

        else:
            # Custom query: find specific leads and score
            console.print(f"\n[cyan]Finding leads with query:[/cyan] {query_filter}\n")

            # Get leads matching query
            leads_data = find_leads(query=query_filter, limit=limit if limit > 0 else 0)

            if not leads_data:
                console.print("[yellow]No leads found matching query.[/yellow]")
                return

            console.print(f"[cyan]Found {len(leads_data)} leads to score[/cyan]\n")

            # Prepare lead IDs for batch scoring
            lead_ids = [str(lead["_id"]) for lead in leads_data]

            with Progress(
                SpinnerColumn(),
                "[progress.description]{task.description}",
                BarColumn(),
                "[progress.percentage]{task.percentage:>3.0f}%",
                TextColumn("[bold green]{task.completed}/{task.total}"),
                console=console,
            ) as progress:
                task = progress.add_task(
                    "Scoring leads...", total=len(lead_ids)
                )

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
        console.print(
            f"[bold red]Error:[/bold red] Invalid JSON query: {query}"
        )
        raise typer.Exit(code=1)
    except KeyboardInterrupt:
        console.print("\n[yellow]Scoring interrupted by user[/yellow]")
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
    summary_table.add_row(
        "Successfully Scored", f"[green]{successful:,}[/green]"
    )
    summary_table.add_row("Failed", f"[red]{failed:,}[/red]")
    summary_table.add_row("", "")  # Separator
    summary_table.add_row("Research Topic", f"[cyan]{topic}[/cyan]")

    console.print(
        "\n",
        Panel(
            summary_table,
            title="[bold green]Lead Scoring Complete[/bold green]",
            border_style="green",
        )
    )
