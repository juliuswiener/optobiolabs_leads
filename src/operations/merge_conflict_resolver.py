"""
Merge Conflict Resolver for Paper Canonicalization.

This module provides tools to identify, display, and resolve merge conflicts
that occur during paper canonicalization in the fetch workflow.
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich import box

logger = logging.getLogger(__name__)
console = Console()


class MergeResolution(Enum):
    """Resolution options for merge conflicts."""
    MERGE_ANYWAY = "merge_anyway"  # Merge, prefer non-null values
    KEEP_LEFT = "keep_left"        # Keep the existing record
    KEEP_RIGHT = "keep_right"      # Use the new record
    SKIP = "skip"                  # Skip this conflict for now
    MANUAL = "manual"              # Manual field-by-field resolution


@dataclass
class MergeConflict:
    """Represents a merge conflict between two paper records."""
    conflict_id: str
    left_record: Dict[str, Any]    # Existing record
    right_record: Dict[str, Any]   # New record to merge
    conflicting_fields: List[str]
    merge_key: str                 # e.g., DOI or title
    conflict_type: str             # e.g., "doi_match", "title_match"


class MergeConflictResolver:
    """
    Interactive resolver for paper merge conflicts.

    Displays conflicts in a side-by-side table and prompts user for resolution.
    """

    def __init__(self):
        """Initialize the conflict resolver."""
        self.console = Console()
        self.resolved_count = 0
        self.skipped_count = 0

    def find_conflicts(
        self,
        collection_name: str = "articles",
        limit: Optional[int] = None
    ) -> List[MergeConflict]:
        """
        Find merge conflicts in the database.

        Args:
            collection_name: MongoDB collection to check
            limit: Maximum number of conflicts to return

        Returns:
            List of MergeConflict objects
        """
        from db.connection import get_db

        db = get_db()
        collection = db[collection_name]

        # Find records marked with merge conflicts
        # Assuming conflicts are tracked with a field like "merge_conflict"
        query = {
            "$or": [
                {"merge_conflict": {"$exists": True}},
                {"merge_status": "conflict"},
                {"canonical_conflict": {"$exists": True}}
            ]
        }

        cursor = collection.find(query)
        if limit:
            cursor = cursor.limit(limit)

        conflicts = []
        for doc in cursor:
            conflict = self._parse_conflict_document(doc)
            if conflict:
                conflicts.append(conflict)

        logger.info(f"Found {len(conflicts)} merge conflicts")
        return conflicts

    def _parse_conflict_document(self, doc: Dict[str, Any]) -> Optional[MergeConflict]:
        """
        Parse a document with merge conflict information.

        Args:
            doc: MongoDB document with conflict data

        Returns:
            MergeConflict object or None if parsing fails
        """
        try:
            # Extract conflict information
            # Check for old-style merge_conflict or new-style canonical_conflict
            conflict_data = doc.get("merge_conflict") or doc.get("canonical_conflict", {})

            if not conflict_data:
                return None

            # Handle old-style merge conflicts (with existing/incoming records)
            if "existing" in conflict_data and "incoming" in conflict_data:
                left_record = conflict_data.get("existing", doc)
                right_record = conflict_data.get("incoming", {})
                conflicting_fields = self._find_conflicting_fields(left_record, right_record)
                merge_key = left_record.get("doi") or left_record.get("title", "unknown")
                conflict_type = conflict_data.get("type", "unknown")

            # Handle new-style canonical conflicts (from multi-source enrichment)
            elif "conflicts" in conflict_data:
                # Build synthetic left/right records from source data for comparison
                source_data = doc.get("source_data", {})
                left_record = self._build_record_from_sources(doc, ["semantic_scholar", "pubmed"])
                right_record = self._build_record_from_sources(doc, ["openalex"])

                # Extract conflicting field names from conflict list
                conflicting_fields = list(set(c.get("field") for c in conflict_data.get("conflicts", []) if c.get("field")))

                # Use canonical_id or title as merge key
                merge_key = doc.get("canonical_id") or doc.get("title", "unknown")
                conflict_type = conflict_data.get("type", "multi_source_conflict")

            else:
                logger.warning(f"Unknown conflict format for document {doc.get('_id')}")
                return None

            return MergeConflict(
                conflict_id=str(doc["_id"]),
                left_record=left_record,
                right_record=right_record,
                conflicting_fields=conflicting_fields,
                merge_key=merge_key,
                conflict_type=conflict_type
            )

        except Exception as e:
            logger.error(f"Error parsing conflict document: {e}")
            return None

    def _build_record_from_sources(self, doc: Dict[str, Any], sources: List[str]) -> Dict[str, Any]:
        """
        Build a synthetic record from specified source data for comparison.

        Args:
            doc: Full canonical document
            sources: List of source names to include (e.g., ["semantic_scholar", "pubmed"])

        Returns:
            Synthetic record with fields from specified sources
        """
        record = {}
        source_data = doc.get("source_data", {})

        # Extract key fields from specified sources
        for source in sources:
            if source in source_data and source_data[source]:
                src = source_data[source]

                # DOI
                if src.get("doi") or src.get("externalIds", {}).get("DOI"):
                    record["doi"] = src.get("doi") or src["externalIds"]["DOI"]

                # Title
                if src.get("title"):
                    record["title"] = src["title"]

                # Year
                if src.get("year") or src.get("publicationDate"):
                    year = src.get("year")
                    if not year and src.get("publicationDate"):
                        try:
                            year = int(src["publicationDate"][:4])
                        except:
                            pass
                    if year:
                        record["year"] = year

                # Authors
                if src.get("authors") or src.get("authorships"):
                    authors = src.get("authors") or src.get("authorships", [])
                    if authors:
                        record["authors"] = [a.get("name") or a.get("display_name", "") for a in authors]

        # Also include canonical fields for comparison
        for field in ["doi", "title", "publication", "authors", "author_count"]:
            if field in doc and field not in record:
                record[field] = doc[field]

        return record

    def _find_conflicting_fields(
        self,
        left: Dict[str, Any],
        right: Dict[str, Any]
    ) -> List[str]:
        """
        Find fields that differ between two records.

        Args:
            left: Left record
            right: Right record

        Returns:
            List of field names that differ
        """
        conflicting = []

        # Get all unique keys
        all_keys = set(left.keys()) | set(right.keys())

        # Exclude internal MongoDB fields and timestamps
        exclude_fields = {
            "_id", "created_at", "updated_at", "merge_conflict", "merge_status",
            "canonical_conflict", "merge_metadata", "enrichment", "source_data"
        }

        for key in all_keys:
            if key in exclude_fields:
                continue

            left_val = left.get(key)
            right_val = right.get(key)

            # Normalize values for comparison
            left_normalized = self._normalize_value(left_val)
            right_normalized = self._normalize_value(right_val)

            # Only consider it a conflict if normalized values differ
            if left_normalized != right_normalized:
                # Skip if both are effectively empty after normalization
                if self._is_empty(left_normalized) and self._is_empty(right_normalized):
                    continue

                conflicting.append(key)

        return conflicting

    def _normalize_value(self, value: Any) -> Any:
        """
        Normalize a value for comparison.

        - Strings: strip whitespace, convert empty to None
        - Lists: remove empty items, sort for consistent comparison
        - Dicts: recursively normalize
        - Numbers: keep as-is

        Args:
            value: Value to normalize

        Returns:
            Normalized value
        """
        if value is None:
            return None

        if isinstance(value, str):
            # Strip whitespace
            normalized = value.strip()
            # Convert empty string to None
            return normalized if normalized else None

        if isinstance(value, list):
            # Normalize each item and filter out empty values
            normalized_list = [
                self._normalize_value(item) for item in value
                if not self._is_empty(self._normalize_value(item))
            ]
            # Return None if list is empty after normalization
            return normalized_list if normalized_list else None

        if isinstance(value, dict):
            # Recursively normalize dict values
            normalized_dict = {
                k: self._normalize_value(v)
                for k, v in value.items()
                if not self._is_empty(self._normalize_value(v))
            }
            return normalized_dict if normalized_dict else None

        # For numbers, booleans, etc., return as-is
        return value

    def _is_empty(self, value: Any) -> bool:
        """
        Check if a value is effectively empty.

        Args:
            value: Value to check

        Returns:
            True if value is empty, False otherwise
        """
        if value is None:
            return True

        if isinstance(value, str):
            return not value.strip()

        if isinstance(value, (list, dict)):
            return len(value) == 0

        # Numbers and booleans are never empty
        return False

    def display_conflict(self, conflict: MergeConflict, index: int, total: int):
        """
        Display a merge conflict in a rich table.

        Args:
            conflict: MergeConflict to display
            index: Current conflict index
            total: Total number of conflicts
        """
        self.console.clear()

        # Header
        self.console.print(f"\n[bold cyan]Merge Conflict Resolution[/bold cyan]")
        self.console.print(f"[dim]Conflict {index + 1} of {total}[/dim]")
        self.console.print(f"[yellow]Merge Key:[/yellow] {conflict.merge_key}")
        self.console.print(f"[yellow]Conflict Type:[/yellow] {conflict.conflict_type}\n")

        # Create side-by-side comparison table
        table = Table(
            title="Field Comparison",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold magenta"
        )

        table.add_column("Field", style="cyan", width=20)
        table.add_column("Existing (Left)", style="green", width=40)
        table.add_column("Incoming (Right)", style="yellow", width=40)
        table.add_column("Status", style="red", width=10)

        # Add rows for conflicting fields
        for field in conflict.conflicting_fields:
            left_val = conflict.left_record.get(field, "")
            right_val = conflict.right_record.get(field, "")

            # Format values for display
            left_str = self._format_value(left_val)
            right_str = self._format_value(right_val)

            # Determine status
            if not left_val and right_val:
                status = "Missing ←"
            elif left_val and not right_val:
                status = "Missing →"
            else:
                status = "Conflict"

            table.add_row(field, left_str, right_str, status)

        # Also show non-conflicting important fields
        important_fields = ["title", "doi", "pmid", "authors", "year", "journal"]
        for field in important_fields:
            if field not in conflict.conflicting_fields:
                val = conflict.left_record.get(field) or conflict.right_record.get(field)
                if val:
                    val_str = self._format_value(val)
                    table.add_row(
                        field,
                        val_str,
                        val_str,
                        "[dim]Same[/dim]"
                    )

        self.console.print(table)

    def _format_value(self, value: Any) -> str:
        """
        Format a value for display in the table.

        Args:
            value: Value to format

        Returns:
            Formatted string
        """
        if value is None:
            return "[dim]None[/dim]"

        if isinstance(value, str):
            # Truncate long strings
            if len(value) > 50:
                return value[:47] + "..."
            return value

        if isinstance(value, list):
            if len(value) == 0:
                return "[dim][][/dim]"
            if len(value) <= 3:
                return ", ".join(str(v) for v in value)
            return f"{', '.join(str(v) for v in value[:3])}, ... ({len(value)} total)"

        if isinstance(value, dict):
            return f"{{...}} ({len(value)} keys)"

        return str(value)

    def prompt_resolution(self, conflict: MergeConflict) -> MergeResolution:
        """
        Prompt user for conflict resolution.

        Args:
            conflict: MergeConflict to resolve

        Returns:
            MergeResolution choice
        """
        self.console.print("\n[bold]How would you like to resolve this conflict?[/bold]\n")

        choices = {
            "1": ("Merge Anyway", MergeResolution.MERGE_ANYWAY, "Merge, preferring non-null values"),
            "2": ("Keep Left", MergeResolution.KEEP_LEFT, "Keep existing record"),
            "3": ("Keep Right", MergeResolution.KEEP_RIGHT, "Use incoming record"),
            "4": ("Manual", MergeResolution.MANUAL, "Choose field-by-field"),
            "5": ("Skip", MergeResolution.SKIP, "Skip for now")
        }

        for key, (name, _, desc) in choices.items():
            self.console.print(f"  [{key}] [bold]{name}[/bold] - [dim]{desc}[/dim]")

        choice = Prompt.ask(
            "\nYour choice",
            choices=list(choices.keys()),
            default="1"
        )

        return choices[choice][1]

    def apply_resolution(
        self,
        conflict: MergeConflict,
        resolution: MergeResolution,
        collection_name: str = "articles"
    ) -> bool:
        """
        Apply the resolution to the database.

        Args:
            conflict: MergeConflict to resolve
            resolution: Resolution choice
            collection_name: MongoDB collection name

        Returns:
            True if successful
        """
        from db.connection import get_db

        db = get_db()
        collection = db[collection_name]

        try:
            if resolution == MergeResolution.SKIP:
                logger.info(f"Skipped conflict: {conflict.merge_key}")
                self.skipped_count += 1
                return True

            elif resolution == MergeResolution.KEEP_LEFT:
                # Remove conflict marker, keep existing record
                collection.update_one(
                    {"_id": conflict.conflict_id},
                    {
                        "$unset": {"merge_conflict": "", "merge_status": "", "canonical_conflict": ""},
                        "$set": {"merge_resolved": True, "merge_resolution": "keep_left"}
                    }
                )
                logger.info(f"Kept left record: {conflict.merge_key}")
                self.resolved_count += 1
                return True

            elif resolution == MergeResolution.KEEP_RIGHT:
                # Replace with right record
                collection.update_one(
                    {"_id": conflict.conflict_id},
                    {
                        "$set": {
                            **conflict.right_record,
                            "merge_resolved": True,
                            "merge_resolution": "keep_right"
                        },
                        "$unset": {"merge_conflict": "", "merge_status": "", "canonical_conflict": ""}
                    }
                )
                logger.info(f"Kept right record: {conflict.merge_key}")
                self.resolved_count += 1
                return True

            elif resolution == MergeResolution.MERGE_ANYWAY:
                # Merge, preferring non-null values
                merged = self._merge_records(conflict.left_record, conflict.right_record)
                collection.update_one(
                    {"_id": conflict.conflict_id},
                    {
                        "$set": {
                            **merged,
                            "merge_resolved": True,
                            "merge_resolution": "merged"
                        },
                        "$unset": {"merge_conflict": "", "merge_status": "", "canonical_conflict": ""}
                    }
                )
                logger.info(f"Merged records: {conflict.merge_key}")
                self.resolved_count += 1
                return True

            elif resolution == MergeResolution.MANUAL:
                # Manual field-by-field resolution
                merged = self._manual_field_resolution(conflict)
                if merged:
                    collection.update_one(
                        {"_id": conflict.conflict_id},
                        {
                            "$set": {
                                **merged,
                                "merge_resolved": True,
                                "merge_resolution": "manual"
                            },
                            "$unset": {"merge_conflict": "", "merge_status": "", "canonical_conflict": ""}
                        }
                    )
                    logger.info(f"Manually resolved: {conflict.merge_key}")
                    self.resolved_count += 1
                    return True

            return False

        except Exception as e:
            logger.error(f"Error applying resolution: {e}")
            return False

    def _merge_records(
        self,
        left: Dict[str, Any],
        right: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Merge two records, preferring non-null values.

        Args:
            left: Left record
            right: Right record

        Returns:
            Merged record
        """
        merged = {}

        # Get all keys
        all_keys = set(left.keys()) | set(right.keys())

        for key in all_keys:
            left_val = left.get(key)
            right_val = right.get(key)

            # Skip internal fields
            if key in {"_id", "merge_conflict", "merge_status", "canonical_conflict"}:
                continue

            # Prefer non-null, non-empty values
            if left_val and right_val:
                # Both have values - prefer left (existing)
                merged[key] = left_val
            elif left_val:
                merged[key] = left_val
            elif right_val:
                merged[key] = right_val

        return merged

    def _manual_field_resolution(self, conflict: MergeConflict) -> Optional[Dict[str, Any]]:
        """
        Prompt user to resolve each conflicting field manually.

        Args:
            conflict: MergeConflict to resolve

        Returns:
            Resolved record or None if cancelled
        """
        merged = conflict.left_record.copy()

        self.console.print("\n[bold cyan]Manual Field Resolution[/bold cyan]\n")

        for field in conflict.conflicting_fields:
            left_val = conflict.left_record.get(field)
            right_val = conflict.right_record.get(field)

            self.console.print(f"\n[yellow]Field:[/yellow] {field}")
            self.console.print(f"  [1] Left:  {self._format_value(left_val)}")
            self.console.print(f"  [2] Right: {self._format_value(right_val)}")
            self.console.print(f"  [3] Skip this field")

            choice = Prompt.ask(
                "Choose value",
                choices=["1", "2", "3"],
                default="1"
            )

            if choice == "1":
                merged[field] = left_val
            elif choice == "2":
                merged[field] = right_val
            # choice == "3" keeps the existing value

        return merged

    def resolve_all_conflicts(
        self,
        collection_name: str = "articles",
        limit: Optional[int] = None,
        auto_resolve: bool = False
    ) -> Dict[str, int]:
        """
        Interactive resolution of all merge conflicts.

        Args:
            collection_name: MongoDB collection to check
            limit: Maximum number of conflicts to process
            auto_resolve: If True, automatically merge without prompts

        Returns:
            Summary dict with resolution counts
        """
        # Find conflicts
        self.console.print("[bold]Finding merge conflicts...[/bold]")
        conflicts = self.find_conflicts(collection_name, limit)

        if not conflicts:
            self.console.print("[green]✓ No merge conflicts found![/green]")
            return {
                "total": 0,
                "resolved": 0,
                "skipped": 0
            }

        self.console.print(f"\n[yellow]Found {len(conflicts)} conflicts to resolve[/yellow]\n")

        if not auto_resolve:
            if not Confirm.ask("Continue with conflict resolution?"):
                return {
                    "total": len(conflicts),
                    "resolved": 0,
                    "skipped": len(conflicts)
                }

        # Process each conflict
        for i, conflict in enumerate(conflicts):
            if auto_resolve:
                # Auto-resolve with merge strategy
                resolution = MergeResolution.MERGE_ANYWAY
                logger.info(f"Auto-resolving conflict {i+1}/{len(conflicts)}")
            else:
                # Interactive resolution
                self.display_conflict(conflict, i, len(conflicts))
                resolution = self.prompt_resolution(conflict)

            # Apply resolution
            success = self.apply_resolution(conflict, resolution, collection_name)

            if not success:
                self.console.print(f"[red]✗ Failed to resolve conflict[/red]")

        # Summary
        summary = {
            "total": len(conflicts),
            "resolved": self.resolved_count,
            "skipped": self.skipped_count
        }

        self._display_summary(summary)

        return summary

    def _display_summary(self, summary: Dict[str, int]):
        """Display resolution summary."""
        self.console.print("\n" + "=" * 60)
        self.console.print("[bold cyan]Resolution Summary[/bold cyan]")
        self.console.print("=" * 60)
        self.console.print(f"Total conflicts: {summary['total']}")
        self.console.print(f"[green]Resolved: {summary['resolved']}[/green]")
        self.console.print(f"[yellow]Skipped: {summary['skipped']}[/yellow]")
        self.console.print("=" * 60 + "\n")


def resolve_conflicts_cli(
    collection: str = "articles",
    limit: Optional[int] = None,
    auto: bool = False
):
    """
    CLI entry point for conflict resolution.

    Args:
        collection: MongoDB collection name
        limit: Max conflicts to process
        auto: Auto-resolve without prompts
    """
    resolver = MergeConflictResolver()
    result = resolver.resolve_all_conflicts(
        collection_name=collection,
        limit=limit,
        auto_resolve=auto
    )

    return result
