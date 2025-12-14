"""
Find LinkedIn profiles for leads using Prefect flows.

This command uses the enrich_missing_linkedin_flow and batch_enrich_linkedin_flow
from Package 4 to discover LinkedIn profiles via web search and update lead records.
"""

from __future__ import annotations

import json
import logging

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn

from workflows.enrichment_flow import enrich_missing_linkedin_flow, batch_enrich_linkedin_flow
from operations.database import find_leads
from shared.logging_setup import setup_logging
from shared.config import config

logger = logging.getLogger(__name__)


def find_linkedin_command(
    limit: int = typer.Option(
        10, "--limit", "-l", help="Maximum number of leads to process"
    ),
    query: str = typer.Option(
        "{}", "--query", "-q", help="JSON filter for selecting leads"
    ),
    provider: str = typer.Option(
        "auto",
        "--provider",
        "-p",
        help="Search provider: searxng, google, tavily, or auto (tries all)",
    ),
    overwrite: bool = typer.Option(
        False, "--overwrite", help="Reprocess leads with existing LinkedIn profiles"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose output with detailed logging"
    ),
) -> None:
    """
    Discover LinkedIn profiles for research leads.

    This command searches for LinkedIn profiles using web search and updates
    lead records with the best matching profile.

    Examples:
        # Process 50 leads using SearXNG
        optoleads leads find-linkedin --limit 50 --provider searxng

        # Process leads without LinkedIn using Google CSE
        optoleads leads find-linkedin --query '{"social.linkedin":{"$exists":false}}' --provider google

        # Reprocess all leads
        optoleads leads find-linkedin --overwrite --limit 0
    """
    # Setup console and logging
    console = Console()

    if verbose:
        setup_logging(level="DEBUG", console_level="DEBUG")
    else:
        setup_logging(level="INFO", console_level="CRITICAL")

    # Display command header
    console.print(
        Panel(
            "[bold cyan]LinkedIn Profile Discovery[/bold cyan]\n"
            f"Provider: {provider} | Limit: {limit if limit > 0 else 'unlimited'}",
            border_style="cyan",
        )
    )

    # Pre-flight checks
    if not _validate_provider(provider, console):
        raise typer.Exit(code=1)

    # Map provider to search engine enum
    engine_map = {
        "searxng": "searxng",
        "google": "google_cse",
        "tavily": "tavily",
        "auto": "auto",
    }
    search_engine = engine_map.get(provider, "auto")

    # Run discovery flow
    try:
        # Parse query
        query_filter = json.loads(query)

        # Determine which flow to use
        if not overwrite and query == "{}":
            # Default: enrich leads missing LinkedIn
            console.print("\n[cyan]Enriching leads without LinkedIn profiles...[/cyan]\n")

            with Progress(
                SpinnerColumn(),
                "[progress.description]{task.description}",
                console=console,
            ) as progress:
                task = progress.add_task("Discovering profiles...", total=None)

                result = enrich_missing_linkedin_flow(
                    limit=limit,
                    engine=search_engine,
                )

                progress.update(task, completed=result.get("total", 0))

        else:
            # Custom query: find specific leads and enrich
            if overwrite:
                # If overwrite, don't filter out leads with LinkedIn
                query_filter = {}

            console.print(f"\n[cyan]Finding leads with query:[/cyan] {query_filter}\n")

            # Get leads matching query
            leads_data = find_leads(query=query_filter, limit=limit)

            if not leads_data:
                console.print("[yellow]No leads found matching query.[/yellow]")
                return

            console.print(f"[cyan]Found {len(leads_data)} leads to process[/cyan]\n")

            # Prepare leads for batch enrichment
            leads_to_enrich = [
                {
                    "lead_id": str(lead.get("_id")),
                    "name": lead.get("name") or "",
                    "affiliation": lead.get("affiliation") or "",
                }
                for lead in leads_data
            ]

            with Progress(
                SpinnerColumn(),
                "[progress.description]{task.description}",
                BarColumn(),
                "[progress.percentage]{task.percentage:>3.0f}%",
                TextColumn("[bold green]{task.completed}/{task.total}"),
                console=console,
            ) as progress:
                task = progress.add_task(
                    "Discovering profiles...", total=len(leads_to_enrich)
                )

                result = batch_enrich_linkedin_flow(
                    leads=leads_to_enrich,
                    engine=search_engine,
                    save_to_db=True,
                )

                progress.update(task, completed=result.get("total", 0))

        # Display results
        _display_summary(result, console)

    except json.JSONDecodeError:
        console.print(
            f"[bold red]Error:[/bold red] Invalid JSON query: {query}"
        )
        raise typer.Exit(code=1)
    except KeyboardInterrupt:
        console.print("\n[yellow]Discovery interrupted by user[/yellow]")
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


def _validate_provider(provider: str, console: Console) -> bool:
    """
    Validate search provider and check API keys.

    Args:
        provider: Search provider name
        console: Rich console for output

    Returns:
        True if valid, False otherwise
    """
    valid_providers = ["searxng", "google", "tavily", "auto"]

    if provider not in valid_providers:
        console.print(
            f"[bold red]Error:[/bold red] Invalid provider '{provider}'. "
            f"Must be one of: {', '.join(valid_providers)}"
        )
        return False

    # Check provider-specific requirements
    if provider == "google":
        if not config.env.google_api_key or not config.env.google_cse_id:
            console.print(
                "[bold red]Error:[/bold red] Google CSE requires "
                "GOOGLE_API_KEY and GOOGLE_CSE_ID environment variables"
            )
            return False

    elif provider == "tavily":
        if not config.env.tavily_api_key:
            console.print(
                "[bold red]Error:[/bold red] Tavily requires "
                "TAVILY_API_KEY environment variable"
            )
            return False

    return True


def _display_summary(data: dict, console: Console) -> None:
    """
    Display final summary panel.

    Args:
        data: Result data with statistics
        console: Rich console for output
    """
    summary_table = Table(show_header=True, header_style="bold magenta")
    summary_table.add_column("Metric", style="dim", width=25)
    summary_table.add_column("Value", justify="right")

    summary_table.add_row("Total Processed", f"{data.get('total', 0):,}")
    summary_table.add_row(
        "Profiles Found", f"[green]{data.get('enriched', 0):,}[/green]"
    )
    summary_table.add_row(
        "Not Found", f"[yellow]{data.get('failed', 0):,}[/yellow]"
    )

    # Add cost information if available
    search_count = data.get('search_count', 0)
    search_cost = data.get('search_cost_usd', 0.0)

    if search_count > 0 or search_cost > 0:
        summary_table.add_row("─" * 25, "─" * 10)  # Separator
        summary_table.add_row("Search API Calls", f"{search_count:,}")
        summary_table.add_row(
            "Search API Cost", f"[cyan]${search_cost:.6f}[/cyan]"
        )

    console.print(
        "\n",
        Panel(
            summary_table,
            title="[bold green]LinkedIn Discovery Complete[/bold green]",
            border_style="green",
        )
    )
