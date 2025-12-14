"""
Database statistics command using Prefect flows.

This command provides comprehensive statistics about the database including
collection counts, data quality metrics, and derived statistics.
"""

from __future__ import annotations

import logging

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from workflows.maintenance_flows import database_statistics_flow
from shared.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def db_stats(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
):
    """
    Analyze database statistics and report on collection contents.

    Provides comprehensive statistics including:
    - Collection document counts
    - Lead data quality metrics (email, phone, LinkedIn, scores)
    - Article statistics (DOI, evaluations, sources)
    - Average publications per researcher

    Example:
        optoleads maintenance db-stats -v
    """
    console = Console()

    if verbose:
        setup_logging(level="DEBUG", console_level="DEBUG")
    else:
        setup_logging(level="INFO", console_level="CRITICAL")

    # Display command header
    console.print(
        Panel(
            "[bold cyan]Database Statistics[/bold cyan]\n"
            "Analyze database statistics and collection contents",
            border_style="cyan",
        )
    )

    try:
        # Execute the flow
        result = database_statistics_flow()

        # Display database info
        console.print(f"\n[bold]Database:[/bold] {result['db_name']}")
        console.print(f"[dim]Generated: {result['timestamp']}[/dim]\n")

        # Create articles table
        articles_table = Table(title="[bold magenta]Articles Statistics[/bold magenta]", show_header=True)
        articles_table.add_column("Metric", style="dim")
        articles_table.add_column("Count", justify="right")
        articles_table.add_column("Percentage", justify="right")

        article_stats = result["article_statistics"]
        total_articles = article_stats["total"]

        articles_table.add_row("Total Articles", f"{total_articles:,}", "100%")
        articles_table.add_row(
            "With DOI",
            f"{article_stats['with_doi']:,}",
            f"{article_stats['percentage_with_doi']:.1f}%",
        )
        articles_table.add_row(
            "With Evaluations",
            f"{article_stats['with_evaluations']:,}",
            f"{(article_stats['with_evaluations'] / total_articles * 100) if total_articles > 0 else 0:.1f}%",
        )

        # Add source breakdown
        if article_stats.get("by_source"):
            articles_table.add_row("", "", "")  # Separator
            for source, count in article_stats["by_source"].items():
                articles_table.add_row(
                    f"  Source: {source}",
                    f"{count:,}",
                    f"{(count / total_articles * 100) if total_articles > 0 else 0:.1f}%",
                )

        console.print(articles_table)
        console.print()

        # Create leads table
        leads_table = Table(title="[bold green]Leads Statistics[/bold green]", show_header=True)
        leads_table.add_column("Metric", style="dim")
        leads_table.add_column("Count", justify="right")
        leads_table.add_column("Percentage", justify="right")

        lead_stats = result["lead_statistics"]
        total_leads = lead_stats["total"]

        leads_table.add_row("Total Leads", f"{total_leads:,}", "100%")
        leads_table.add_row(
            "With Email",
            f"{lead_stats['with_email']:,}",
            f"{lead_stats['percentage_with_email']:.1f}%",
        )
        leads_table.add_row(
            "With Phone",
            f"{lead_stats['with_phone']:,}",
            f"{lead_stats['percentage_with_phone']:.1f}%",
        )
        leads_table.add_row(
            "With LinkedIn",
            f"{lead_stats['with_linkedin']:,}",
            f"{lead_stats['percentage_with_linkedin']:.1f}%",
        )
        leads_table.add_row("", "", "")  # Separator
        leads_table.add_row(
            "With Fit Score",
            f"{lead_stats['with_fit_score']:,}",
            f"{lead_stats['percentage_scored']:.1f}%",
        )
        leads_table.add_row(
            "With Completeness",
            f"{lead_stats['with_completeness_score']:,}",
            f"{(lead_stats['with_completeness_score'] / total_leads * 100) if total_leads > 0 else 0:.1f}%",
        )
        if "with_summary" in lead_stats:
            leads_table.add_row(
                "With Summary",
                f"{lead_stats['with_summary']:,}",
                f"{(lead_stats['with_summary'] / total_leads * 100) if total_leads > 0 else 0:.1f}%",
            )

        console.print(leads_table)
        console.print()

        # Create derived statistics table
        derived_table = Table(title="[bold yellow]Derived Metrics[/bold yellow]", show_header=True)
        derived_table.add_column("Metric", style="dim")
        derived_table.add_column("Value", justify="right")

        derived_table.add_row(
            "Avg Publications per Researcher",
            f"{result['avg_publications_per_researcher']:.2f}",
        )

        console.print(derived_table)

        # Display collection counts if verbose
        if verbose:
            console.print("\n[bold]Collection Counts:[/bold]")
            for collection, count in result["collection_counts"].items():
                console.print(f"  [dim]{collection}:[/dim] {count:,}")

    except KeyboardInterrupt:
        console.print("\n[yellow]Statistics generation interrupted by user[/yellow]")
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
