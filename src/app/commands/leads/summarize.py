"""
Example command showing how to use the summary feature using Prefect flows.
This is for demonstration purposes only.
"""

from __future__ import annotations

import typer
from rich.console import Console

from workflows.analysis_flows import generate_single_lead_summary_flow


def example_summarize_command(
    name: str = typer.Option(
        "John Doe", "--name", "-n", help="Name of the person to summarize"
    ),
    role: str = typer.Option("Professor", "--role", "-r", help="Role of the person"),
    affiliation: str = typer.Option(
        "University of Toronto", "--affiliation", "-a", help="Affiliation of the person"
    ),
    research_fields: str = typer.Option(
        "optogenetics,neuroscience",
        "--research-fields",
        "-f",
        help="Research fields (comma-separated)",
    ),
    lead_id: str = typer.Option(
        ..., "--lead-id", "-id", help="MongoDB lead ID to summarize"
    ),
):
    """
    Example command demonstrating the summary generation feature.

    This is a demonstration of how the summary feature works using Prefect flows.

    Example:
        optoleads leads summarize --lead-id abc123
    """
    console = Console()

    console.print(f"[cyan]Generating summary for lead {lead_id}...[/cyan]")

    # Generate summary using Prefect flow
    result = generate_single_lead_summary_flow(
        lead_id=lead_id,
        save_to_db=True,
    )

    if "error" in result:
        console.print(f"[red]Failed to generate summary:[/red] {result['error']}")
        raise typer.Exit(code=1)
    else:
        console.print(f"[green]Generated summary:[/green] {result['summary']}")
        console.print(f"[dim]Confidence: {result.get('confidence', 'unknown')}[/dim]")
