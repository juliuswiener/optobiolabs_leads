"""
Reset LLM model failure statistics and cooldowns.

This command clears all failure counters and cooldowns for LLM models,
allowing them to be used again immediately.
"""

import typer
from rich.console import Console
from rich.table import Table


def reset_model_stats(
    task: str = typer.Option(None, "--task", "-t", help="Reset only for specific task (e.g., 'personnel_extraction', 'fit_scoring')"),
    model: str = typer.Option(None, "--model", "-m", help="Reset only for specific model"),
    all_stats: bool = typer.Option(False, "--all", "-a", help="Reset all statistics (not just failures)"),
):
    """Reset LLM model failure statistics and cooldowns.

    By default, resets failure counts and cooldowns for all models in all tasks.
    Use --task or --model to reset specific models only.
    Use --all to also reset success counts and call counts.
    """
    console = Console()

    console.print("\n[bold cyan]═══ LLM Model Statistics Reset ═══[/bold cyan]\n")

    try:
        from shared.llm_model_manager import get_model_manager

        manager = get_model_manager()

        # Get stats before reset
        stats_before = manager.get_all_stats()

        if all_stats:
            console.print("[yellow]⚠[/yellow] Resetting [bold]all statistics[/bold] (failures, successes, and call counts)...")
            manager.reset_all_statistics()
        else:
            if task and model:
                console.print(f"[yellow]⚠[/yellow] Resetting failures for model [bold]{model}[/bold] in task [bold]{task}[/bold]...")
            elif task:
                console.print(f"[yellow]⚠[/yellow] Resetting failures for all models in task [bold]{task}[/bold]...")
            elif model:
                console.print(f"[yellow]⚠[/yellow] Resetting failures for model [bold]{model}[/bold] in all tasks...")
            else:
                console.print("[yellow]⚠[/yellow] Resetting failures for [bold]all models[/bold] in [bold]all tasks[/bold]...")

            manager.reset_model_failures(task_name=task, model_name=model)

        console.print("[green]✓[/green] Reset complete!\n")

        # Show before/after comparison
        stats_after = manager.get_all_stats()

        for task_name in stats_before.keys():
            # Skip if filtering by task and this isn't it
            if task and task_name != task:
                continue

            task_stats_before = stats_before[task_name]
            task_stats_after = stats_after[task_name]

            console.print(f"[bold]Task: {task_name}[/bold]")

            table = Table(show_header=True, header_style="bold")
            table.add_column("Model")
            table.add_column("Tier")
            table.add_column("Failures Before")
            table.add_column("Failures After")
            table.add_column("Available Before")
            table.add_column("Available After")

            for i, model_before in enumerate(task_stats_before):
                model_after = task_stats_after[i]

                # Skip if filtering by model and this isn't it
                if model and model_before["name"] != model:
                    continue

                # Color code based on availability change
                before_available = "✓" if model_before["is_available"] else "✗"
                after_available = "✓" if model_after["is_available"] else "✗"

                before_color = "green" if model_before["is_available"] else "red"
                after_color = "green" if model_after["is_available"] else "red"

                table.add_row(
                    model_before["name"],
                    model_before["tier"],
                    str(model_before["consecutive_failures"]),
                    str(model_after["consecutive_failures"]),
                    f"[{before_color}]{before_available}[/{before_color}]",
                    f"[{after_color}]{after_available}[/{after_color}]",
                )

            console.print(table)
            console.print()

        console.print("[dim]💡 Tip: Models are now available for use again. Run your extraction commands to continue.[/dim]\n")

    except Exception as e:
        console.print(f"[red]✗[/red] Error resetting model stats: {e}")
        raise typer.Exit(code=1)
