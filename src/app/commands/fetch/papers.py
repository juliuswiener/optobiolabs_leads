"""
Unified papers fetch command using Semantic Scholar + multi-source enrichment.

This is the RECOMMENDED way to fetch papers. It replaces the old individual
source commands (papers-arxiv, papers-pubmed, papers-europepmc, papers-all).

Advantages over old commands:
- Searches Semantic Scholar with comprehensive data in one call
- Already includes: citations, abstracts, authors, external IDs, open access PDFs
- Enriches with PubMed (affiliations, emails, phones)
- Enriches with OpenAlex (topics, MeSH terms, keywords, grants, ROR IDs)
- Stores data in separate namespaces (no merging, LLM handles deduplication)
- Author career history with affiliation years
"""

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.live import Live
from rich.table import Table
from datetime import datetime
from typing import Optional
import os

from operations.academic_scraping import fetch_academic_papers
from shared.logging_setup import setup_logging

console = Console(stderr=True)


def fetch_papers(
    query: str = typer.Option(
        ..., "--query", "-q", help="Search query for papers"
    ),
    max_results: int = typer.Option(
        50, "--max-results", "-m", help="Maximum number of papers to fetch"
    ),
    semantic_scholar_api_key: Optional[str] = typer.Option(
        None, "--s2-api-key", help="Semantic Scholar API key (optional, for higher rate limits)"
    ),
    enrich_authors: bool = typer.Option(
        True, "--enrich-authors/--no-enrich-authors",
        help="Enrich author profiles with detailed metadata"
    ),
    build_relationships: bool = typer.Option(
        True, "--build-relationships/--no-build-relationships",
        help="Build researcher relationship graph (co-authors, institutions)"
    ),
    canonicalize: bool = typer.Option(
        True, "--canonicalize/--no-canonicalize",
        help="Merge multi-source data into canonical format"
    ),
    store_to_db: bool = typer.Option(
        True, "--store/--no-store",
        help="Store results to MongoDB"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose output"
    ),
) -> None:
    """
    Fetch and enrich papers using Semantic Scholar + multi-source enrichment.

    This command:
    1. Searches Semantic Scholar (gets comprehensive data in one call)
    2. Enriches each paper with:
       - Semantic Scholar: citations, abstracts, authors, external IDs, PDFs (already included)
       - PubMed: affiliations with emails and phone numbers
       - OpenAlex: AI topics, MeSH terms, keywords, grants, ROR IDs
    3. Enriches authors with career history and metrics from multiple sources
    4. Builds researcher relationship graph (co-authors, institutional connections)
    5. Stores everything in separate namespaces for LLM deduplication

    Examples:
        # Basic search with relationship building
        optoleads fetch papers --query "optogenetics channelrhodopsin"

        # Larger fetch with author enrichment
        optoleads fetch papers -q "neural circuits" -m 100

        # Don't build relationships
        optoleads fetch papers -q "CRISPR" --no-build-relationships

        # Don't store, just fetch
        optoleads fetch papers -q "machine learning" --no-store
    """

    # Setup logging with Rich formatting, using the same console for compatibility with Live displays
    if verbose:
        setup_logging(level="DEBUG", console_level="DEBUG", rich_console=console)
    else:
        setup_logging(level="INFO", console_level="WARNING", rich_console=console)

    # Display header
    console.print(Panel(
        f"[bold cyan]Query:[/bold cyan] {query}\n"
        f"[bold cyan]Max Results:[/bold cyan] {max_results}\n"
        f"[bold cyan]Enrich Authors:[/bold cyan] {'Yes' if enrich_authors else 'No'}\n"
        f"[bold cyan]Build Relationships:[/bold cyan] {'Yes' if build_relationships else 'No'}\n"
        f"[bold cyan]Canonicalize:[/bold cyan] {'Yes' if canonicalize else 'No'}\n"
        f"[bold cyan]Store to DB:[/bold cyan] {'Yes' if store_to_db else 'No'}",
        title="🚀 Fetch Papers (Multi-Source Enrichment)",
        border_style="cyan"
    ))

    console.print("\n[bold]Enrichment sources:[/bold]")
    console.print("  • [green]Semantic Scholar[/green] - Search + comprehensive paper data (citations, abstracts, authors, PDFs)")
    console.print("  • [blue]PubMed[/blue] - Affiliations, emails, phone numbers")
    console.print("  • [magenta]OpenAlex[/magenta] - Topics, MeSH terms, keywords, grants, ROR IDs\n")

    start_time = datetime.now()

    # Use API key from environment if not provided via CLI
    if semantic_scholar_api_key is None:
        semantic_scholar_api_key = os.getenv('SEMANTIC_SCHOLAR_API_KEY') or os.getenv('S2_API_KEY')
        if semantic_scholar_api_key:
            console.print(f"[dim]Using Semantic Scholar API key from environment[/dim]")

    # Create stats table for live display
    def create_stats_table(stats: dict, status: str = "running") -> Table:
        """Create a Rich table showing current statistics."""
        table = Table(title=f"📊 Progress ({status})", show_header=False, border_style="cyan")
        table.add_column("Metric", style="dim")
        table.add_column("Count", justify="right", style="bold cyan")

        table.add_row("Papers found", str(stats.get('papers_found', 0)))
        table.add_row("Enriched (Semantic Scholar)", str(stats.get('papers_enriched_s2', 0)))
        table.add_row("Enriched (PubMed)", str(stats.get('papers_enriched_pubmed', 0)))
        table.add_row("Enriched (OpenAlex)", str(stats.get('papers_enriched_openalex', 0)))
        table.add_row("Papers downloaded (PDF)", str(stats.get('papers_downloaded', 0)))
        table.add_row("Emails extracted", str(stats.get('emails_extracted', 0)))
        table.add_row("Emails auto-matched", str(stats.get('emails_matched', 0)))
        table.add_row("Email conflicts (need review)", str(stats.get('email_conflicts', 0)))

        if enrich_authors:
            table.add_row("Authors enriched", str(stats.get('authors_enriched', 0)))

        if build_relationships:
            table.add_row("Relationships created", str(stats.get('relationships_created', 0)))

        if canonicalize:
            table.add_row("Papers canonicalized", str(stats.get('papers_canonicalized', 0)))
            table.add_row("Merge conflicts", str(stats.get('conflicts_detected', 0)))

        if store_to_db:
            table.add_row("Papers stored", str(stats.get('papers_stored', 0)))
            table.add_row("Authors stored", str(stats.get('authors_stored', 0)))

        return table

    # Initialize stats
    current_stats = {
        'papers_found': 0,
        'papers_enriched_s2': 0,
        'papers_enriched_pubmed': 0,
        'papers_enriched_openalex': 0,
        'papers_downloaded': 0,
        'emails_extracted': 0,
        'emails_matched': 0,
        'email_conflicts': 0,
        'authors_enriched': 0,
        'relationships_created': 0,
        'papers_canonicalized': 0,
        'conflicts_detected': 0,
        'papers_stored': 0,
        'authors_stored': 0,
    }

    # Progress callback to update stats during workflow
    def progress_callback(step: str, stats: dict):
        """Called by workflow to report progress."""
        current_stats.update(stats)
        if 'live' in locals():
            live.update(create_stats_table(current_stats, f"running - {step}"))

    try:
        with Live(create_stats_table(current_stats, "initializing"), console=console, refresh_per_second=4) as live:
            # Store live in a way the callback can access it
            progress_callback.live = live

            result = fetch_academic_papers(
                query=query,
                max_results=max_results,
                api_key=semantic_scholar_api_key,
                enrich_authors=enrich_authors,
                build_relationships=build_relationships,
                canonicalize=canonicalize,
                store_to_db=store_to_db,
                progress_callback=progress_callback,
            )

            # Update with final stats
            current_stats.update(result)
            live.update(create_stats_table(current_stats, "complete ✓"))

        # Calculate duration
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        # Display additional info after live display
        console.print(f"\n[dim]Duration: {duration:.1f}s[/dim]\n")

        if result.get('errors'):
            console.print(f"[yellow]Warnings/Errors ({len(result['errors'])}):[/yellow]")
            for error in result['errors'][:5]:
                console.print(f"  • {error}")

        # Show sample enrichment
        if result['papers']:
            sample = result['papers'][0]
            console.print(f"\n[bold]Sample enrichment for:[/bold] {sample.get('searxng_title', 'N/A')[:60]}...")
            sources = sample.get('enrichment_sources', [])
            console.print(f"  Sources: {', '.join(sources)}")

            if 'openalex' in sample and sample['openalex'].get('topics'):
                topics = sample['openalex']['topics'][:3]
                console.print(f"  Topics: {', '.join([t.get('display_name', 'Unknown') for t in topics])}")

    except Exception as e:
        console.print(f"\n[bold red]Error:[/bold red] {e}")
        raise typer.Exit(1)


# Register the command
papers_command = typer.Typer()
papers_command.command()(fetch_papers)
