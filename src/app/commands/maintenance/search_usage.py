"""
View search API usage and cost statistics.

This command displays usage stats for all search providers (Google CSE, Tavily, SearXNG).
"""

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from datetime import datetime, timedelta

from utils.search_cost_tracker import get_search_cost_tracker, SEARCH_API_COSTS


def search_usage_command(
    period: str = typer.Option(
        "today",
        "--period",
        "-p",
        help="Time period: today, week, month, all",
    ),
    provider: str = typer.Option(
        None,
        "--provider",
        help="Filter by provider: google_cse, tavily, searxng",
    ),
) -> None:
    """
    View search API usage and cost statistics.

    This command shows how many searches have been performed,
    the total cost, and quota status for paid APIs.

    Examples:
        # View today's usage
        optoleads maintenance search-usage

        # View last week's usage
        optoleads maintenance search-usage --period week

        # View Google CSE usage only
        optoleads maintenance search-usage --provider google_cse
    """
    console = Console()

    # Display header
    console.print(
        Panel(
            "[bold cyan]Search API Usage Statistics[/bold cyan]",
            border_style="cyan",
        )
    )

    # Get tracker
    tracker = get_search_cost_tracker()

    # Determine time window
    now = datetime.utcnow()
    if period == "today":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        period_label = "Today"
    elif period == "week":
        start_date = now - timedelta(days=7)
        period_label = "Last 7 Days"
    elif period == "month":
        start_date = now - timedelta(days=30)
        period_label = "Last 30 Days"
    else:  # all
        start_date = None
        period_label = "All Time"

    # Get overall stats
    stats = tracker.get_usage_stats(start_date=start_date, provider=provider)

    # Display overall summary
    summary_table = Table(show_header=True, header_style="bold magenta")
    summary_table.add_column("Metric", style="dim", width=25)
    summary_table.add_column("Value", justify="right")

    summary_table.add_row("Period", period_label)
    if provider:
        summary_table.add_row("Provider", provider.upper())
    summary_table.add_row("Total Searches", f"{stats['total_searches']:,}")
    summary_table.add_row(
        "Successful", f"[green]{stats['successful_searches']:,}[/green]"
    )
    summary_table.add_row(
        "Failed", f"[red]{stats['failed_searches']:,}[/red]"
    )
    summary_table.add_row("Total Results", f"{stats['total_results']:,}")
    summary_table.add_row(
        "Total Cost", f"[bold]${stats['total_cost_usd']:.6f}[/bold]"
    )

    console.print(summary_table)
    console.print()

    # Get usage by provider
    if not provider:
        provider_stats = tracker.get_usage_by_provider(start_date=start_date)

        if provider_stats:
            console.print("[bold cyan]Usage by Provider:[/bold cyan]\n")

            provider_table = Table(show_header=True, header_style="bold blue")
            provider_table.add_column("Provider", style="cyan")
            provider_table.add_column("Searches", justify="right")
            provider_table.add_column("Results", justify="right")
            provider_table.add_column("Cost (USD)", justify="right")

            for prov_name, prov_data in sorted(provider_stats.items()):
                provider_table.add_row(
                    prov_name.upper(),
                    f"{prov_data['total_searches']:,}",
                    f"{prov_data['total_results']:,}",
                    f"${prov_data['total_cost_usd']:.6f}",
                )

            console.print(provider_table)
            console.print()

    # Show quota status for paid APIs
    console.print("[bold cyan]Quota Status:[/bold cyan]\n")

    quota_table = Table(show_header=True, header_style="bold yellow")
    quota_table.add_column("Provider", style="cyan")
    quota_table.add_column("Period", style="dim")
    quota_table.add_column("Used", justify="right")
    quota_table.add_column("Limit", justify="right")
    quota_table.add_column("Remaining", justify="right")
    quota_table.add_column("Cost", justify="right")

    # Google CSE (daily quota)
    google_quota = tracker.get_quota_status("google_cse", "daily")
    remaining = google_quota["remaining"]
    if remaining != "unlimited" and remaining < 20:
        remaining_style = "[red]"
    elif remaining != "unlimited" and remaining < 50:
        remaining_style = "[yellow]"
    else:
        remaining_style = "[green]"

    quota_table.add_row(
        "Google CSE",
        "Daily",
        str(google_quota["used"]),
        str(google_quota["limit"]),
        f"{remaining_style}{google_quota['remaining']}[/]",
        f"${google_quota['cost_usd']:.6f}",
    )

    # Tavily (monthly quota)
    tavily_quota = tracker.get_quota_status("tavily", "monthly")
    remaining = tavily_quota["remaining"]
    if remaining != "unlimited" and remaining < 100:
        remaining_style = "[red]"
    elif remaining != "unlimited" and remaining < 500:
        remaining_style = "[yellow]"
    else:
        remaining_style = "[green]"

    quota_table.add_row(
        "Tavily",
        "Monthly",
        str(tavily_quota["used"]),
        str(tavily_quota["limit"]),
        f"{remaining_style}{tavily_quota['remaining']}[/]",
        f"${tavily_quota['cost_usd']:.6f}",
    )

    # SearXNG (no quota)
    searxng_quota = tracker.get_quota_status("searxng", "daily")
    quota_table.add_row(
        "SearXNG",
        "Daily",
        str(searxng_quota["used"]),
        "[dim]unlimited[/dim]",
        "[dim]unlimited[/dim]",
        "$0.000000",
    )

    console.print(quota_table)
    console.print()

    # Show cost rates
    console.print("[bold cyan]Cost Rates:[/bold cyan]\n")

    rates_table = Table(show_header=True, header_style="bold green")
    rates_table.add_column("Provider", style="cyan")
    rates_table.add_column("Free Quota", justify="right")
    rates_table.add_column("Cost per Query", justify="right")
    rates_table.add_column("Max Queries", justify="right")

    for prov_name, cost_info in SEARCH_API_COSTS.items():
        free_quota = cost_info["free_quota"]
        max_queries = cost_info["max_daily"] if "max_daily" in cost_info else cost_info.get("max_monthly")

        rates_table.add_row(
            prov_name.upper(),
            f"{free_quota:,}/day" if free_quota and "max_daily" in cost_info else (
                f"{free_quota:,}/month" if free_quota else "[green]Unlimited[/green]"
            ),
            f"${cost_info['cost_per_query']:.4f}" if cost_info['cost_per_query'] > 0 else "[green]Free[/green]",
            f"{max_queries:,}" if max_queries else "[dim]N/A[/dim]",
        )

    console.print(rates_table)
