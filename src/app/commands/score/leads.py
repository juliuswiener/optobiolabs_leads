"""
Lead scoring commands using Prefect flows.

This module provides CLI commands for scoring leads based on fit
and completeness using the Package 4 scoring flows.
"""

import typer
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.panel import Panel

from workflows.scoring_flow import (
    batch_score_leads_flow,
    score_unscored_leads_flow,
    rescore_all_leads_flow,
)
from operations.database import find_leads

console = Console()


def score_leads(
    limit: int = typer.Option(10, help="Maximum number of leads to score"),
    unscored_only: bool = typer.Option(True, help="Only score leads without scores"),
    calculate_fit: bool = typer.Option(True, help="Calculate fit score (LLM-based)"),
    calculate_completeness: bool = typer.Option(True, help="Calculate completeness score"),
    target_topic: str = typer.Option("optogenetics", help="Target research topic for fit scoring"),
):
    """
    Score leads for fit and completeness.

    Calculates fit scores (relevance to target topic) and completeness scores
    (data quality) for research leads.

    Example:
        optoleads score leads --limit 20
        optoleads score leads --limit 50 --no-calculate-fit
        optoleads score leads --limit 10 --target-topic "neuroscience"
    """
    console.print("\n[bold blue]Lead Scoring[/bold blue]\n")

    if not calculate_fit and not calculate_completeness:
        console.print("[red]Error: Must calculate at least one score type.[/red]")
        return

    score_types = []
    if calculate_fit:
        score_types.append("fit")
    if calculate_completeness:
        score_types.append("completeness")

    console.print(f"Calculating {' and '.join(score_types)} scores...")
    console.print(f"Target topic: [cyan]{target_topic}[/cyan]")

    if unscored_only:
        console.print(f"Scoring up to {limit} unscored leads...\n")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Scoring leads...", total=limit)

            # Run scoring flow
            result = score_unscored_leads_flow(
                limit=limit,
                calculate_fit=calculate_fit,
                calculate_completeness=calculate_completeness,
                target_topic=target_topic,
            )

            progress.update(task, completed=result['total'])

    else:
        # Score all leads (up to limit)
        console.print(f"Finding up to {limit} leads to score...\n")

        # Get leads
        leads_data = find_leads(query={}, limit=limit)

        if not leads_data:
            console.print("[yellow]No leads found to score.[/yellow]")
            return

        # Get lead IDs
        lead_ids = [str(lead["_id"]) for lead in leads_data]

        console.print(f"Found {len(lead_ids)} leads. Scoring...\n")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Scoring leads...", total=len(lead_ids))

            # Run batch scoring
            result = batch_score_leads_flow(
                lead_ids=lead_ids,
                calculate_fit=calculate_fit,
                calculate_completeness=calculate_completeness,
                target_topic=target_topic,
                save_to_db=True,
            )

            progress.update(task, completed=result['total'])

    # Display results
    console.print("\n[bold green]Scoring Complete![/bold green]")
    console.print(f"Total leads processed: {result['total']}")
    console.print(f"Successfully scored: {result['successful']}")
    console.print(f"Failed: {result['failed']}")

    # Show sample of scored leads
    if result.get('results') and result['successful'] > 0:
        console.print("\n[bold]Sample of scored leads:[/bold]")

        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Lead ID", style="dim", width=10)

        if calculate_fit:
            table.add_column("Fit Score", justify="right", style="cyan")
        if calculate_completeness:
            table.add_column("Completeness", justify="right", style="green")

        table.add_column("Status", style="yellow")

        successful_results = [r for r in result['results'][:10] if 'error' not in r]

        for r in successful_results:
            row = [r.get('lead_id', 'N/A')[:10]]

            if calculate_fit:
                fit_score = r.get('fit_score')
                if fit_score is not None:
                    row.append(f"{fit_score:.1f}")
                else:
                    row.append("N/A")

            if calculate_completeness:
                comp_score = r.get('completeness_score')
                if comp_score is not None:
                    row.append(f"{comp_score:.1f}")
                else:
                    row.append("N/A")

            status = "✓ Updated" if r.get('updated') else "○ Calculated"
            row.append(status)

            table.add_row(*row)

        console.print(table)

    # Show statistics
    if result.get('results') and calculate_fit and calculate_completeness:
        fit_scores = [r.get('fit_score') for r in result['results'] if r.get('fit_score') is not None]
        comp_scores = [r.get('completeness_score') for r in result['results'] if r.get('completeness_score') is not None]

        if fit_scores and comp_scores:
            avg_fit = sum(fit_scores) / len(fit_scores)
            avg_comp = sum(comp_scores) / len(comp_scores)

            stats_text = f"""
Average Fit Score: {avg_fit:.1f}/100
Average Completeness: {avg_comp:.1f}/100
            """

            console.print(Panel(stats_text.strip(), title="Score Statistics", border_style="green"))


def rescore_leads(
    limit: int = typer.Option(100, help="Maximum number of leads to rescore"),
    target_topic: str = typer.Option("optogenetics", help="Target research topic"),
    confirm: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt"),
):
    """
    Recalculate scores for all leads.

    Useful after updating scoring algorithms or weights.
    This will overwrite existing scores.

    Example:
        optoleads score rescore --limit 50
        optoleads score rescore --limit 100 --yes
    """
    console.print("\n[bold yellow]Rescore All Leads[/bold yellow]\n")
    console.print(f"[yellow]Warning: This will recalculate scores for up to {limit} leads.[/yellow]")
    console.print("[yellow]Existing scores will be overwritten.[/yellow]\n")

    if not confirm:
        confirm_input = typer.confirm("Are you sure you want to continue?")
        if not confirm_input:
            console.print("[dim]Cancelled.[/dim]")
            return

    console.print(f"Rescoring up to {limit} leads...\n")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Rescoring leads...", total=limit)

        # Run rescoring flow
        result = rescore_all_leads_flow(limit=limit, target_topic=target_topic)

        progress.update(task, completed=result['total'])

    # Display results
    console.print("\n[bold green]Rescoring Complete![/bold green]")
    console.print(f"Total leads processed: {result['total']}")
    console.print(f"Successfully rescored: {result['successful']}")
    console.print(f"Failed: {result['failed']}")


def score_by_ids(
    lead_ids: str = typer.Argument(..., help="Comma-separated list of lead IDs to score"),
    calculate_fit: bool = typer.Option(True, help="Calculate fit score"),
    calculate_completeness: bool = typer.Option(True, help="Calculate completeness score"),
    target_topic: str = typer.Option("optogenetics", help="Target research topic"),
):
    """
    Score specific leads by their MongoDB IDs.

    Provide a comma-separated list of lead IDs to score.

    Example:
        optoleads score by-ids "507f1f77bcf86cd799439011,507f1f77bcf86cd799439012"
    """
    console.print("\n[bold blue]Score Leads by IDs[/bold blue]\n")

    # Parse lead IDs
    ids = [id.strip() for id in lead_ids.split(',')]
    console.print(f"Scoring {len(ids)} leads...")

    if not calculate_fit and not calculate_completeness:
        console.print("[red]Error: Must calculate at least one score type.[/red]")
        return

    # Run batch scoring
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task(f"Scoring {len(ids)} leads...", total=None)

        result = batch_score_leads_flow(
            lead_ids=ids,
            calculate_fit=calculate_fit,
            calculate_completeness=calculate_completeness,
            target_topic=target_topic,
            save_to_db=True,
        )

        progress.update(task, completed=True)

    # Display results
    console.print("\n[bold green]Scoring Complete![/bold green]")
    console.print(f"Successfully scored: {result['successful']}/{result['total']}")

    # Show details
    if result.get('results'):
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Lead ID", style="dim")

        if calculate_fit:
            table.add_column("Fit Score", justify="right", style="cyan")
        if calculate_completeness:
            table.add_column("Completeness", justify="right", style="green")

        for r in result['results']:
            if 'error' in r:
                continue

            row = [r.get('lead_id', 'N/A')[:12] + "..."]

            if calculate_fit:
                fit_score = r.get('fit_score')
                if fit_score is not None:
                    row.append(f"{fit_score:.1f}")
                else:
                    row.append("N/A")

            if calculate_completeness:
                comp_score = r.get('completeness_score')
                if comp_score is not None:
                    row.append(f"{comp_score:.1f}")
                else:
                    row.append("N/A")

            table.add_row(*row)

        console.print(table)
