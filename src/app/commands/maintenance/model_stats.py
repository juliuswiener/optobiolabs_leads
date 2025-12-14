"""
Show LLM model statistics and availability.

This command displays current statistics for all LLM models including
failure counts, success rates, and cooldown status.
"""

import typer
from rich.console import Console
from rich.table import Table


def model_stats(
    task: str = typer.Option(None, "--task", "-t", help="Show only for specific task (e.g., 'personnel_extraction', 'fit_scoring')"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show detailed statistics including total calls and success rates"),
):
    """Show LLM model statistics and availability.

    Displays current failure counts, cooldown status, and availability for all models.
    Use --verbose to see detailed statistics including success rates.
    """
    console = Console()

    console.print("\n[bold cyan]═══ LLM Model Statistics ═══[/bold cyan]\n")

    try:
        from shared.llm_model_manager import get_model_manager

        manager = get_model_manager()
        all_stats = manager.get_all_stats()

        if not all_stats:
            console.print("[yellow]⚠[/yellow] No model statistics available yet. Run some extractions first.\n")
            return

        # Show free-only mode status
        if manager.free_only_mode:
            console.print("[yellow]ℹ[/yellow] Free-only mode: [bold]ENABLED[/bold] (only local and free models will be used)\n")

        for task_name in sorted(all_stats.keys()):
            # Skip if filtering by task and this isn't it
            if task and task_name != task:
                continue

            task_stats = all_stats[task_name]

            console.print(f"[bold]Task: {task_name}[/bold]")

            # Create table with appropriate columns
            if verbose:
                table = Table(show_header=True, header_style="bold")
                table.add_column("Model")
                table.add_column("Tier")
                table.add_column("Available")
                table.add_column("Failures")
                table.add_column("Cooldown")
                table.add_column("Total Calls")
                table.add_column("Success Rate")
                table.add_column("Rate Limits")
            else:
                table = Table(show_header=True, header_style="bold")
                table.add_column("Model")
                table.add_column("Tier")
                table.add_column("Available")
                table.add_column("Failures")
                table.add_column("Cooldown")

            for model_stat in task_stats:
                # Determine availability color
                is_available = model_stat["is_available"]
                avail_color = "green" if is_available else "red"
                avail_symbol = "✓" if is_available else "✗"

                # Determine tier color
                tier = model_stat["tier"]
                if tier == "local":
                    tier_color = "green"
                elif tier == "free":
                    tier_color = "cyan"
                else:
                    tier_color = "yellow"

                # Format failure count with warning if high
                failures = model_stat["consecutive_failures"]
                if failures >= 3:
                    failures_str = f"[red]{failures}[/red]"
                elif failures > 0:
                    failures_str = f"[yellow]{failures}[/yellow]"
                else:
                    failures_str = str(failures)

                # Format cooldown
                cooldown = model_stat["cooldown_remaining"] or "-"

                if verbose:
                    # Additional stats for verbose mode
                    total_calls = model_stat["total_calls"]
                    success_rate = model_stat["success_rate"]
                    rate_limits = model_stat["total_rate_limits"]

                    table.add_row(
                        model_stat["name"],
                        f"[{tier_color}]{tier}[/{tier_color}]",
                        f"[{avail_color}]{avail_symbol}[/{avail_color}]",
                        failures_str,
                        cooldown,
                        str(total_calls),
                        success_rate,
                        str(rate_limits),
                    )
                else:
                    table.add_row(
                        model_stat["name"],
                        f"[{tier_color}]{tier}[/{tier_color}]",
                        f"[{avail_color}]{avail_symbol}[/{avail_color}]",
                        failures_str,
                        cooldown,
                    )

            console.print(table)
            console.print()

        # Show helpful tips
        has_unavailable = any(
            not m["is_available"]
            for task_stats in all_stats.values()
            for m in task_stats
        )

        if has_unavailable:
            console.print("[dim]💡 Tip: Some models are unavailable. Use 'optoleads maintenance reset-model-stats' to clear cooldowns.[/dim]")
        else:
            console.print("[dim]💡 All models are available and ready to use.[/dim]")

        console.print()

    except Exception as e:
        console.print(f"[red]✗[/red] Error showing model stats: {e}")
        raise typer.Exit(code=1)
