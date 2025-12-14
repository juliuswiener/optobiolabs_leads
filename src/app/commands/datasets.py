"""
CLI commands for managing Semantic Scholar datasets.
"""

import typer
from rich.console import Console
from rich.table import Table
from rich.progress import Progress
import os
from typing import Optional

from operations.dataset_downloader import DatasetDownloader, download_essential_datasets
from shared.config import config

app = typer.Typer(help="Manage Semantic Scholar datasets")
console = Console()


@app.command("list-releases")
def list_releases():
    """List all available dataset releases."""
    console.print("\n[bold cyan]Semantic Scholar Dataset Releases[/bold cyan]\n")

    storage_path = config.get("datasets.storage_path", "/home/julius/98_storage/s2_datasets")
    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")

    downloader = DatasetDownloader(storage_path, api_key)
    releases = downloader.list_available_releases()

    if not releases:
        console.print("[red]No releases found[/red]")
        return

    table = Table(title=f"Available Releases ({len(releases)} total)")
    table.add_column("#", style="dim")
    table.add_column("Release Date", style="cyan")
    table.add_column("Status", style="green")

    # Show last 10 releases
    for i, release in enumerate(releases[-10:], 1):
        status = "Latest" if release == releases[-1] else ""
        table.add_row(str(i), release, status)

    console.print(table)
    console.print(f"\n[dim]Showing last 10 of {len(releases)} releases[/dim]")


@app.command("list-datasets")
def list_datasets(
    release: str = typer.Option("latest", help="Release ID or 'latest'")
):
    """List datasets available in a release."""
    console.print(f"\n[bold cyan]Datasets in Release: {release}[/bold cyan]\n")

    storage_path = config.get("datasets.storage_path", "/home/julius/98_storage/s2_datasets")
    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")

    downloader = DatasetDownloader(storage_path, api_key)
    release_info = downloader.list_datasets_in_release(release)

    if not release_info:
        console.print("[red]No datasets found[/red]")
        return

    table = Table(title=f"Release {release_info.get('release_id', release)}")
    table.add_column("Dataset Name", style="cyan")
    table.add_column("Description", style="white")
    table.add_column("Downloaded", style="green")

    manifest = downloader.get_manifest()
    downloaded = set(manifest.get("datasets", {}).keys())

    for dataset in release_info.get("datasets", []):
        name = dataset["name"]
        desc = dataset["description"]
        is_downloaded = "✓" if name in downloaded else ""
        table.add_row(name, desc, is_downloaded)

    console.print(table)


@app.command("download")
def download(
    dataset: str = typer.Argument(..., help="Dataset name (e.g., 'papers', 'authors')"),
    release: str = typer.Option("latest", help="Release ID or 'latest'"),
    max_files: Optional[int] = typer.Option(None, help="Limit number of files (for testing)"),
):
    """Download a specific dataset."""
    console.print(f"\n[bold cyan]Downloading Dataset: {dataset}[/bold cyan]\n")

    # Check for API key
    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
    if not api_key:
        console.print("[bold red]Error:[/bold red] SEMANTIC_SCHOLAR_API_KEY environment variable not set")
        console.print("\nTo download datasets, you need a Semantic Scholar API key:")
        console.print("1. Get an API key from: https://www.semanticscholar.org/product/api#api-key")
        console.print("2. Set it in your environment: export SEMANTIC_SCHOLAR_API_KEY='your-key-here'")
        console.print("3. Or add it to your .env file")
        raise typer.Exit(1)

    storage_path = config.get("datasets.storage_path", "/home/julius/98_storage/s2_datasets")

    downloader = DatasetDownloader(storage_path, api_key)

    with console.status(f"[bold green]Downloading {dataset}..."):
        success = downloader.download_dataset(dataset, release, max_files)

    if success:
        console.print(f"\n[bold green]✓[/bold green] Dataset '{dataset}' downloaded successfully")
        console.print(f"[dim]Location: {downloader.get_dataset_path(dataset)}[/dim]")
    else:
        console.print(f"\n[bold red]✗[/bold red] Failed to download dataset '{dataset}'")
        raise typer.Exit(1)


@app.command("download-essential")
def download_essential(
    max_files: Optional[int] = typer.Option(None, help="Limit files per dataset (for testing)"),
):
    """Download essential datasets (papers + authors)."""
    console.print("\n[bold cyan]Downloading Essential Datasets[/bold cyan]\n")
    console.print("This will download:")
    console.print("  • papers - Paper metadata (title, abstract, authors, citations)")
    console.print("  • authors - Author metadata (name, affiliations, h-index)\n")

    # Check for API key
    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
    if not api_key:
        console.print("[bold red]Error:[/bold red] SEMANTIC_SCHOLAR_API_KEY not set")
        raise typer.Exit(1)

    storage_path = config.get("datasets.storage_path", "/home/julius/98_storage/s2_datasets")

    results = download_essential_datasets(storage_path, api_key, max_files)

    # Show results
    table = Table(title="Download Results")
    table.add_column("Dataset", style="cyan")
    table.add_column("Status", style="green")

    for dataset, success in results.items():
        status = "✓ Success" if success else "✗ Failed"
        style = "green" if success else "red"
        table.add_row(dataset, f"[{style}]{status}[/{style}]")

    console.print("\n")
    console.print(table)


@app.command("status")
def status():
    """Show status of downloaded datasets."""
    console.print("\n[bold cyan]Dataset Status[/bold cyan]\n")

    storage_path = config.get("datasets.storage_path", "/home/julius/98_storage/s2_datasets")
    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")

    downloader = DatasetDownloader(storage_path, api_key)
    manifest = downloader.get_manifest()

    if not manifest.get("datasets"):
        console.print("[yellow]No datasets downloaded yet[/yellow]")
        console.print("\nRun 'optoleads datasets download-essential' to get started")
        return

    table = Table(title="Downloaded Datasets")
    table.add_column("Dataset", style="cyan")
    table.add_column("Release", style="white")
    table.add_column("Downloaded At", style="dim")
    table.add_column("Files", justify="right", style="green")
    table.add_column("Path", style="dim")

    for dataset_name, info in manifest["datasets"].items():
        table.add_row(
            dataset_name,
            info.get("release_id", "unknown"),
            info.get("downloaded_at", "unknown")[:10],
            str(info.get("files_count", 0)),
            info.get("path", "")
        )

    console.print(table)
    console.print(f"\n[dim]Storage path: {storage_path}[/dim]")
    console.print(f"[dim]Last updated: {manifest.get('last_updated', 'never')}[/dim]")


@app.command("update")
def update(
    dataset: str = typer.Argument(..., help="Dataset name to update"),
):
    """Update a dataset using incremental diffs."""
    console.print(f"\n[bold cyan]Updating Dataset: {dataset}[/bold cyan]\n")
    console.print("[yellow]Incremental updates not yet implemented[/yellow]")
    console.print("Coming soon! For now, re-download the dataset to get the latest version.")


if __name__ == "__main__":
    app()
