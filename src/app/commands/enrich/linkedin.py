"""
LinkedIn profile enrichment commands using Prefect flows.

This module provides CLI commands for enriching lead data with LinkedIn profiles
using the Package 4 enrichment flows.
"""

import typer
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

from workflows.enrichment_flow import (
    batch_enrich_linkedin_flow,
    enrich_missing_linkedin_flow,
)
from operations.database import find_leads

console = Console()


def enrich_linkedin(
    limit: int = typer.Option(10, help="Maximum number of leads to enrich"),
    engine: str = typer.Option("auto", help="Search engine to use (auto, google_cse, searxng)"),
    missing_only: bool = typer.Option(True, help="Only enrich leads missing LinkedIn profiles"),
):
    """
    Enrich leads with LinkedIn profile URLs.

    Searches for LinkedIn profiles for researchers and updates the database.
    By default, only processes leads that don't have LinkedIn profiles yet.

    Example:
        optoleads enrich linkedin --limit 20
        optoleads enrich linkedin --limit 50 --engine searxng
        optoleads enrich linkedin --limit 10 --no-missing-only
    """
    console.print("\n[bold blue]LinkedIn Profile Enrichment[/bold blue]\n")

    if missing_only:
        console.print(f"Enriching up to {limit} leads missing LinkedIn profiles...")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("Enriching leads...", total=None)

            # Run enrichment flow
            result = enrich_missing_linkedin_flow(limit=limit, engine=engine)

            progress.update(task, completed=True)

        # Display results
        console.print("\n[bold green]Enrichment Complete![/bold green]")
        console.print(f"Total leads processed: {result['total']}")
        console.print(f"Successfully enriched: {result['enriched']}")
        console.print(f"Failed: {result['failed']}")

        if result['enriched'] > 0:
            console.print(f"\n[green]✓ {result['enriched']} leads now have LinkedIn profiles![/green]")

    else:
        # Enrich all leads (up to limit)
        console.print(f"Finding up to {limit} leads to enrich...")

        # Get leads
        leads_data = find_leads(query={}, limit=limit)

        if not leads_data:
            console.print("[yellow]No leads found to enrich.[/yellow]")
            return

        # Prepare lead list
        leads = []
        for lead in leads_data:
            leads.append({
                "lead_id": str(lead["_id"]),
                "name": lead.get("name"),
                "affiliation": lead.get("affiliation"),
            })

        console.print(f"Found {len(leads)} leads. Enriching...")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task(f"Enriching {len(leads)} leads...", total=None)

            # Run batch enrichment
            result = batch_enrich_linkedin_flow(
                leads=leads,
                engine=engine,
                save_to_db=True,
            )

            progress.update(task, completed=True)

        # Display results
        console.print("\n[bold green]Enrichment Complete![/bold green]")
        console.print(f"Total leads processed: {result['total']}")
        console.print(f"Successfully enriched: {result['enriched']}")
        console.print(f"Failed: {result['failed']}")

    # Show sample of enriched leads
    if result.get('results') and result['enriched'] > 0:
        console.print("\n[bold]Sample of enriched leads:[/bold]")

        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Name", style="cyan")
        table.add_column("Affiliation", style="green")
        table.add_column("LinkedIn", style="blue")

        enriched_results = [r for r in result['results'][:5] if r.get('updated') or r.get('best_match')]

        for r in enriched_results:
            linkedin_url = r.get('best_match', 'N/A')
            if linkedin_url and len(linkedin_url) > 50:
                linkedin_url = linkedin_url[:47] + "..."

            table.add_row(
                r.get('lead_name', 'N/A'),
                r.get('affiliation', 'N/A')[:30] if r.get('affiliation') else 'N/A',
                linkedin_url,
            )

        console.print(table)


def enrich_linkedin_by_ids(
    lead_ids: str = typer.Argument(..., help="Comma-separated list of lead IDs to enrich"),
    engine: str = typer.Option("auto", help="Search engine to use"),
):
    """
    Enrich specific leads by their MongoDB IDs.

    Provide a comma-separated list of lead IDs to enrich.

    Example:
        optoleads enrich linkedin-by-ids "507f1f77bcf86cd799439011,507f1f77bcf86cd799439012"
    """
    console.print("\n[bold blue]LinkedIn Enrichment by IDs[/bold blue]\n")

    # Parse lead IDs
    ids = [id.strip() for id in lead_ids.split(',')]
    console.print(f"Enriching {len(ids)} leads...")

    # Get lead data for these IDs
    from src.tasks.database import get_lead_by_id

    leads = []
    for lead_id in ids:
        lead_data = get_lead_by_id(lead_id)
        if lead_data:
            leads.append({
                "lead_id": lead_id,
                "name": lead_data.get("name"),
                "affiliation": lead_data.get("affiliation"),
            })
        else:
            console.print(f"[yellow]Warning: Lead {lead_id} not found[/yellow]")

    if not leads:
        console.print("[red]No valid leads found for the provided IDs.[/red]")
        return

    # Run enrichment
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task(f"Enriching {len(leads)} leads...", total=None)

        result = batch_enrich_linkedin_flow(
            leads=leads,
            engine=engine,
            save_to_db=True,
        )

        progress.update(task, completed=True)

    # Display results
    console.print("\n[bold green]Enrichment Complete![/bold green]")
    console.print(f"Successfully enriched: {result['enriched']}/{result['total']}")

    # Show details
    if result.get('results'):
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Lead ID", style="dim")
        table.add_column("Name", style="cyan")
        table.add_column("Status", style="green")
        table.add_column("LinkedIn", style="blue")

        for r in result['results']:
            status = "✓ Enriched" if r.get('updated') else "✗ Not found"
            status_color = "green" if r.get('updated') else "red"

            linkedin_url = r.get('best_match', 'N/A')
            if linkedin_url and len(linkedin_url) > 40:
                linkedin_url = linkedin_url[:37] + "..."

            table.add_row(
                r.get('lead_id', 'N/A')[:8] + "...",
                r.get('lead_name', 'N/A'),
                f"[{status_color}]{status}[/{status_color}]",
                linkedin_url,
            )

        console.print(table)
