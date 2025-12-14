"""
CLI commands for personnel extraction using Prefect flows.

This module provides commands for extracting personnel information from lab
websites using the batch_extract_personnel_flow from Package 4.
"""

from __future__ import annotations

import logging
from typing import Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn
from rich.table import Table
from rich.panel import Panel

from workflows.extraction_flow import (
    extract_personnel_flow,
    extract_and_save_to_lead_flow,
)
from infrastructure.database.repository_manager import RepositoryManager
from shared.logging_setup import setup_logging
from shared.config import config

logger = logging.getLogger(__name__)

personnel_command = typer.Typer()


@personnel_command.command("one")
def extract_one(
    candidate_id: Optional[str] = typer.Option(
        None, "--candidate-id", "-c", help="Candidate document ID"
    ),
    url: Optional[str] = typer.Option(
        None, "--url", "-u", help="Lab website URL (required if no candidate-id)"
    ),
    lead_id: Optional[str] = typer.Option(
        None, "--lead-id", "-l", help="Lead ID to save results to (optional)"
    ),
    primary_researcher_name: Optional[str] = typer.Option(
        "", "--name", "-n", help="Primary researcher name (optional)"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose logging"),
) -> None:
    """Run extraction for a single candidate URL."""
    console = Console()

    # Setup logging
    setup_logging(level="DEBUG" if verbose else "INFO", console_level="CRITICAL")

    if not candidate_id and not url:
        console.print("[bold red]Error:[/bold red] Provide --candidate-id or --url")
        raise typer.Exit(1)

    console.print(
        Panel(
            "Personnel Extraction - Single URL",
            title="[bold cyan]OptoLeads[/bold cyan]",
            border_style="cyan",
        )
    )

    # Get URL from candidate_id if provided
    if candidate_id and not url:
        repo_manager = RepositoryManager()
        candidate_repo = repo_manager.get_candidate_repository()
        candidate = candidate_repo.get_candidate_url_by_id(candidate_id)

        if not candidate:
            console.print(f"[bold red]Error:[/bold red] Candidate {candidate_id} not found")
            raise typer.Exit(1)

        url = candidate.get("url")
        if not primary_researcher_name:
            primary_researcher_name = candidate.get("original_researcher_name", "")
        if not lead_id:
            lead_id = candidate.get("lead_id")

    # Run extraction flow
    console.print(f"\n[cyan]Extracting personnel from:[/cyan] {url}")

    # Get LLM provider from config
    llm_provider = config.llm.llm_provider
    console.print(f"[dim]Using LLM provider: {llm_provider}[/dim]")

    try:
        # If lead_id provided, extract and save
        if lead_id:
            console.print(f"[dim]Saving results to lead: {lead_id}[/dim]")
            result = extract_and_save_to_lead_flow(
                lead_id=lead_id,
                url=url,
                lab_name=primary_researcher_name,
                use_llm=True,
                provider=llm_provider,
            )

            if result.get("success"):
                extraction = result.get("extraction", {})
                update = result.get("update", {})
                personnel = extraction.get("personnel", [])

                console.print("\n[bold green]✓ Success![/bold green]")
                console.print(f"Personnel extracted: {len(personnel)}")
                console.print(f"Emails saved: {update.get('emails_found', 0)}")
                console.print(f"Phones saved: {update.get('phones_found', 0)}")

                # Display personnel table
                if personnel:
                    table = Table(show_header=True, header_style="bold magenta")
                    table.add_column("Name", style="cyan")
                    table.add_column("Role", style="green")
                    table.add_column("Email", style="blue")
                    table.add_column("Phone", style="yellow")

                    for person in personnel:
                        phones = person.get("phones", [])
                        phone_display = phones[0] if phones else ""
                        table.add_row(
                            person.get("name", ""),
                            person.get("role", ""),
                            person.get("email", ""),
                            phone_display,
                        )

                    console.print(table)
            else:
                error_msg = result.get("error", "Unknown error")
                console.print(f"[bold red]✗ Extraction failed:[/bold red] {error_msg}")
                raise typer.Exit(1)
        else:
            # Just extract without saving
            result = extract_personnel_flow(
                url=url,
                lab_name=primary_researcher_name,
                use_llm=True,
                provider=llm_provider,
            )

            if result.get("success"):
                personnel = result.get("personnel", [])
                console.print("\n[bold green]✓ Success![/bold green]")
                console.print(f"Personnel extracted: {len(personnel)}")

                # Display personnel table
                if personnel:
                    table = Table(show_header=True, header_style="bold magenta")
                    table.add_column("Name", style="cyan")
                    table.add_column("Role", style="green")
                    table.add_column("Email", style="blue")

                    for person in personnel:
                        table.add_row(
                            person.get("name", ""),
                            person.get("role", ""),
                            person.get("email", ""),
                        )

                    console.print(table)
            else:
                error_msg = result.get("error", "Unknown error")
                console.print(f"[bold red]✗ Extraction failed:[/bold red] {error_msg}")
                raise typer.Exit(1)

    except Exception as e:
        logger.error(f"Extraction failed: {e}", exc_info=True)
        console.print(f"[bold red]✗ Error:[/bold red] {e}")
        raise typer.Exit(1)


@personnel_command.command("batch")
def extract_batch(
    limit: int = typer.Option(
        10, "--limit", "-l", help="Max pending candidates to process"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose logging"),
) -> None:
    """Run extraction for a batch of pending candidates."""
    console = Console()

    # Setup logging
    if verbose:
        setup_logging(level="DEBUG", console_level="INFO", use_rich=True)
    else:
        setup_logging(level="INFO", console_level="CRITICAL")

    console.print(
        Panel(
            "👥 Personnel Extraction from Lab Websites 👥",
            title="[bold cyan]OptoLeads[/bold cyan]",
            border_style="cyan",
        )
    )

    # Get pending candidates
    repo_manager = RepositoryManager()
    candidate_repo = repo_manager.get_candidate_repository()
    lead_repo = repo_manager.get_lead_repository()

    # Show total count of lab websites ready for extraction
    total_ready = lead_repo._collection.count_documents({
        "status": "discovery_lab_url_found",
        "lab_url": {"$exists": True, "$ne": "", "$not": {"$regex": "linkedin.com"}},
        "extraction_details": {"$exists": False}
    })

    if limit > 0 and total_ready > limit:
        console.print(
            f"\n[bold cyan]Total lab websites ready for extraction:[/bold cyan] [bold]{total_ready}[/bold] "
            f"(processing [yellow]{limit}[/yellow] this run)"
        )
    else:
        console.print(
            f"\n[bold cyan]Total lab websites ready for extraction:[/bold cyan] [bold]{total_ready}[/bold]"
        )

    # First check if there are any in the candidate_urls collection (old workflow)
    pending = candidate_repo.get_candidate_urls_to_extract(limit=limit)

    # If none found, look in leads collection (new workflow)
    if not pending:
        leads_to_extract = list(lead_repo._collection.find(
            {
                "status": "discovery_lab_url_found",
                "lab_url": {"$exists": True, "$ne": "", "$not": {"$regex": "linkedin.com"}},
                "extraction_details": {"$exists": False}
            },
            limit=limit
        ))

        if not leads_to_extract:
            console.print("[yellow]No pending candidates found.[/yellow]")
            return

        # Convert leads to URL format for extraction
        pending = []
        for lead in leads_to_extract:
            pending.append({
                "_id": lead.get("_id"),
                "url": lead.get("lab_url"),
                "original_researcher_name": lead.get("name", ""),
                "lead_id": str(lead.get("_id")),
            })

    if not pending:
        console.print("[yellow]No pending candidates found.[/yellow]")
        return

    console.print(f"\n[cyan]Processing {len(pending)} candidates...[/cyan]\n")

    # Stats tracking
    stats = {
        "personnel_extracted": 0,
        "lab_urls_processed": 0,
        "leads_updated": 0,
        "emails_saved": 0,
        "phones_saved": 0,
        "errors_occurred": 0,
    }

    # Create progress bar
    progress = Progress(
        SpinnerColumn(),
        "[progress.description]{task.description}",
        BarColumn(),
        "[progress.percentage]{task.percentage:>3.0f}%",
        TextColumn("[bold green]{task.completed}/{task.total}"),
        console=console,
    )

    # Get LLM provider from config
    llm_provider = config.llm.llm_provider
    console.print(f"[dim]Using LLM provider: {llm_provider}[/dim]\n")

    with progress:
        task = progress.add_task(
            "[cyan]Extracting and saving personnel...", total=len(pending)
        )

        try:
            # Process each candidate individually to save results
            for cand in pending:
                url = (
                    cand.get("url")
                    if isinstance(cand, dict)
                    else getattr(cand, "url", None)
                )
                lab_name = (
                    cand.get("original_researcher_name", "")
                    if isinstance(cand, dict)
                    else getattr(cand, "original_researcher_name", "")
                )
                lead_id = (
                    cand.get("lead_id")
                    if isinstance(cand, dict)
                    else getattr(cand, "lead_id", None)
                )

                if not url:
                    stats["errors_occurred"] += 1
                    progress.update(task, advance=1)
                    continue

                # If we have a lead_id, use extract_and_save_to_lead_flow
                # Otherwise, just extract without saving
                if lead_id:
                    result = extract_and_save_to_lead_flow(
                        lead_id=lead_id,
                        url=url,
                        lab_name=lab_name,
                        use_llm=True,
                        provider=llm_provider,
                    )

                    if result.get("success"):
                        extraction = result.get("extraction", {})
                        update = result.get("update", {})

                        personnel = extraction.get("personnel", [])
                        stats["personnel_extracted"] += len(personnel)
                        stats["lab_urls_processed"] += 1
                        stats["leads_updated"] += 1
                        stats["emails_saved"] += update.get("emails_found", 0)
                        stats["phones_saved"] += update.get("phones_found", 0)
                    else:
                        stats["errors_occurred"] += 1
                else:
                    # Fallback: extract without saving
                    result = extract_personnel_flow(
                        url=url,
                        lab_name=lab_name,
                        use_llm=True,
                        provider=llm_provider,
                    )

                    if result.get("success"):
                        personnel = result.get("personnel", [])
                        stats["personnel_extracted"] += len(personnel)
                        stats["lab_urls_processed"] += 1
                    else:
                        stats["errors_occurred"] += 1

                progress.update(task, advance=1)

        except Exception as e:
            logger.error(f"Batch extraction failed: {e}", exc_info=True)
            console.print(f"[bold red]✗ Error:[/bold red] {e}")
            raise typer.Exit(1)

    # Final Summary
    summary_table = Table(show_header=True, header_style="bold magenta")
    summary_table.add_column("Metric", style="dim")
    summary_table.add_column("Value", justify="right")
    summary_table.add_row("Lab URLs Processed", str(stats["lab_urls_processed"]))
    summary_table.add_row("Personnel Extracted", str(stats["personnel_extracted"]))
    summary_table.add_row("Leads Updated", str(stats["leads_updated"]))
    summary_table.add_row("Emails Saved", str(stats["emails_saved"]))
    summary_table.add_row("Phones Saved", str(stats["phones_saved"]))
    summary_table.add_row("Errors Occurred", str(stats["errors_occurred"]))

    console.print(
        "\n",
        Panel(
            summary_table,
            title="[bold green]Extraction Complete[/bold green]",
            border_style="green",
        ),
    )
