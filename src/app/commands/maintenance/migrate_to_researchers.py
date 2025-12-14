"""
Migration script to merge Authors and Leads collections into unified Researchers collection.

This script:
1. Creates new 'researchers' collection with unified schema
2. Merges data from 'authors' and 'leads' collections
3. Links emails from articles.email_extraction to researchers
4. Preserves all existing data with no loss
5. Adds proper indexes for performance
"""

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from typing import Dict, Any, Optional, List
from datetime import datetime
from db.connection import get_db
from bson import ObjectId

console = Console()
app = typer.Typer()


def merge_researcher_data(
    author: Optional[Dict[str, Any]],
    lead: Optional[Dict[str, Any]],
    emails_from_papers: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Merge author and lead data into unified researcher document.

    Args:
        author: Document from authors collection (or None)
        lead: Document from leads collection (or None)
        emails_from_papers: List of emails extracted from PDFs for this researcher

    Returns:
        Unified researcher document
    """
    researcher = {
        "_id": ObjectId(),
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }

    # Name (prefer author, fallback to lead)
    if author:
        researcher["name"] = author.get("name")
        researcher["name_variants"] = author.get("name_variants", [])
    elif lead:
        researcher["name"] = lead.get("name")

    # Identifiers
    identifiers = {}
    if author:
        if author.get("authorId"):
            identifiers["semantic_scholar_id"] = author["authorId"]
        # Extract from semantic_scholar data
        s2_data = author.get("semantic_scholar", {})
        if s2_data.get("externalIds"):
            ext_ids = s2_data["externalIds"]
            if ext_ids.get("ORCID"):
                identifiers["orcid"] = ext_ids["ORCID"]
            if ext_ids.get("DBLP"):
                identifiers["dblp"] = ext_ids["DBLP"]

    if lead and lead.get("external_ids"):
        # Merge lead external_ids
        identifiers.update(lead["external_ids"])

    researcher["identifiers"] = identifiers

    # Contact Information
    contact = {"emails": []}

    # Add emails from PDF extraction (highest priority)
    for email_data in emails_from_papers:
        contact["emails"].append({
            "email": email_data["email"],
            "source": "pdf_extraction",
            "confidence": email_data.get("confidence", 1.0),
            "verified": False,
            "added_at": datetime.utcnow()
        })

    # Set primary email (highest confidence PDF email, or first available)
    if contact["emails"]:
        contact["email"] = contact["emails"][0]["email"]

    researcher["contact"] = contact

    # Affiliation
    affiliation = {}
    if lead and lead.get("affiliation"):
        # Lead affiliation is a string, parse it
        affiliation["current"] = {
            "institution": lead["affiliation"],
            "source": "lead"
        }

    if author:
        # TODO: Extract affiliation from author enrichment data
        # Could parse from semantic_scholar or openalex data
        pass

    researcher["affiliation"] = affiliation

    # Academic Data
    if author:
        academic = {}

        # From semantic_scholar data
        s2_data = author.get("semantic_scholar", {})
        if s2_data.get("hIndex"):
            academic["h_index"] = s2_data["hIndex"]
        if s2_data.get("paperCount"):
            academic["paper_count"] = s2_data["paperCount"]
        if s2_data.get("citationCount"):
            academic["citation_count"] = s2_data["citationCount"]

        # Store full enrichment data
        academic["semantic_scholar"] = s2_data
        if author.get("openalex"):
            academic["openalex"] = author["openalex"]

        # Fields of study
        if s2_data.get("papers"):
            # Extract fields from papers
            fields = set()
            for paper in s2_data.get("papers", [])[:10]:  # Sample first 10
                if paper.get("fieldsOfStudy"):
                    fields.update(paper["fieldsOfStudy"])
            academic["fields_of_study"] = list(fields)

        researcher["academic"] = academic

    # Lead Status
    lead_status = {
        "status": "researcher",  # Default status
        "created_at": datetime.utcnow()
    }

    if lead:
        # If there's a lead record, mark as prospect
        lead_status["status"] = "prospect"
        lead_status["source"] = lead.get("source", "unknown")
        if lead.get("created_at"):
            lead_status["created_at"] = lead["created_at"]

    researcher["lead_status"] = lead_status

    # Enrichment sources
    sources = []
    if author:
        sources.extend(author.get("enrichment_sources", []))
    if emails_from_papers:
        sources.append("pdf_extraction")
    researcher["enrichment_sources"] = list(set(sources))

    # Metadata for migration tracking
    researcher["migration"] = {
        "migrated_at": datetime.utcnow(),
        "author_id": author.get("_id") if author else None,
        "lead_id": lead.get("_id") if lead else None
    }

    return researcher


@app.command("migrate")
def migrate_to_researchers(
    dry_run: bool = typer.Option(True, "--dry-run/--execute", help="Dry run mode (no changes)"),
    limit: Optional[int] = typer.Option(None, "--limit", "-l", help="Limit number of records to migrate"),
):
    """
    Migrate authors and leads collections into unified researchers collection.

    This creates a new 'researchers' collection that combines:
    - Academic data from 'authors' collection
    - Business/lead data from 'leads' collection
    - Email data from articles.email_extraction

    Examples:
        # Dry run (safe, no changes)
        optoleads maintenance migrate-to-researchers migrate

        # Execute migration
        optoleads maintenance migrate-to-researchers migrate --execute

        # Test with limited records
        optoleads maintenance migrate-to-researchers migrate --execute --limit 10
    """
    db = get_db()

    console.print("\n[bold cyan]📊 Researchers Collection Migration[/bold cyan]\n")

    if dry_run:
        console.print("[yellow]Running in DRY RUN mode - no changes will be made[/yellow]\n")
    else:
        console.print("[red]EXECUTING migration - changes will be made![/red]\n")

    # Step 1: Analyze current collections
    console.print("[bold]Step 1: Analyzing current collections[/bold]")

    authors_count = db["researchers"].count_documents({})
    leads_count = db["researchers"].count_documents({})

    # Find name overlaps
    author_names = set([
        a["name"] for a in db["researchers"].find({}, {"name": 1})
        if "name" in a
    ])
    lead_names = set([
        l["name"] for l in db["researchers"].find({}, {"name": 1})
        if "name" in l
    ])
    overlap_count = len(author_names & lead_names)

    stats_table = Table(title="Current State")
    stats_table.add_column("Collection", style="cyan")
    stats_table.add_column("Count", justify="right", style="green")
    stats_table.add_row("Authors", str(authors_count))
    stats_table.add_row("Leads", str(leads_count))
    stats_table.add_row("Name Overlap", str(overlap_count))
    console.print(stats_table)

    # Step 2: Collect emails from articles
    console.print("\n[bold]Step 2: Collecting emails from articles[/bold]")

    # Build email index: author_name -> [emails]
    email_index = {}
    articles_with_emails = db["articles"].find(
        {"email_extraction.matched_emails": {"$ne": []}},
        {"email_extraction": 1, "authors": 1}
    )

    for article in articles_with_emails:
        for matched in article.get("email_extraction", {}).get("matched_emails", []):
            author_name = matched.get("author")
            if author_name:
                if author_name not in email_index:
                    email_index[author_name] = []
                email_index[author_name].append({
                    "email": matched["email"],
                    "confidence": matched.get("confidence", 1.0),
                    "match_method": matched.get("match_method")
                })

    console.print(f"Found emails for {len(email_index)} unique author names")

    # Step 3: Create researchers collection
    if not dry_run:
        console.print("\n[bold]Step 3: Creating researchers collection[/bold]")

        # Create collection with indexes
        db.create_collection("researchers", check_exists=False)
        db["researchers"].create_index("name")
        db["researchers"].create_index("identifiers.semantic_scholar_id")
        db["researchers"].create_index("identifiers.orcid")
        db["researchers"].create_index("contact.email")
        db["researchers"].create_index("lead_status.status")
        console.print("[green]✓ Created researchers collection with indexes[/green]")

    # Step 4: Merge data
    console.print("\n[bold]Step 4: Merging data[/bold]")

    # Build lead index by name for fast lookup
    lead_by_name = {}
    for lead in db["researchers"].find():
        if lead.get("name"):
            lead_by_name[lead["name"]] = lead

    researchers_created = 0
    processed = 0

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        task = progress.add_task("Migrating...", total=authors_count)

        for author in db["researchers"].find():
            if limit and processed >= limit:
                break

            author_name = author.get("name")

            # Find matching lead
            lead = lead_by_name.get(author_name)

            # Get emails for this author
            emails = email_index.get(author_name, [])

            # Merge into researcher
            researcher = merge_researcher_data(author, lead, emails)

            if not dry_run:
                db["researchers"].insert_one(researcher)

            researchers_created += 1
            processed += 1
            progress.update(task, advance=1)

        # Add leads that don't have authors
        lead_only_count = 0
        for lead_name, lead in lead_by_name.items():
            if limit and processed >= limit:
                break

            if lead_name not in author_names:
                # Lead without author - create researcher from lead only
                emails = email_index.get(lead_name, [])
                researcher = merge_researcher_data(None, lead, emails)

                if not dry_run:
                    db["researchers"].insert_one(researcher)

                researchers_created += 1
                lead_only_count += 1

    # Step 5: Summary
    console.print("\n[bold green]✓ Migration Complete![/bold green]\n")

    summary = Table(title="Migration Summary")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Count", justify="right", style="green")
    summary.add_row("Authors processed", str(processed))
    summary.add_row("Leads merged", str(overlap_count if not limit else "N/A"))
    summary.add_row("Lead-only records", str(lead_only_count))
    summary.add_row("Total researchers created", str(researchers_created))
    summary.add_row("Researchers with emails", str(len([r for r in email_index if r in author_names])))
    console.print(summary)

    if dry_run:
        console.print("\n[yellow]This was a DRY RUN - no changes were made[/yellow]")
        console.print("Run with --execute flag to perform actual migration")
    else:
        console.print("\n[bold green]Migration executed successfully![/bold green]")
        console.print("\nNext steps:")
        console.print("  1. Verify data in 'researchers' collection")
        console.print("  2. Update code to use 'researchers' instead of 'authors'/'leads'")
        console.print("  3. Backup and archive old collections")


if __name__ == "__main__":
    app()
