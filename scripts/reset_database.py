#!/usr/bin/env python3
"""
Reset Database Script

Drops all collections in the MongoDB database for clean testing.
Use with caution - this deletes all data!

Usage:
    python scripts/reset_database.py [--force]

Options:
    --force     Skip confirmation prompt
"""

import sys
import os
from pathlib import Path

# Add src to path
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

from db.connection import get_db
from rich.console import Console
from rich.table import Table
from rich.prompt import Confirm
import argparse

console = Console()


def get_collection_stats(db):
    """Get document counts for all collections."""
    stats = {}
    for collection_name in db.list_collection_names():
        count = db[collection_name].count_documents({})
        stats[collection_name] = count
    return stats


def reset_database(force: bool = False):
    """
    Drop all collections in the database.

    Args:
        force: Skip confirmation prompt if True
    """
    console.print("\n[bold red]⚠️  DATABASE RESET UTILITY[/bold red]\n")

    try:
        # Connect to database
        db = get_db()
        db_name = db.name

        console.print(f"[bold]Database:[/bold] {db_name}")
        console.print(f"[bold]MongoDB URI:[/bold] {os.getenv('MONGO_URI', 'mongodb://localhost:27017/')}\n")

        # Get collection stats before deletion
        collection_stats = get_collection_stats(db)

        if not collection_stats:
            console.print("[yellow]Database is already empty. Nothing to delete.[/yellow]")
            return

        # Display collections to be deleted
        console.print("[bold]Collections to be deleted:[/bold]\n")

        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Collection", style="cyan")
        table.add_column("Documents", justify="right", style="yellow")

        total_docs = 0
        for collection_name, count in sorted(collection_stats.items()):
            table.add_row(collection_name, str(count))
            total_docs += count

        console.print(table)
        console.print(f"\n[bold]Total:[/bold] {len(collection_stats)} collections, {total_docs} documents\n")

        # Confirmation
        if not force:
            console.print("[bold red]This will permanently delete all data![/bold red]")
            confirmed = Confirm.ask("Are you sure you want to continue?", default=False)

            if not confirmed:
                console.print("\n[yellow]Reset cancelled.[/yellow]")
                return

        # Drop all collections
        console.print("\n[bold]Dropping collections...[/bold]\n")

        dropped_count = 0
        for collection_name in collection_stats.keys():
            try:
                db[collection_name].drop()
                console.print(f"  ✓ Dropped: [cyan]{collection_name}[/cyan]")
                dropped_count += 1
            except Exception as e:
                console.print(f"  ✗ Failed to drop [cyan]{collection_name}[/cyan]: {e}")

        # Summary
        console.print(f"\n[bold green]✓ Reset complete![/bold green]")
        console.print(f"  - Dropped {dropped_count}/{len(collection_stats)} collections")
        console.print(f"  - Deleted {total_docs} documents total\n")

        # Verify database is empty
        remaining_collections = db.list_collection_names()
        if remaining_collections:
            console.print(f"[yellow]Warning: {len(remaining_collections)} collections still exist:[/yellow]")
            for col in remaining_collections:
                console.print(f"  - {col}")
        else:
            console.print("[green]Database is now empty.[/green]\n")

    except Exception as e:
        console.print(f"\n[bold red]Error:[/bold red] {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Reset MongoDB database by dropping all collections"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Skip confirmation prompt"
    )

    args = parser.parse_args()

    reset_database(force=args.force)


if __name__ == "__main__":
    main()
