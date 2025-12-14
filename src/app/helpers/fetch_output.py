"""
Rich output helpers for fetch commands.

Provides consistent, informative output with progress bars, tables, and sample documents.
"""

import random
from typing import Dict, List, Any, Optional
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.tree import Tree
from rich import box
from infrastructure.database.mongodb_client import get_db

console = Console()


def display_fetch_header(query: str, max_results: int, source_name: str, max_age_months: Optional[int] = None):
    """Display header panel for fetch operations."""
    content = (
        f"[bold cyan]Query:[/bold cyan] {query}\n"
        f"[bold cyan]Max Results:[/bold cyan] {max_results}\n"
    )
    if max_age_months:
        content += f"[bold cyan]Max Age:[/bold cyan] {max_age_months} months\n"

    console.print(Panel(
        content,
        title=f"🚀 Fetch Papers from {source_name}",
        border_style="cyan"
    ))


def display_sample_documents(collection_name: str, inserted_ids: List[str], count: int = 3, source: Optional[str] = None):
    """Display sample documents from the database."""
    if not inserted_ids:
        return

    db = get_db()
    collection = db[collection_name]

    # Get random sample
    sample_size = min(count, len(inserted_ids))
    sample_ids = random.sample(inserted_ids, sample_size)

    title = f"📄 Sample Documents from {source}" if source else "📄 Sample Documents"
    console.print(f"\n[bold cyan]{title} (showing {sample_size} of {len(inserted_ids)} new):[/bold cyan]")

    for i, doc_id in enumerate(sample_ids, 1):
        doc = collection.find_one({"_id": doc_id})
        if doc:
            console.print(f"\n[bold yellow]Sample {i}:[/bold yellow]")

            # Create a tree for better visualization
            tree = Tree(f"[bold]{doc.get('_id', 'Unknown ID')}[/bold]")

            # Add key fields
            tree.add(f"[cyan]Title:[/cyan] {doc.get('title', 'N/A')[:100]}...")
            tree.add(f"[cyan]Type:[/cyan] {doc.get('article_type', 'N/A')}")
            tree.add(f"[cyan]Date:[/cyan] {doc.get('publication_date', 'N/A')}")

            # Authors
            authors = doc.get('authors', [])
            if authors:
                author_node = tree.add(f"[cyan]Authors:[/cyan] {len(authors)} total")
                for author in authors[:3]:
                    author_node.add(f"• {author.get('name', 'Unknown')}")
                if len(authors) > 3:
                    author_node.add(f"... and {len(authors) - 3} more")

            # IDs
            ids_node = tree.add("[cyan]Identifiers:[/cyan]")
            if doc.get('arxiv_id'):
                ids_node.add(f"ArXiv: {doc['arxiv_id']}")
            if doc.get('pubmed_id'):
                ids_node.add(f"PubMed: {doc['pubmed_id']}")
            if doc.get('pmc_id'):
                ids_node.add(f"PMC: {doc['pmc_id']}")
            if doc.get('doi'):
                ids_node.add(f"DOI: {doc['doi']}")

            # Categories/Keywords
            categories = doc.get('categories', [])
            if categories:
                cat_node = tree.add("[cyan]Categories:[/cyan]")
                for cat in categories[:5]:
                    cat_node.add(f"• {cat}")
                if len(categories) > 5:
                    cat_node.add(f"... and {len(categories) - 5} more")

            # Abstract preview
            abstract = doc.get('abstract', '')
            if abstract:
                tree.add(f"[cyan]Abstract:[/cyan] {abstract[:150]}...")

            console.print(tree)


def display_document_schema():
    """Display the document schema used for articles."""
    console.print("\n[bold cyan]📝 Document Fields Used:[/bold cyan]")
    fields_tree = Tree("[bold]Article Schema[/bold]")

    core = fields_tree.add("[yellow]Core Fields[/yellow]")
    core.add("_id (unique identifier)")
    core.add("article_type (arxiv/pubmed/europepmc)")
    core.add("title")
    core.add("abstract")
    core.add("publication_date")

    ids = fields_tree.add("[yellow]Identifiers[/yellow]")
    ids.add("arxiv_id")
    ids.add("pubmed_id")
    ids.add("pmc_id")
    ids.add("doi")

    meta = fields_tree.add("[yellow]Metadata[/yellow]")
    meta.add("authors[] (name, firstname, lastname, initials, affiliation)")
    meta.add("journal")
    meta.add("categories[] (ArXiv)")
    meta.add("mesh_headings[] (PubMed)")
    meta.add("keywords[]")
    meta.add("pdf_url")
    meta.add("retrieved_at")

    console.print(fields_tree)


def display_fetch_results(
    source_name: str,
    fetched: int,
    inserted: int,
    errors: List[str],
    duration: float,
    inserted_ids: List[str] = None
):
    """Display comprehensive fetch results."""

    # Summary table
    console.print("\n")
    table = Table(
        title=f"📊 {source_name} Fetch Results",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold magenta"
    )
    table.add_column("Metric", style="cyan", width=20)
    table.add_column("Value", justify="right", style="yellow")

    table.add_row("Papers Fetched", f"[yellow]{fetched}[/yellow]")
    table.add_row("Papers Inserted", f"[green]{inserted}[/green]")
    table.add_row("Duplicates Skipped", f"{fetched - inserted}")
    table.add_row("Duration", f"{duration:.2f}s")
    table.add_row("Errors", f"[red]{len(errors)}[/red]" if errors else "[green]0[/green]")

    console.print(table)

    # Display schema
    display_document_schema()

    # Display sample documents
    if inserted_ids:
        display_sample_documents('articles', inserted_ids, count=3, source=source_name)

    # Display errors if any
    if errors:
        console.print("\n")
        error_panel = Panel(
            "\n".join([f"[red]• {err}[/red]" for err in errors]),
            title="⚠️  Errors Encountered",
            border_style="red"
        )
        console.print(error_panel)
    else:
        console.print("\n")
        console.print(Panel(
            f"[bold green]✓ {source_name} fetch completed successfully![/bold green]\n"
            "No errors encountered during fetching and storage.",
            title="✅ Success",
            border_style="green"
        ))

    # Final summary
    console.print(Panel(
        f"[bold cyan]Duration:[/bold cyan] {duration:.2f} seconds\n"
        f"[bold cyan]Papers Fetched:[/bold cyan] {fetched}\n"
        f"[bold cyan]Papers Inserted:[/bold cyan] {inserted}\n"
        f"[bold cyan]Duplicates Skipped:[/bold cyan] {fetched - inserted}\n"
        f"[bold cyan]Success Rate:[/bold cyan] {(inserted / fetched * 100) if fetched > 0 else 0:.1f}%",
        title="🎯 Summary",
        border_style="cyan"
    ))


def display_multi_source_results(results: Dict[str, Dict[str, Any]], duration: float):
    """Display results for multi-source fetch operations."""

    total_fetched = sum(r['fetched'] for r in results.values())
    total_inserted = sum(r['inserted'] for r in results.values())
    total_errors = sum(len(r['errors']) for r in results.values())

    # Display summary table
    console.print("\n")
    table = Table(
        title="📊 Fetch Results Summary",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold magenta"
    )
    table.add_column("Source", style="cyan", width=15)
    table.add_column("Fetched", justify="right", style="yellow")
    table.add_column("Inserted", justify="right", style="green")
    table.add_column("Status", justify="center")

    for source, data in results.items():
        status = "[green]✓[/green]" if not data['errors'] else "[red]✗[/red]"
        table.add_row(
            source.replace('_', ' ').title(),
            str(data['fetched']),
            str(data['inserted']),
            status
        )

    table.add_section()
    table.add_row(
        "[bold]TOTAL[/bold]",
        f"[bold yellow]{total_fetched}[/bold yellow]",
        f"[bold green]{total_inserted}[/bold green]",
        f"[bold]{'✓' if total_errors == 0 else '⚠'}[/bold]"
    )

    console.print(table)

    # Display schema
    display_document_schema()

    # Display sample documents for each source with new insertions
    for source, data in results.items():
        if data['inserted_ids']:
            display_sample_documents(
                'articles',
                data['inserted_ids'],
                count=2,
                source=source.replace('_', ' ').title()
            )

    # Display errors if any
    if total_errors > 0:
        console.print("\n")
        error_panel = Panel(
            "\n".join([
                f"[red]• {source}:[/red] {err}"
                for source, data in results.items()
                for err in data['errors']
            ]),
            title="⚠️  Errors Encountered",
            border_style="red"
        )
        console.print(error_panel)
    else:
        console.print("\n")
        console.print(Panel(
            "[bold green]✓ All sources completed successfully![/bold green]\n"
            "No errors encountered during fetching and storage.",
            title="✅ Success",
            border_style="green"
        ))

    # Final summary
    console.print(Panel(
        f"[bold cyan]Duration:[/bold cyan] {duration:.2f} seconds\n"
        f"[bold cyan]Papers Fetched:[/bold cyan] {total_fetched}\n"
        f"[bold cyan]Papers Inserted:[/bold cyan] {total_inserted}\n"
        f"[bold cyan]Duplicates Skipped:[/bold cyan] {total_fetched - total_inserted}\n"
        f"[bold cyan]Errors:[/bold cyan] {total_errors}",
        title="🎯 Final Summary",
        border_style="cyan"
    ))
