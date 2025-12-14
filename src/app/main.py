"""
OptoLeads - Main CLI Entry Point

This module combines all command groups into the main CLI application.
Entry point is defined in pyproject.toml as: app.main:app
"""

import typer
from typing import Optional

# Import command groups
from app.commands.fetch import fetch_command_group
from app.commands.extract import extract_command_group
from app.commands.leads import leads_command_group
from app.commands.export import export_command_group
from app.commands.maintenance.main import app as maintenance_app
from app.commands.discover_commands import app as discover_app
from app.commands.evaluate_commands import app as evaluate_app
from app.commands.datasets import app as datasets_app

# Package 5: New command groups using Prefect flows
from app.commands.enrich import enrich_command_group
from app.commands.score import score_command_group
from app.commands.validate import validate_command_group

# Create the main Typer application
app = typer.Typer(
    name="optoleads",
    help="OptoLeads - Research lead discovery and enrichment toolkit",
    add_completion=False,
)

# Add command groups
app.add_typer(
    fetch_command_group,
    name="fetch",
    help="Fetch academic papers from various sources (ArXiv, PubMed, Europe PMC)",
)

app.add_typer(
    extract_command_group,
    name="extract",
    help="Extract researcher profiles and contact information from web pages",
)

app.add_typer(
    leads_command_group,
    name="leads",
    help="Manage and enrich research leads (scoring, LinkedIn, summaries)",
)

app.add_typer(
    discover_app,
    name="discover",
    help="Discover researcher lab websites and verify leads",
)

app.add_typer(
    evaluate_app,
    name="evaluate",
    help="Evaluate research articles and researcher fit",
)

app.add_typer(
    export_command_group,
    name="export",
    help="Export data to various formats (CSV, JSON)",
)

app.add_typer(
    maintenance_app,
    name="maintenance",
    help="Maintenance, migration, and diagnostic commands",
)

app.add_typer(
    datasets_app,
    name="datasets",
    help="Manage Semantic Scholar datasets (download, update, query locally)",
)

# Package 5: New command groups using Prefect flows
app.add_typer(
    enrich_command_group,
    name="enrich",
    help="Enrich leads with additional data (LinkedIn profiles, contact info)",
)

app.add_typer(
    score_command_group,
    name="score",
    help="Score leads for fit and completeness",
)

app.add_typer(
    validate_command_group,
    name="validate",
    help="Validate configuration and system dependencies",
)


@app.callback()
def main_callback(
    version: Optional[bool] = typer.Option(
        None,
        "--version",
        "-v",
        help="Show version information",
        is_eager=True,
    ),
):
    """
    OptoLeads - CLI toolkit for sourcing, analyzing, and enriching research leads.

    Use 'optoleads <command> --help' to see available options for each command.
    """
    if version:
        typer.echo("OptoLeads v0.1.0")
        raise typer.Exit()


if __name__ == "__main__":
    app()
