"""
Fetch papers based on Semantic Scholar recommendations.
"""

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from typing import Optional

from workflows.fetch_papers_from_recommendations_flow import fetch_papers_from_recommendations_flow

console = Console()
app = typer.Typer()


@app.command("recommendations")
def fetch_recommendations_command(
    topic: str = typer.Option(
        "optogenetics",
        "--topic",
        "-t",
        help="Topic for paper selection (must match evaluation topic key)",
    ),
    top_n: int = typer.Option(
        5,
        "--top-n",
        "-n",
        help="Number of top-scored papers to use as seeds",
    ),
    limit: int = typer.Option(
        100,
        "--limit",
        "-l",
        help="Maximum recommendations to fetch (max 500)",
    ),
    pool: str = typer.Option(
        "all-cs",
        "--pool",
        "-p",
        help="S2 recommendation pool ('recent' or 'all-cs')",
    ),
    no_store: bool = typer.Option(
        False,
        "--no-store",
        help="Don't store papers to database (dry run)",
    ),
    api_key: Optional[str] = typer.Option(
        None,
        "--api-key",
        help="Semantic Scholar API key (for higher rate limits)",
    ),
):
    """
    Fetch papers based on recommendations from highly-scored seed papers.

    This command:
    1. Selects top N highly-scored papers from database (weighted by recency + type + eval score)
    2. Gets recommendations from Semantic Scholar for those papers
    3. Filters out papers already in database
    4. Stores new papers to MongoDB

    Example:
        # Fetch 100 recommendations based on top 5 optogenetics papers
        optoleads fetch recommendations --topic optogenetics --top-n 5 --limit 100

        # Dry run without storing
        optoleads fetch recommendations --topic optogenetics --no-store
    """
    console.print(Panel(
        f"[bold cyan]Fetching Paper Recommendations[/bold cyan]\n\n"
        f"Topic: {topic}\n"
        f"Seed papers: Top {top_n}\n"
        f"Recommendations limit: {limit}\n"
        f"Pool: {pool}\n"
        f"Store to DB: {not no_store}",
        title="📚 S2 Recommendations",
        border_style="cyan"
    ))

    # Run the workflow
    try:
        result = fetch_papers_from_recommendations_flow(
            topic=topic,
            top_n_seed_papers=top_n,
            recommendations_limit=limit,
            pool=pool,
            enrich_authors=True,
            store_to_db=not no_store,
            api_key=api_key,
        )

        # Display results
        console.print("\n[bold green]✓ Recommendations Complete![/bold green]\n")

        # Summary table
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Metric", style="dim")
        table.add_column("Count", justify="right")

        table.add_row("Seed Papers Used", str(result["seed_papers_count"]))
        table.add_row("Recommendations Received", str(result["recommendations_received"]))
        table.add_row("New Papers (after dedup)", str(result["papers_filtered"]))
        table.add_row("Papers Stored", str(result["papers_stored"]))

        console.print(table)

        # Show seed papers
        if result["seed_papers"]:
            console.print("\n[bold]Seed Papers:[/bold]")
            for i, paper in enumerate(result["seed_papers"], 1):
                title = paper.get("title", "Unknown")
                score = paper.get("_selection_score", 0)
                year = paper.get("year", "N/A")
                console.print(f"  {i}. {title[:80]}... (score: {score:.2f}, year: {year})")

        # Show sample of new papers
        if result["new_papers"]:
            console.print("\n[bold]Sample of New Papers:[/bold]")
            for i, paper in enumerate(result["new_papers"][:10], 1):
                title = paper.get("title", "Unknown")
                year = paper.get("year", "N/A")
                citations = paper.get("citationCount", 0)
                console.print(
                    f"  {i}. {title[:80]}... "
                    f"({year}, {citations} citations)"
                )

            if len(result["new_papers"]) > 10:
                console.print(f"\n  ... and {len(result['new_papers']) - 10} more")

        # Show errors if any
        if result["errors"]:
            console.print("\n[bold yellow]Warnings/Errors:[/bold yellow]")
            for error in result["errors"]:
                console.print(f"  • {error}")

        # Show message if present
        if "message" in result:
            console.print(f"\n[dim]{result['message']}[/dim]")

    except Exception as e:
        console.print(f"\n[bold red]✗ Error:[/bold red] {e}")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
