"""
Comprehensive database health analysis.

Provides detailed statistics on field coverage, data completeness,
and overall dataset quality metrics.
"""

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from typing import Dict, Any, List
from collections import defaultdict

from db.connection import get_db


def db_health_command(
    collection: str = typer.Option(
        "researchers",
        "--collection",
        "-c",
        help="Collection to analyze (researchers, articles, organizations, leads)",
    ),
    sample_size: int = typer.Option(
        0,
        "--sample",
        "-s",
        help="Sample size (0 = all documents)",
    ),
    show_all: bool = typer.Option(
        False,
        "--all",
        "-a",
        help="Show all fields (not just top 20)",
    ),
    min_coverage: float = typer.Option(
        0.0,
        "--min-coverage",
        help="Minimum coverage % to display (0-100)",
    ),
) -> None:
    """
    Comprehensive database health analysis.

    Analyzes field coverage, data completeness, and quality metrics
    for the specified collection.

    Examples:
        # Full analysis of researchers collection (default)
        optoleads maintenance db-health

        # Quick analysis with 1000 document sample
        optoleads maintenance db-health --sample 1000

        # Analyze articles collection
        optoleads maintenance db-health --collection articles

        # Analyze legacy leads collection
        optoleads maintenance db-health --collection leads
    """
    console = Console()

    console.print(
        Panel(
            f"[bold cyan]Database Health Analysis[/bold cyan]\n"
            f"Collection: {collection}",
            border_style="cyan",
        )
    )

    db = get_db()
    coll = db[collection]

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Analyzing database health...", total=None)

        # Get total count
        total_count = coll.count_documents({})

        if sample_size > 0 and sample_size < total_count:
            console.print(f"\n[yellow]Sampling {sample_size:,} of {total_count:,} documents[/yellow]\n")
            documents = list(coll.aggregate([{"$sample": {"size": sample_size}}]))
        else:
            console.print(f"\n[cyan]Analyzing all {total_count:,} documents[/cyan]\n")
            documents = list(coll.find({}))

        progress.update(task, completed=1)

    # Analyze field coverage
    field_stats = analyze_field_coverage(documents)

    # Calculate health metrics
    health_metrics = calculate_health_metrics(documents, field_stats)

    # Display results
    display_field_coverage(field_stats, len(documents), console, show_all, min_coverage)
    display_nested_fields(field_stats, len(documents), console, show_all, min_coverage)
    display_health_summary(health_metrics, console)
    display_contact_enrichment_stats(documents, console)
    display_recommendations(health_metrics, field_stats, console)


def analyze_field_coverage(documents: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """
    Analyze coverage and quality of all fields.

    Returns dict mapping field paths to stats:
        - count: number of documents with this field
        - non_empty: number with non-empty values
        - types: set of value types encountered
        - examples: sample values
    """
    field_stats = defaultdict(lambda: {
        'count': 0,
        'non_empty': 0,
        'null': 0,
        'empty_string': 0,
        'types': set(),
        'examples': []
    })

    def traverse_doc(obj, prefix=''):
        """Recursively traverse document structure."""
        if isinstance(obj, dict):
            for key, value in obj.items():
                field_path = f"{prefix}.{key}" if prefix else key

                # Track that this field exists
                field_stats[field_path]['count'] += 1

                # Check value quality
                if value is None:
                    field_stats[field_path]['null'] += 1
                elif value == '':
                    field_stats[field_path]['empty_string'] += 1
                elif value or value == 0 or value is False:  # Has meaningful value
                    field_stats[field_path]['non_empty'] += 1
                    field_stats[field_path]['types'].add(type(value).__name__)

                    # Store sample values
                    if len(field_stats[field_path]['examples']) < 3:
                        if isinstance(value, (str, int, float, bool)):
                            field_stats[field_path]['examples'].append(value)
                        elif isinstance(value, list) and value:
                            field_stats[field_path]['examples'].append(f"[{len(value)} items]")
                        elif isinstance(value, dict):
                            field_stats[field_path]['examples'].append(f"{{{len(value)} keys}}")

                # Recurse into nested structures
                if isinstance(value, dict):
                    traverse_doc(value, field_path)
                elif isinstance(value, list) and value and isinstance(value[0], dict):
                    # Sample first item of list
                    traverse_doc(value[0], f"{field_path}[]")

    for doc in documents:
        traverse_doc(doc)

    return dict(field_stats)


def calculate_health_metrics(
    documents: List[Dict[str, Any]],
    field_stats: Dict[str, Dict[str, Any]]
) -> Dict[str, Any]:
    """Calculate overall health metrics."""
    total_docs = len(documents)

    # Critical fields that should be present
    critical_fields = {
        'researchers': ['name', 'email', 'affiliation'],
        'leads': ['name', 'publications', 'fit_score'],
        'articles': ['title', 'authors', 'publication_date'],
        'organizations': ['name', 'type'],
    }

    # Desirable fields for leads
    desirable_fields = {
        'researchers': [
            'phone', 'social.linkedin', 'lab_url',
            'publications', 'h_index', 'summary',
            'extracted_profile', 'extracted_profile.contact_info',
            'fit_score', 'research_interests',
        ],
        'leads': [
            'email', 'phone', 'affiliation',
            'social.linkedin', 'lab_url', 'lab_website',
            'summary', 'extracted_profile',
            'extracted_profile.contact_info',
        ],
        'articles': ['abstract', 'doi', 'arxiv_id'],
        'organizations': ['country', 'website'],
    }

    # Determine collection type from field stats or explicitly
    collection_type = 'researchers'  # default

    # Check for collection-specific fields
    if 'title' in field_stats and 'authors' in field_stats:
        collection_type = 'articles'
    elif 'ror_id' in field_stats:
        collection_type = 'organizations'
    elif 'fit_score' in field_stats and 'publications' in field_stats:
        # Legacy leads collection
        collection_type = 'leads'
    elif 'name' in field_stats and ('email' in field_stats or 'affiliation' in field_stats):
        # Researchers collection (combined authors + leads)
        collection_type = 'researchers'

    critical = critical_fields.get(collection_type, [])
    desirable = desirable_fields.get(collection_type, [])

    # Calculate scores
    critical_score = 0
    for field in critical:
        if field in field_stats:
            coverage = field_stats[field]['non_empty'] / total_docs
            critical_score += coverage
    critical_score = (critical_score / len(critical) * 100) if critical else 100

    desirable_score = 0
    for field in desirable:
        if field in field_stats:
            coverage = field_stats[field]['non_empty'] / total_docs
            desirable_score += coverage
    desirable_score = (desirable_score / len(desirable) * 100) if desirable else 0

    # Overall health score (weighted)
    overall_health = (critical_score * 0.7) + (desirable_score * 0.3)

    return {
        'total_documents': total_docs,
        'total_fields': len(field_stats),
        'critical_score': critical_score,
        'desirable_score': desirable_score,
        'overall_health': overall_health,
        'critical_fields': critical,
        'desirable_fields': desirable,
    }


def display_field_coverage(
    field_stats: Dict[str, Dict[str, Any]],
    total_docs: int,
    console: Console,
    show_all: bool = False,
    min_coverage: float = 0.0
) -> None:
    """Display field coverage table."""
    # Filter to top-level fields only
    top_level = {k: v for k, v in field_stats.items() if '.' not in k and not k.startswith('_')}

    # Sort by coverage (non_empty count)
    sorted_fields = sorted(
        top_level.items(),
        key=lambda x: x[1]['non_empty'],
        reverse=True
    )

    # Filter by minimum coverage if specified
    if min_coverage > 0:
        sorted_fields = [
            (field, stats) for field, stats in sorted_fields
            if (stats['non_empty'] / total_docs * 100) >= min_coverage
        ]

    table = Table(
        title="[bold cyan]Top-Level Field Coverage[/bold cyan]",
        show_header=True,
        header_style="bold magenta"
    )
    table.add_column("Field", style="cyan", width=25)
    table.add_column("Present", justify="right", width=10)
    table.add_column("Filled", justify="right", width=10)
    table.add_column("Coverage", justify="right", width=10)
    table.add_column("Type(s)", width=15)
    table.add_column("Sample Value", width=30, overflow="fold")

    # Show all fields or just top 20
    fields_to_show = sorted_fields if show_all else sorted_fields[:20]

    for field, stats in fields_to_show:
        present = stats['count']
        filled = stats['non_empty']
        coverage = (filled / total_docs * 100) if total_docs > 0 else 0

        # Color code coverage
        if coverage >= 80:
            coverage_str = f"[green]{coverage:.1f}%[/green]"
        elif coverage >= 50:
            coverage_str = f"[yellow]{coverage:.1f}%[/yellow]"
        else:
            coverage_str = f"[red]{coverage:.1f}%[/red]"

        types = ', '.join(sorted(stats['types'])) if stats['types'] else 'None'
        example = str(stats['examples'][0]) if stats['examples'] else ''
        if len(example) > 30:
            example = example[:27] + '...'

        table.add_row(
            field,
            f"{present:,}",
            f"{filled:,}",
            coverage_str,
            types,
            example
        )

    console.print("\n", table)


def display_nested_fields(
    field_stats: Dict[str, Dict[str, Any]],
    total_docs: int,
    console: Console,
    show_all: bool = False,
    min_coverage: float = 0.0
) -> None:
    """Display nested field coverage."""
    # Filter to nested fields
    nested = {k: v for k, v in field_stats.items() if '.' in k}

    if not nested:
        return

    # Sort by coverage
    sorted_nested = sorted(
        nested.items(),
        key=lambda x: x[1]['non_empty'],
        reverse=True
    )

    # Filter by minimum coverage if specified
    if min_coverage > 0:
        sorted_nested = [
            (field, stats) for field, stats in sorted_nested
            if (stats['non_empty'] / total_docs * 100) >= min_coverage
        ]

    table = Table(
        title="[bold cyan]Nested Field Coverage[/bold cyan]",
        show_header=True,
        header_style="bold magenta"
    )
    table.add_column("Field Path", style="cyan", width=35)
    table.add_column("Filled", justify="right", width=10)
    table.add_column("Coverage", justify="right", width=10)
    table.add_column("Sample", width=35, overflow="fold")

    # Show all fields or just top 15
    fields_to_show = sorted_nested if show_all else sorted_nested[:15]

    for field, stats in fields_to_show:
        filled = stats['non_empty']
        coverage = (filled / total_docs * 100) if total_docs > 0 else 0

        if coverage >= 80:
            coverage_str = f"[green]{coverage:.1f}%[/green]"
        elif coverage >= 50:
            coverage_str = f"[yellow]{coverage:.1f}%[/yellow]"
        else:
            coverage_str = f"[red]{coverage:.1f}%[/red]"

        example = str(stats['examples'][0]) if stats['examples'] else ''
        if len(example) > 35:
            example = example[:32] + '...'

        table.add_row(field, f"{filled:,}", coverage_str, example)

    console.print("\n", table)


def display_health_summary(
    metrics: Dict[str, Any],
    console: Console
) -> None:
    """Display overall health summary."""
    health_score = metrics['overall_health']

    # Determine health grade
    if health_score >= 90:
        grade = "A"
        grade_color = "green"
        status = "Excellent"
    elif health_score >= 80:
        grade = "B"
        grade_color = "green"
        status = "Good"
    elif health_score >= 70:
        grade = "C"
        grade_color = "yellow"
        status = "Fair"
    elif health_score >= 60:
        grade = "D"
        grade_color = "yellow"
        status = "Poor"
    else:
        grade = "F"
        grade_color = "red"
        status = "Critical"

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Metric", style="dim", width=25)
    table.add_column("Value", justify="right")

    table.add_row("Total Documents", f"{metrics['total_documents']:,}")
    table.add_row("Total Fields Found", f"{metrics['total_fields']:,}")
    table.add_row("─" * 25, "─" * 15)
    table.add_row(
        "Critical Fields Score",
        f"[{'green' if metrics['critical_score'] >= 80 else 'yellow' if metrics['critical_score'] >= 60 else 'red'}]{metrics['critical_score']:.1f}%[/]"
    )
    table.add_row(
        "Desirable Fields Score",
        f"[{'green' if metrics['desirable_score'] >= 50 else 'yellow' if metrics['desirable_score'] >= 25 else 'red'}]{metrics['desirable_score']:.1f}%[/]"
    )
    table.add_row("─" * 25, "─" * 15)
    table.add_row(
        "Overall Health Score",
        f"[bold {grade_color}]{health_score:.1f}%[/bold {grade_color}]"
    )
    table.add_row(
        "Health Grade",
        f"[bold {grade_color}]{grade}[/bold {grade_color}]"
    )
    table.add_row(
        "Status",
        f"[{grade_color}]{status}[/{grade_color}]"
    )

    console.print(
        "\n",
        Panel(
            table,
            title="[bold green]Database Health Summary[/bold green]",
            border_style="green",
        )
    )


def display_contact_enrichment_stats(
    documents: List[Dict[str, Any]],
    console: Console
) -> None:
    """Display contact information and enrichment statistics."""
    total = len(documents)

    if total == 0:
        return

    # Count documents with each field
    has_email = sum(1 for doc in documents if doc.get('email'))
    has_phone = sum(1 for doc in documents if doc.get('phone') or doc.get('pubmed_phones'))
    has_affiliation = sum(1 for doc in documents
                         if doc.get('affiliation') or doc.get('current_affiliation') or doc.get('affiliations'))
    has_orcid = sum(1 for doc in documents if doc.get('orcid'))

    # Calculate percentages
    email_pct = (has_email / total * 100)
    phone_pct = (has_phone / total * 100)
    affiliation_pct = (has_affiliation / total * 100)
    orcid_pct = (has_orcid / total * 100)

    # Color code based on percentage
    def get_color(pct):
        if pct >= 80:
            return "green"
        elif pct >= 50:
            return "yellow"
        else:
            return "red"

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Field", style="cyan", width=25)
    table.add_column("Count", justify="right", width=12)
    table.add_column("Coverage", justify="right", width=12)
    table.add_column("Bar", width=30)

    def add_stat_row(field_name, count, percentage):
        """Add a row with a visual bar chart."""
        color = get_color(percentage)
        bar_length = int(percentage / 100 * 25)
        bar = "█" * bar_length + "░" * (25 - bar_length)
        table.add_row(
            field_name,
            f"{count:,}",
            f"[{color}]{percentage:.1f}%[/{color}]",
            f"[{color}]{bar}[/{color}]"
        )

    add_stat_row("Email", has_email, email_pct)
    add_stat_row("Phone", has_phone, phone_pct)
    add_stat_row("Affiliation", has_affiliation, affiliation_pct)
    add_stat_row("ORCID ID", has_orcid, orcid_pct)

    console.print(
        "\n",
        Panel(
            table,
            title="[bold cyan]Contact & Enrichment Data[/bold cyan]",
            border_style="cyan",
        )
    )


def display_recommendations(
    metrics: Dict[str, Any],
    field_stats: Dict[str, Dict[str, Any]],
    console: Console
) -> None:
    """Display recommendations for improving data quality."""
    recommendations = []

    total = metrics['total_documents']

    # Check critical fields
    for field in metrics['critical_fields']:
        if field in field_stats:
            coverage = (field_stats[field]['non_empty'] / total * 100)
            if coverage < 100:
                recommendations.append(
                    f"[yellow]•[/yellow] {field}: {coverage:.1f}% coverage (critical field)"
                )

    # Check desirable fields
    for field in metrics['desirable_fields']:
        if field in field_stats:
            coverage = (field_stats[field]['non_empty'] / total * 100)
            if coverage < 50:
                recommendations.append(
                    f"[cyan]•[/cyan] {field}: {coverage:.1f}% coverage (low)"
                )
        else:
            recommendations.append(
                f"[red]•[/red] {field}: Missing (not found in any documents)"
            )

    if recommendations:
        console.print("\n[bold yellow]Recommendations:[/bold yellow]\n")
        for rec in recommendations[:10]:  # Top 10 recommendations
            console.print(f"  {rec}")
        console.print()
