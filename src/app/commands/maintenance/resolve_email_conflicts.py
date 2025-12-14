"""
Email Conflict Resolution Command.

This command allows users to review and resolve email-to-author matching
conflicts that arise during PDF processing in the fetch workflow.
"""

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.prompt import Prompt, Confirm
from typing import Optional
from datetime import datetime
from db.connection import get_db

console = Console()


def resolve_email_conflicts_command(
    limit: int = typer.Option(10, "--limit", "-l", help="Maximum conflicts to resolve"),
    paper_id: Optional[str] = typer.Option(None, "--paper-id", help="Resolve conflicts for specific paper"),
    auto_skip: bool = typer.Option(False, "--auto-skip", help="Auto-skip low confidence matches (<0.3)"),
) -> None:
    """
    Resolve email-to-author matching conflicts.

    This command displays papers with uncertain email matches and allows
    the user to manually assign emails to the correct authors.

    When emails are extracted from PDFs, they are matched to authors using
    name similarity. If the match confidence is uncertain (0.5-0.8), the
    match is flagged for manual review.

    Examples:
        # Resolve next 10 email conflicts
        optoleads maintenance resolve-email-conflicts

        # Resolve conflicts for a specific paper
        optoleads maintenance resolve-email-conflicts --paper-id 507f1f77bcf86cd799439011

        # Auto-skip very low confidence matches
        optoleads maintenance resolve-email-conflicts --auto-skip
    """
    console.print(Panel(
        "[bold cyan]Email Conflict Resolution[/bold cyan]\n\n"
        "Review uncertain email-to-author matches and manually assign them.",
        title="📧 Email Conflict Resolver",
        border_style="cyan"
    ))

    # Connect to MongoDB
    db = get_db()
    articles_collection = db["articles"]

    # Build query - find papers with either uncertain matches OR unmatched emails
    query = {
        "$or": [
            {"email_extraction.uncertain_matches": {"$exists": True, "$ne": []}},
            {"email_extraction.unmatched_emails": {"$exists": True, "$ne": []}}
        ]
    }

    if paper_id:
        from bson import ObjectId
        try:
            query["_id"] = ObjectId(paper_id)
        except:
            query["_id"] = paper_id

    # Find papers with uncertain email matches
    papers = list(articles_collection.find(query).limit(limit))

    if not papers:
        console.print("[green]✓ No email conflicts to resolve![/green]")
        return

    console.print(f"\nFound {len(papers)} papers with email conflicts\n")

    resolved_count = 0
    skipped_count = 0
    discarded_count = 0

    for paper_idx, paper in enumerate(papers, 1):
        console.print(f"\n[bold]Paper {paper_idx}/{len(papers)}[/bold]")
        console.print(f"[dim]ID: {paper.get('_id')}[/dim]")

        # Display paper title
        title = (
            paper.get("canonical_title") or
            paper.get("searxng_title") or
            paper.get("semantic_scholar", {}).get("title") or
            "Unknown title"
        )
        console.print(f"[cyan]Title:[/cyan] {title[:100]}...")

        # Get email conflicts
        email_extraction = paper.get("email_extraction", {})
        uncertain_matches = email_extraction.get("uncertain_matches", [])
        unmatched_emails = email_extraction.get("unmatched_emails", [])

        # Combine both types for processing
        all_conflicts = []

        # Add uncertain matches
        for match in uncertain_matches:
            match["conflict_type"] = "uncertain"
            all_conflicts.append(match)

        # Add unmatched emails (with all authors as candidates for manual selection)
        for unmatched in unmatched_emails:
            all_conflicts.append({
                "email": unmatched.get("email"),
                "conflict_type": "unmatched",
                "reason": unmatched.get("reason", "no_match"),
                "candidates": [
                    {
                        "author": author.get("name", "Unknown"),
                        "author_id": author.get("authorId"),
                        "author_index": idx,
                        "confidence": 0.0,
                        "match_method": "manual_from_unmatched"
                    }
                    for idx, author in enumerate(paper.get("authors", []))
                ] if paper.get("authors") else []
            })

        if not all_conflicts:
            continue

        # Process each conflict
        matches_to_remove = []
        unmatched_to_remove = []

        for match_idx, match in enumerate(all_conflicts, 1):
            conflict_type = match.get("conflict_type", "uncertain")
            type_label = "Unmatched Email" if conflict_type == "unmatched" else "Uncertain Match"
            type_color = "red" if conflict_type == "unmatched" else "yellow"

            console.print(f"\n[{type_color}]{type_label} {match_idx}/{len(all_conflicts)}:[/{type_color}]")
            console.print(f"[bold]Email:[/bold] {match['email']}")

            if conflict_type == "unmatched":
                reason = match.get("reason", "unknown")
                console.print(f"[dim]Reason: {reason}[/dim]")

            candidates = match.get("candidates", [])
            
            # Auto-skip very low confidence matches
            if auto_skip and candidates:
                max_confidence = max(c.get("confidence", 0.0) for c in candidates)
                if max_confidence < 0.3:
                    console.print("[dim]Auto-skipping (confidence < 0.3)[/dim]")
                    skipped_count += 1
                    continue

            # Display candidates in a table
            table = Table(show_header=True, header_style="bold magenta")
            table.add_column("#", style="dim", width=3)
            table.add_column("Author Name", style="cyan")
            table.add_column("Confidence", justify="right")
            table.add_column("Match Method")

            for idx, candidate in enumerate(candidates, 1):
                confidence = candidate.get("confidence", 0.0)
                confidence_color = "green" if confidence >= 0.7 else "yellow" if confidence >= 0.5 else "red"
                table.add_row(
                    str(idx),
                    candidate.get("author", "Unknown"),
                    f"[{confidence_color}]{confidence:.2f}[/{confidence_color}]",
                    candidate.get("match_method", "unknown")
                )

            console.print(table)

            # Get user decision
            console.print("\n[bold]Options:[/bold]")
            for i in range(1, len(candidates) + 1):
                console.print(f"  {i}: Assign to author #{i}")
            console.print("  s: Skip this match")
            console.print("  n: None of the above (discard email)")
            console.print("  q: Quit conflict resolution")

            choice = Prompt.ask(
                "Your choice",
                choices=[str(i) for i in range(1, len(candidates) + 1)] + ["s", "n", "q"],
                default="s"
            )

            if choice == "q":
                console.print("\n[yellow]Quitting conflict resolution...[/yellow]")
                return

            elif choice == "s":
                skipped_count += 1
                continue

            elif choice == "n":
                # Discard this email - track for removal
                if conflict_type == "uncertain":
                    matches_to_remove.append(match["email"])
                else:  # unmatched
                    unmatched_to_remove.append(match["email"])

                # If it was uncertain, move to unmatched (if not already there)
                if conflict_type == "uncertain":
                    if "unmatched_emails" not in email_extraction:
                        email_extraction["unmatched_emails"] = []

                    email_extraction["unmatched_emails"].append({
                        "email": match["email"],
                        "reason": "user_rejected_all_candidates",
                        "rejected_at": datetime.utcnow().isoformat()
                    })

                console.print("[green]✓ Email discarded[/green]")
                discarded_count += 1

            else:
                # Assign to selected author
                selected_idx = int(choice) - 1
                if 0 <= selected_idx < len(candidates):
                    selected_candidate = candidates[selected_idx]

                    # Track for removal from appropriate list
                    if conflict_type == "uncertain":
                        matches_to_remove.append(match["email"])
                    else:  # unmatched
                        unmatched_to_remove.append(match["email"])

                    # Create matched email entry
                    matched_email = {
                        "email": match["email"],
                        "author": selected_candidate["author"],
                        "author_id": selected_candidate.get("author_id"),
                        "author_index": selected_candidate.get("author_index"),
                        "confidence": selected_candidate["confidence"],
                        "match_method": f"{selected_candidate['match_method']}_manual",
                        "match_details": selected_candidate.get("match_details", {}),
                        "conflict": False,
                        "manual_resolution": True,
                        "resolved_at": datetime.utcnow().isoformat()
                    }

                    # Add to matched_emails
                    if "matched_emails" not in email_extraction:
                        email_extraction["matched_emails"] = []
                    
                    email_extraction["matched_emails"].append(matched_email)

                    # Update author's email in the authors array
                    author_idx = selected_candidate.get("author_index")
                    if author_idx is not None and "authors" in paper:
                        if author_idx < len(paper["authors"]):
                            paper["authors"][author_idx]["email"] = match["email"]
                            paper["authors"][author_idx]["email_confidence"] = selected_candidate["confidence"]
                            paper["authors"][author_idx]["email_match_method"] = f"{selected_candidate['match_method']}_manual"

                    console.print(f"[green]✓ Email assigned to {selected_candidate['author']}[/green]")
                    resolved_count += 1

        # Remove resolved/discarded items from both lists
        email_extraction["uncertain_matches"] = [
            m for m in uncertain_matches
            if m["email"] not in matches_to_remove
        ]

        if "unmatched_emails" in email_extraction:
            email_extraction["unmatched_emails"] = [
                m for m in email_extraction["unmatched_emails"]
                if m.get("email") not in unmatched_to_remove
            ]

        # Update the paper in MongoDB
        articles_collection.update_one(
            {"_id": paper["_id"]},
            {
                "$set": {
                    "email_extraction": email_extraction,
                    "authors": paper.get("authors", [])
                }
            }
        )

        # Check if user wants to continue to next paper
        if paper_idx < len(papers):
            if not Confirm.ask("\n[bold]Continue to next paper?[/bold]", default=True):
                break

    # Summary
    console.print(f"\n[bold]Resolution Summary:[/bold]")
    console.print(f"  Resolved: {resolved_count}")
    console.print(f"  Discarded: {discarded_count}")
    console.print(f"  Skipped: {skipped_count}")
    console.print(f"  Total processed: {resolved_count + discarded_count + skipped_count}")
