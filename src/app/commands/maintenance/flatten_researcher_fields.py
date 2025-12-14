"""
Flatten nested researcher fields to top level for easier querying.

This command updates existing researchers in the database to extract key fields
from nested semantic_scholar and openalex objects to the top level.
"""

import typer
from rich.console import Console
from rich.table import Table
from infrastructure.database.mongodb_client import get_db

console = Console()


def flatten_researcher_fields_command():
    """
    Flatten nested researcher enrichment fields to top level.

    Extracts fields like h_index, paper_count, affiliations from nested
    semantic_scholar and openalex objects to make them easier to query.
    """
    console.print("\n[bold cyan]Flattening Researcher Fields[/bold cyan]\n")

    db = get_db()
    researchers_collection = db["researchers"]

    # Get all researchers
    researchers = list(researchers_collection.find())
    total = len(researchers)

    if total == 0:
        console.print("[yellow]No researchers found in database[/yellow]")
        return

    console.print(f"Found {total} researchers to process\n")

    updated_count = 0
    skipped_count = 0

    for researcher in researchers:
        researcher_id = researcher["_id"]
        name = researcher.get("name", "Unknown")

        update_fields = {}

        # Extract Semantic Scholar fields
        if "semantic_scholar" in researcher:
            ss = researcher["semantic_scholar"]

            # Core metrics
            if "hIndex" in ss:
                update_fields["h_index"] = ss["hIndex"]
            if "paperCount" in ss:
                update_fields["paper_count"] = ss["paperCount"]
            if "citationCount" in ss:
                update_fields["citation_count"] = ss["citationCount"]
            if "homepage" in ss:
                update_fields["homepage"] = ss["homepage"]
            if "url" in ss:
                update_fields["url"] = ss["url"]

            # Affiliations
            affiliations = ss.get("affiliations", [])
            if affiliations:
                update_fields["affiliations"] = affiliations
                update_fields["current_affiliation"] = affiliations[0]

            # External IDs
            ext_ids = ss.get("externalIds", {})
            if ext_ids:
                if "ORCID" in ext_ids:
                    update_fields["orcid"] = ext_ids["ORCID"]
                if "DBLP" in ext_ids:
                    update_fields["dblp"] = ext_ids["DBLP"]

        # Extract OpenAlex fields
        if "openalex" in researcher:
            oa = researcher["openalex"]

            # OpenAlex ORCID (preferred over Semantic Scholar)
            if "orcid" in oa and "orcid" not in update_fields:
                update_fields["orcid"] = oa["orcid"]

            # OpenAlex metrics (if not already from S2)
            if "works_count" in oa and "paper_count" not in update_fields:
                update_fields["paper_count"] = oa["works_count"]
            if "cited_by_count" in oa and "citation_count" not in update_fields:
                update_fields["citation_count"] = oa["cited_by_count"]
            if "h_index" in oa and "h_index" not in update_fields:
                update_fields["h_index"] = oa["h_index"]
            if "i10_index" in oa:
                update_fields["i10_index"] = oa["i10_index"]

            # Institution data (only if we don't already have affiliation from S2)
            if "last_known_institutions" in oa:
                institutions = oa["last_known_institutions"]
                if institutions and "current_affiliation" not in update_fields:
                    update_fields["current_affiliation"] = institutions[0].get("display_name")
                    update_fields["affiliation_ror"] = institutions[0].get("ror")
                    update_fields["affiliation_country"] = institutions[0].get("country_code")

            # Research topics (top 3)
            if "topics" in oa and oa["topics"]:
                update_fields["research_topics"] = [
                    {"topic": t.get("display_name"), "count": t.get("count")}
                    for t in oa["topics"][:3]
                ]

        # Extract PubMed fields
        if "pubmed" in researcher:
            pm = researcher["pubmed"]

            # PubMed ORCID (if not already present from other sources)
            if "orcid" in pm and "orcid" not in update_fields:
                update_fields["orcid"] = pm["orcid"]

            # PubMed affiliations (if not already present)
            if "affiliations" in pm and "affiliations" not in update_fields:
                update_fields["affiliations"] = pm["affiliations"]
                if pm["affiliations"] and "current_affiliation" not in update_fields:
                    update_fields["current_affiliation"] = pm["affiliations"][0]

            # PubMed emails (store as list)
            if "emails" in pm and pm["emails"]:
                update_fields["pubmed_emails"] = pm["emails"]
                # If no email set yet, use first PubMed email
                if "email" not in researcher and pm["emails"]:
                    update_fields["email"] = pm["emails"][0]
                    update_fields["email_source"] = "pubmed"

            # PubMed phone numbers
            if "phone_numbers" in pm and pm["phone_numbers"]:
                update_fields["pubmed_phones"] = pm["phone_numbers"]

        if update_fields:
            researchers_collection.update_one(
                {"_id": researcher_id},
                {"$set": update_fields}
            )
            updated_count += 1
            console.print(f"  ✓ Updated: {name[:50]}")
        else:
            skipped_count += 1
            console.print(f"  ⊙ Skipped: {name[:50]} (no enrichment data)")

    # Summary
    console.print(f"\n[bold green]Flattening Complete[/bold green]")
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", justify="right", style="green")

    table.add_row("Total Researchers", str(total))
    table.add_row("Updated", str(updated_count))
    table.add_row("Skipped", str(skipped_count))

    console.print(table)

    # Show sample of flattened fields
    sample = researchers_collection.find_one({"h_index": {"$exists": True}})
    if sample:
        console.print(f"\n[bold]Sample Flattened Fields:[/bold]")
        console.print(f"  Name: {sample.get('name')}")
        console.print(f"  H-index: {sample.get('h_index')}")
        console.print(f"  Papers: {sample.get('paper_count')}")
        console.print(f"  Citations: {sample.get('citation_count')}")
        console.print(f"  Affiliation: {sample.get('current_affiliation', 'N/A')}")
        console.print(f"  ORCID: {sample.get('orcid', 'N/A')}")
