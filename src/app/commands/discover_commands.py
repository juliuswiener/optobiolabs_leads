"""
CLI commands for discovering researcher lab websites.
"""

import typer
from scrapers.google_researcher_scraper import GoogleResearcherScraper
from shared.logging_setup import setup_logging
import os
from infrastructure.database.mongodb_client import get_db
from shared.config import config
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from typing import Optional

app = typer.Typer()


@app.command(
    name="find-labs",
    help="Find researcher lab websites using SearXNG, Google, or Tavily and LLM validation.",
)
def find_labs_command(
    max_researchers: int = typer.Option(
        100, "--limit", "-l", help="Maximum number of researchers to process (0 = all)."
    ),
    max_workers: int = typer.Option(
        5, "--workers", "-w", help="Number of parallel workers."
    ),
    llm_max_concurrent: int = typer.Option(
        2, "--llm-workers", help="Max concurrent requests to the LLM."
    ),
    reprocess: bool = typer.Option(
        False,
        "--reprocess",
        help="Reprocess leads that have already been through discovery.",
    ),
    search_provider: str = typer.Option(
        "searxng",
        "--provider",
        help="The search provider to use ('searxng', 'google', or 'tavily').",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Show detailed logs including LLM responses and rejection reasons.",
    ),
    db_name: Optional[str] = typer.Option(
        None, "--db-name", help="Override the database name from config/env."
    ),
):
    """
    Finds potential lab websites for researchers who are pending discovery.
    """
    # Setup logging to suppress console output
    setup_logging(level="DEBUG" if verbose else "INFO", console_level="CRITICAL")

    if db_name:
        os.environ["MONGO_DB_NAME"] = db_name

    console = Console()

    # --- API Key Pre-flight Check ---
    if search_provider == "tavily" and not config.env.tavily_api_key:
        console.print(
            "[bold red]Error: Tavily search provider selected, but TAVILY_API_KEY is not set in your .env file.[/bold red]"
        )
        raise typer.Exit(code=1)
    if search_provider == "google" and (
        not config.env.google_api_key or not config.env.google_cse_id
    ):
        console.print(
            "[bold red]Error: Google search provider selected, but GOOGLE_API_KEY or GOOGLE_CSE_ID is not set in your .env file.[/bold red]"
        )
        raise typer.Exit(code=1)
    # searxng requires no API key; assume local instance as default. No pre-flight needed.

    # --- Cleanup Stale 'in_progress' Flags ---
    console.print(
        "\n[bold yellow]Checking for stale 'in_progress' leads from previous runs...[/bold yellow]"
    )
    leads_collection = get_db()["leads"]
    cleanup_filter = {"status": "discovery_in_progress"}

    # Use $unset to return them to a pristine "never processed" state
    cleanup_update = {"$unset": {"status": ""}}

    result = leads_collection.update_many(cleanup_filter, cleanup_update)

    if result.modified_count > 0:
        console.print(f"[green]Reset {result.modified_count} stale leads.[/green]")
    else:
        console.print("[green]No stale leads found.[/green]")

    # --- Show Total Contacts Ready for Processing ---
    if not reprocess:
        processed_statuses = [
            "discovery_in_progress",  # FIX: Exclude leads currently being processed
            "discovery_lab_url_found",
            "discovery_no_lab_url_confirmed",
            "discovery_failed_no_name",
            "extraction_complete",
            "comparison_complete",
            "extraction_failed",
        ]
        ready_query = {
            "$and": [
                {"lab_url": {"$exists": False}},
                {
                    "$or": [
                        {"status": {"$nin": processed_statuses}},
                        {"status": {"$exists": False}},
                    ]
                },
            ]
        }
    else:
        ready_query = {}

    total_ready = leads_collection.count_documents(ready_query)

    if max_researchers > 0 and total_ready > max_researchers:
        console.print(
            f"\n[bold cyan]Total contacts ready for processing:[/bold cyan] [bold]{total_ready}[/bold] "
            f"(processing [yellow]{max_researchers}[/yellow] this run)"
        )
    else:
        console.print(
            f"\n[bold cyan]Total contacts ready for processing:[/bold cyan] [bold]{total_ready}[/bold]"
        )

    console.print(
        Panel(
            "🚀 Starting Researcher Lab Website Discovery 🚀",
            title="[bold cyan]OptoLeads[/bold cyan]",
            border_style="cyan",
        )
    )

    scraper = GoogleResearcherScraper(
        runtime_params={
            "max_results": max_researchers,
            "max_workers": max_workers,
            "llm_max_concurrent": llm_max_concurrent,
            "reprocess": reprocess,
            "console": console,
            "search_provider": search_provider,
            "verbose": verbose,
        }
    )

    results = scraper.find_researchers()

    # --- Final Summary ---
    summary_table = Table(show_header=True, header_style="bold magenta")
    summary_table.add_column("Metric", style="dim")
    summary_table.add_column("Value", justify="right")
    summary_table.add_row(
        "Total Researchers Processed", str(results.get("researchers_processed", 0))
    )
    summary_table.add_row("New Lab URLs Found", str(results.get("candidates_found", 0)))
    summary_table.add_row("", "")  # Separator
    summary_table.add_row("Total LLM Cost", f"${results.get('total_cost', 0.0):.6f}")
    summary_table.add_row("Total Tokens Used", f"{results.get('total_tokens', 0):,}")

    console.print(
        "\n",
        Panel(
            summary_table,
            title="[bold green]Discovery Complete[/bold green]",
            border_style="green",
        ),
    )
    console.print(
        "Run the 'extract' command to process the newly found URLs.",
        style="italic yellow",
    )


@app.command(name="check-leads", help="Diagnose the status of leads in the database.")
def check_leads_command(
    db_name: Optional[str] = typer.Option(
        None, "--db-name", help="Override the database name from config/env."
    ),
):
    """
    Connects to the database and provides a summary of the leads collection.
    """
    if db_name:
        os.environ["MONGO_DB_NAME"] = db_name

    setup_logging()
    print("Running lead diagnostics...")

    try:
        leads_collection = get_db()["leads"]
        db = leads_collection.database

        print(f"  - Database: {db.name}")
        print(f"  - Collection: {leads_collection.name}")

        total_docs = leads_collection.count_documents({})
        print(f"  - Total documents in collection: {total_docs}")

        if total_docs > 0:
            print("\n--- Sample Leads (up to 5) ---")
            sample_docs = leads_collection.find(
                {}, {"_id": 1, "status": 1}
            ).limit(5)
            for i, doc in enumerate(sample_docs):
                status = doc.get("status", "Not Set")
                print(f"  - Lead {i+1}:")
                print(f"    _id: {doc.get('_id')}")
                print(f"    status: {status}")
            print("---------------------------------")

        print("\nDiagnostic complete.")

    except Exception as e:
        print(f"\nAn error occurred during diagnostics: {e}")
        print("Please ensure your MongoDB server is running and accessible.")


if __name__ == "__main__":
    app()
