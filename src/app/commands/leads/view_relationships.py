"""
CLI commands for viewing and querying researcher relationships.
"""

import logging
from typing import Optional

import typer
from bson import ObjectId
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text

from shared.relationship_handler import (
    get_lead_relationships,
    get_coauthors,
    get_lab_members,
    find_research_clusters,
    calculate_network_influence,
)
from infrastructure.database.repositories.lead_repository import LeadRepository
from infrastructure.database.repositories.relationship_repository import RelationshipRepository

logger = logging.getLogger(__name__)
console = Console()


def view_relationships_command(
    lead_id: str = typer.Argument(..., help="Lead ID to view relationships for"),
    relationship_type: Optional[str] = typer.Option(
        None, "--type", "-t", help="Filter by relationship type (co_author, same_lab, etc.)"
    ),
) -> None:
    """
    View all relationships for a specific lead.

    Shows detailed information about the lead's connections to other researchers,
    including relationship types, evidence, and strength scores.

    Example:
        optoleads leads view-relationships 507f1f77bcf86cd799439011
        optoleads leads view-relationships 507f1f77bcf86cd799439011 --type co_author
    """
    console.print(f"\n[bold cyan]Fetching relationships for lead: {lead_id}[/bold cyan]\n")

    try:
        lead_oid = ObjectId(lead_id)
    except Exception:
        console.print(f"[red]Error:[/red] Invalid lead ID format: {lead_id}")
        raise typer.Exit(1)

    # Get lead info
    lead_repo = LeadRepository()
    lead = lead_repo.find_one({"_id": lead_oid})
    if not lead:
        console.print(f"[red]Error:[/red] Lead not found: {lead_id}")
        raise typer.Exit(1)

    lead_name = lead.get("name", "Unknown")
    console.print(
        Panel(f"[bold]{lead_name}[/bold]\nLead ID: {lead_id}", title="Lead Information")
    )

    # Get relationships
    relationships = get_lead_relationships(lead_oid, relationship_type)

    if not relationships:
        filter_msg = f" of type '{relationship_type}'" if relationship_type else ""
        console.print(f"\n[yellow]No relationships found{filter_msg}.[/yellow]\n")
        return

    # Calculate network influence
    influence_score = calculate_network_influence(lead_oid)
    console.print(f"\n[bold]Network Influence Score:[/bold] {influence_score:.2f}\n")

    # Create table
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Type", style="cyan")
    table.add_column("Connected Lead", style="green")
    table.add_column("Strength", justify="right", style="yellow")
    table.add_column("Evidence", style="white")

    for rel in relationships:
        # Determine which lead is the "other" one
        other_id = rel.lead_id_b if rel.lead_id_a == lead_oid else rel.lead_id_a
        other_lead = lead_repo.find_one({"_id": other_id})
        other_name = other_lead.get("name", "Unknown") if other_lead else "Unknown"

        # Format evidence
        evidence_list = []
        for ev in rel.evidence[:3]:  # Show first 3 pieces of evidence
            evidence_list.append(f"{ev.source}: {ev.details[:50]}...")

        evidence_str = "\n".join(evidence_list)
        if len(rel.evidence) > 3:
            evidence_str += f"\n+ {len(rel.evidence) - 3} more..."

        table.add_row(
            rel.relationship_type,
            f"{other_name}\n({str(other_id)[:8]}...)",
            f"{rel.strength:.2f}",
            evidence_str,
        )

    console.print(table)
    console.print(f"\n[bold]Total relationships found:[/bold] {len(relationships)}\n")


def view_coauthors_command(
    lead_id: str = typer.Argument(..., help="Lead ID to view co-authors for"),
) -> None:
    """
    View all co-authors for a specific lead.

    Shows researchers who have co-authored papers with this lead.

    Example:
        optoleads leads view-coauthors 507f1f77bcf86cd799439011
    """
    console.print(f"\n[bold cyan]Fetching co-authors for lead: {lead_id}[/bold cyan]\n")

    try:
        lead_oid = ObjectId(lead_id)
    except Exception:
        console.print(f"[red]Error:[/red] Invalid lead ID format: {lead_id}")
        raise typer.Exit(1)

    # Get lead info
    lead_repo = LeadRepository()
    lead = lead_repo.find_one({"_id": lead_oid})
    if not lead:
        console.print(f"[red]Error:[/red] Lead not found: {lead_id}")
        raise typer.Exit(1)

    lead_name = lead.get("name", "Unknown")
    console.print(Panel(f"[bold]{lead_name}[/bold]", title="Lead Information"))

    # Get co-authors
    coauthor_ids = get_coauthors(lead_oid)

    if not coauthor_ids:
        console.print(f"\n[yellow]No co-authors found.[/yellow]\n")
        return

    # Create table
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("#", justify="right", style="dim")
    table.add_column("Co-author Name", style="green")
    table.add_column("Lead ID", style="cyan")
    table.add_column("Affiliation", style="white")

    for idx, coauthor_id in enumerate(coauthor_ids, 1):
        coauthor = lead_repo.find_one({"_id": coauthor_id})
        if coauthor:
            name = coauthor.get("name", "Unknown")
            affiliation = coauthor.get("affiliation") or coauthor.get("institution", "N/A")
            table.add_row(str(idx), name, str(coauthor_id), str(affiliation))

    console.print(f"\n{table}")
    console.print(f"\n[bold]Total co-authors:[/bold] {len(coauthor_ids)}\n")


def view_lab_members_command(
    lead_id: str = typer.Argument(..., help="Lead ID to view lab members for"),
) -> None:
    """
    View all lab members for a specific lead.

    Shows researchers who share the same lab website as this lead.

    Example:
        optoleads leads view-lab-members 507f1f77bcf86cd799439011
    """
    console.print(f"\n[bold cyan]Fetching lab members for lead: {lead_id}[/bold cyan]\n")

    try:
        lead_oid = ObjectId(lead_id)
    except Exception:
        console.print(f"[red]Error:[/red] Invalid lead ID format: {lead_id}")
        raise typer.Exit(1)

    # Get lead info
    lead_repo = LeadRepository()
    lead = lead_repo.find_one({"_id": lead_oid})
    if not lead:
        console.print(f"[red]Error:[/red] Lead not found: {lead_id}")
        raise typer.Exit(1)

    lead_name = lead.get("name", "Unknown")
    lab_url = lead.get("lab_url", "Unknown")
    console.print(
        Panel(
            f"[bold]{lead_name}[/bold]\nLab URL: {lab_url}",
            title="Lead Information",
        )
    )

    # Get lab member IDs
    member_ids = get_lab_members(lead_oid)

    if not member_ids:
        console.print(f"\n[yellow]No lab members found.[/yellow]\n")
        return

    # Get full lead records
    members = [lead_repo.find_one({"_id": mid}) for mid in member_ids]
    members = [m for m in members if m]  # Filter out None

    # Create table
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("#", justify="right", style="dim")
    table.add_column("Lab Member Name", style="green")
    table.add_column("Lead ID", style="cyan")
    table.add_column("Role/Status", style="white")

    for idx, member in enumerate(members, 1):
        name = member.get("name", "Unknown")
        role = member.get("role") or member.get("status", "N/A")
        table.add_row(str(idx), name, str(member.get("_id")), str(role))

    console.print(f"\n{table}")
    console.print(f"\n[bold]Total lab members:[/bold] {len(members)}\n")


def view_clusters_command(
    min_size: int = typer.Option(3, "--min-size", "-s", help="Minimum cluster size"),
    min_strength: float = typer.Option(
        0.7, "--min-strength", "-m", help="Minimum relationship strength (0.0-1.0)"
    ),
) -> None:
    """
    Find and display research clusters (connected groups of researchers).

    Identifies groups of researchers connected by strong relationships,
    which often represent labs, research groups, or close collaborators.

    Example:
        optoleads leads view-clusters
        optoleads leads view-clusters --min-size 5 --min-strength 0.8
    """
    console.print(
        f"\n[bold cyan]Finding research clusters (min_size={min_size}, min_strength={min_strength})...[/bold cyan]\n"
    )

    clusters = find_research_clusters(min_size=min_size, min_strength=min_strength)

    if not clusters:
        console.print(
            f"[yellow]No clusters found with the specified criteria.[/yellow]\n"
        )
        return

    console.print(f"[bold]Found {len(clusters)} research clusters:[/bold]\n")

    lead_repo = LeadRepository()

    for cluster_idx, cluster in enumerate(clusters, 1):
        console.print(f"\n[bold cyan]Cluster {cluster_idx}[/bold cyan] ({len(cluster)} members)")

        # Get lead details for cluster members
        cluster_leads = []
        for lead_id in cluster:
            lead = lead_repo.find_one({"_id": lead_id})
            if lead:
                cluster_leads.append(lead)

        # Find common lab URL if any
        lab_urls = [lead.get("lab_url") for lead in cluster_leads if lead.get("lab_url")]
        common_lab = max(set(lab_urls), key=lab_urls.count) if lab_urls else None

        if common_lab:
            console.print(f"  [dim]Common lab URL:[/dim] {common_lab}")

        # Create table for cluster members
        table = Table(show_header=True, header_style="bold magenta", box=None)
        table.add_column("Name", style="green")
        table.add_column("Affiliation", style="white")
        table.add_column("Lab URL", style="cyan", max_width=40)

        for lead in cluster_leads[:10]:  # Show first 10 members
            name = lead.get("name", "Unknown")
            affiliation = lead.get("affiliation") or lead.get("institution", "N/A")
            lab_url = lead.get("lab_url", "N/A")
            if len(lab_url) > 40:
                lab_url = lab_url[:37] + "..."
            table.add_row(name, str(affiliation), lab_url)

        if len(cluster_leads) > 10:
            table.add_row(
                f"... and {len(cluster_leads) - 10} more members",
                "",
                "",
                style="dim",
            )

        console.print(table)

    console.print()


def relationship_stats_command() -> None:
    """
    Show statistics about relationships in the database.

    Displays counts by relationship type, strength distribution,
    and other aggregate statistics.

    Example:
        optoleads leads relationship-stats
    """
    console.print("\n[bold cyan]Relationship Statistics[/bold cyan]\n")

    repo = RelationshipRepository()

    # Count by type
    types = ["co_author", "same_lab", "same_department", "same_institution", "advisor_advisee"]

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Relationship Type", style="cyan")
    table.add_column("Count", justify="right", style="green")

    total = 0
    for rel_type in types:
        count = len(repo.find_by_type(rel_type, limit=100000))
        table.add_row(rel_type, str(count))
        total += count

    table.add_row("[bold]TOTAL[/bold]", f"[bold]{total}[/bold]", style="bold yellow")

    console.print(table)

    # Strength distribution
    console.print("\n[bold]Strength Distribution:[/bold]")
    strong_rels = len(repo.find_strong_relationships(min_strength=0.7, limit=100000))
    console.print(f"  Strong relationships (≥0.7): {strong_rels}")

    console.print()
