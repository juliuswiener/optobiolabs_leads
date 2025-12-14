"""
Merge leads collection into researchers collection.

This command:
1. For researchers that exist in both: Adds lead fields to researcher
2. For leads-only: Creates new researcher records
3. Optionally drops the leads collection
"""

import typer
from rich.console import Console
from rich.table import Table
from infrastructure.database.mongodb_client import get_db
from datetime import datetime

console = Console()


def merge_leads_to_researchers_command(
    drop_leads: bool = typer.Option(False, "--drop-leads", help="Drop leads collection after merge"),
    dry_run: bool = typer.Option(True, "--dry-run/--execute", help="Preview changes without executing")
):
    """
    Merge leads collection into researchers collection.

    Combines data from both collections to create unified researcher records.
    """
    console.print("\n[bold cyan]Merging Leads to Researchers[/bold cyan]\n")

    db = get_db()
    leads_collection = db["leads"]
    researchers_collection = db["researchers"]

    # Get all leads and researchers
    leads = {lead["name"]: lead for lead in leads_collection.find()}
    researchers = {r["name"]: r for r in researchers_collection.find()}

    lead_names = set(leads.keys())
    researcher_names = set(researchers.keys())

    overlap = lead_names & researcher_names
    leads_only = lead_names - researcher_names

    console.print(f"[bold]Analysis:[/bold]")
    console.print(f"  Leads: {len(lead_names)}")
    console.print(f"  Researchers: {len(researcher_names)}")
    console.print(f"  Overlap: {len(overlap)}")
    console.print(f"  Leads-only: {len(leads_only)}")
    console.print()

    if dry_run:
        console.print("[yellow]DRY RUN MODE - No changes will be made[/yellow]\n")

    # Track operations
    enriched = 0
    created = 0

    # 1. Enrich existing researchers with lead data
    console.print("[bold]Step 1: Enriching existing researchers with lead data[/bold]")
    for name in overlap:
        lead = leads[name]
        researcher = researchers[name]

        # Collect fields to add from lead
        updates = {}

        # Add lead-specific fields if they don't exist in researcher
        if "source" in lead and "source" not in researcher:
            updates["lead_source"] = lead["source"]

        if "affiliation" in lead and "current_affiliation" not in researcher:
            updates["current_affiliation"] = lead["affiliation"]

        if "external_ids" in lead:
            # Merge external IDs
            existing_ids = researcher.get("external_ids", {})
            lead_ids = lead["external_ids"]
            merged_ids = {**existing_ids, **lead_ids}
            if merged_ids != existing_ids:
                updates["external_ids"] = merged_ids

        # Add lead creation timestamp
        if "created_at" in lead:
            updates["lead_created_at"] = lead["created_at"]

        if updates:
            if not dry_run:
                researchers_collection.update_one(
                    {"name": name},
                    {"$set": updates}
                )
            console.print(f"  ✓ Enriched: {name[:50]}")
            enriched += 1
        else:
            console.print(f"  ⊙ Skipped: {name[:50]} (no new data)")

    # 2. Create researchers from leads-only
    console.print(f"\n[bold]Step 2: Creating researchers from {len(leads_only)} leads-only[/bold]")
    for name in leads_only:
        lead = leads[name]

        # Create basic researcher record from lead
        researcher_doc = {
            "name": name,
            "enrichment_sources": ["leads_import"],
            "created_at": datetime.utcnow(),
        }

        # Add available lead fields
        if "source" in lead:
            researcher_doc["lead_source"] = lead["source"]
        if "affiliation" in lead:
            researcher_doc["current_affiliation"] = lead["affiliation"]
        if "external_ids" in lead:
            researcher_doc["external_ids"] = lead["external_ids"]
        if "created_at" in lead:
            researcher_doc["lead_created_at"] = lead["created_at"]

        if not dry_run:
            researchers_collection.insert_one(researcher_doc)

        console.print(f"  ✓ Created: {name[:50]}")
        created += 1

    # Summary
    console.print(f"\n[bold green]Merge Summary[/bold green]")
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Operation", style="cyan")
    table.add_column("Count", justify="right", style="green")

    table.add_row("Researchers enriched", str(enriched))
    table.add_row("Researchers created", str(created))
    table.add_row("Total researchers after", str(len(researcher_names) + created))

    console.print(table)

    # 3. Drop leads collection if requested
    if drop_leads and not dry_run:
        console.print(f"\n[bold red]Dropping leads collection...[/bold red]")
        leads_collection.drop()
        console.print("[green]✓ Leads collection dropped[/green]")
    elif drop_leads and dry_run:
        console.print(f"\n[yellow]Would drop leads collection (use --execute to actually drop)[/yellow]")

    if dry_run:
        console.print(f"\n[bold yellow]DRY RUN COMPLETE[/bold yellow]")
        console.print("Run with [bold]--execute[/bold] to apply changes")
        console.print("Add [bold]--drop-leads[/bold] to also drop the leads collection")
