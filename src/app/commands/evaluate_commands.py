"""
CLI commands for running evaluation pipelines.
"""

import typer
from rich.console import Console
from rich.table import Table

from workflows.evaluation_flows import batch_evaluate_articles_flow

app = typer.Typer()
console = Console()


@app.command(
    name="articles", help="Evaluate research articles against a specific topic."
)
def evaluate_articles(
    topic: str = typer.Option(
        ..., "--topic", "-t", help="The research topic to evaluate articles against."
    ),
    limit: int = typer.Option(
        100, "--limit", "-l", help="Maximum number of articles to process."
    ),
    overwrite: bool = typer.Option(
        False,
        "--overwrite",
        help="Re-evaluate articles that already have a score for this topic.",
    ),
):
    """
    Fetches articles from the database that have not yet been evaluated for the given
    topic, uses an LLM to score their relevance, and stores the results back in the database.

    Uses Prefect flows for orchestration with parallel execution.
    """
    console.print(
        f"[bold blue]Starting article evaluation for topic:[/bold blue] '{topic}'"
    )
    console.print(f"[blue]Limit:[/blue] {limit}, [blue]Overwrite:[/blue] {overwrite}")

    summary = batch_evaluate_articles_flow(
        topic=topic,
        limit=limit,
        overwrite=overwrite,
    )

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Metric", style="dim")
    table.add_column("Value")

    table.add_row("Topic", summary.get("topic", "N/A"))
    table.add_row("Articles Found to Process", str(summary.get("found", 0)))
    table.add_row("Articles Processed", str(summary.get("processed", 0)))
    table.add_row("Successfully Evaluated", str(summary.get("succeeded", 0)))

    console.print("\n[bold green]Evaluation Complete![/bold green]")
    console.print(table)
