"""
Generate LLM summaries for research leads using Prefect flows.

This command generates concise one-sentence summaries for research leads using LLMs.
Features Rich UI with real-time progress tracking and comprehensive error handling.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from workflows.analysis_flows import (
    batch_generate_lead_summaries_flow,
    generate_missing_summaries_flow,
    generate_single_lead_summary_flow,
)
from shared.logging_setup import setup_logging
from operations.database import find_leads

logger = logging.getLogger(__name__)


def generate_summary_command(
    limit: int = typer.Option(
        100, "--limit", "-l", help="Maximum number of leads to process (0 = all)"
    ),
    query: str = typer.Option(
        "{}", "--query", "-q", help="JSON filter for selecting leads"
    ),
    lead_id: Optional[str] = typer.Option(
        None, "--lead-id", help="Specific lead ID to summarize"
    ),
    overwrite: bool = typer.Option(
        False, "--overwrite", help="Regenerate summaries even if they exist"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose output with detailed logging"
    ),
    db_name: Optional[str] = typer.Option(
        None, "--db-name", help="Override MongoDB database name"
    ),
) -> None:
    """
    Generate LLM summaries for research leads.

    Creates concise one-sentence summaries that characterize the researcher
    using LLM to analyze their profile data.

    Examples:
        # Generate summaries for leads without summaries
        optoleads leads generate-summary --limit 50

        # Generate summary for specific lead
        optoleads leads generate-summary --lead-id 507f1f77bcf86cd799439011

        # Regenerate summaries for specific affiliation
        optoleads leads generate-summary --query '{"affiliation":"Stanford"}' --overwrite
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
            "[bold cyan]Lead Summary Generation[/bold cyan]\n"
            f"Limit: {limit if limit > 0 else 'unlimited'} | Overwrite: {overwrite}",
            border_style="cyan",
        )
    )

    try:
        # Parse query filter
        query_filter = json.loads(query)

        # Handle single lead case
        if lead_id:
            console.print(f"\n[cyan]Generating summary for lead {lead_id}...[/cyan]\n")

            result = generate_single_lead_summary_flow(
                lead_id=lead_id,
                save_to_db=True,
            )

            if "error" in result:
                console.print(
                    f"[bold red]Error:[/bold red] {result['error']}"
                )
                raise typer.Exit(code=1)
            else:
                console.print(
                    f"[green]✓ Summary generated:[/green] {result['summary']}"
                )
                console.print(f"[dim]Confidence: {result.get('confidence', 'medium')}[/dim]")
                return

        # Handle batch processing
        if query == "{}" and not overwrite:
            # Default: summarize leads without summaries
            console.print("\n[cyan]Finding leads without summaries...[/cyan]\n")

            with Progress(
                SpinnerColumn(),
                "[progress.description]{task.description}",
                BarColumn(),
                TextColumn("[bold green]{task.completed}"),
                console=console,
            ) as progress:
                task = progress.add_task("Generating summaries...", total=None)

                result = generate_missing_summaries_flow(
                    limit=limit if limit > 0 else 100
                )

                progress.update(task, completed=result.get("total", 0))

        else:
            # Custom query: find specific leads and summarize
            if overwrite:
                query_filter.pop("summary", None)  # Remove summary filter for overwrite
            else:
                query_filter["summary"] = {"$exists": False}

            console.print(f"\n[cyan]Finding leads with query:[/cyan] {query_filter}\n")

            # Get leads matching query
            leads_data = find_leads(query=query_filter, limit=limit if limit > 0 else 0)

            if not leads_data:
                console.print("[yellow]No leads found matching query.[/yellow]")
                return

            console.print(f"[cyan]Found {len(leads_data)} leads to summarize[/cyan]\n")

            # Prepare lead IDs for batch summarization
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
                    "Generating summaries...", total=len(lead_ids)
                )

                result = batch_generate_lead_summaries_flow(
                    lead_ids=lead_ids,
                    save_to_db=True,
                )

                progress.update(task, completed=result.get("total", 0))

        # Display results
        _display_summary(result, console)

    except json.JSONDecodeError as e:
        console.print(
            Panel(
                f"[bold red]Invalid JSON query:[/bold red]\n{e}",
                border_style="red",
            )
        )
        raise typer.Exit(code=1)
    except KeyboardInterrupt:
        console.print("\n[yellow]Summary generation interrupted by user[/yellow]")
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


def _display_summary(data: dict, console: Console) -> None:
    """
    Display final summary panel.

    Args:
        data: Result data with statistics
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
        "Summaries Generated", f"[green]{successful:,}[/green]"
    )
    summary_table.add_row("Failed", f"[red]{failed:,}[/red]")

    console.print(
        "\n",
        Panel(
            summary_table,
            title="[bold green]Summary Generation Complete[/bold green]",
            border_style="green",
        ),
    )
