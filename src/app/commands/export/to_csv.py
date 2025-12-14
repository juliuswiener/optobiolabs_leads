"""
Export any MongoDB collection to a flattened CSV with filters.
"""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Set

import typer

from app.helpers.ui_helpers import ui_command_header, ui_info, ui_ok, ui_err
from shared.logging_setup import setup_logging
from infrastructure.database.mongodb_client import get_db


def _flatten(value: Any, *, list_sep: str = "; ", json_dump_lists: bool = False) -> Any:
    """Flatten values for CSV: join lists; json-dump dicts; stringify ObjectId/datetime."""
    # Basic primitives
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    # Datetime and other non-serializable: stringify
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:
            return str(value)
    # Dicts → JSON string
    if isinstance(value, dict):
        try:
            return json.dumps(
                value, ensure_ascii=False, separators=(",", ":"), default=str
            )
        except Exception:
            return str(value)
    # Lists → join or JSON
    if isinstance(value, list):
        if json_dump_lists:
            try:
                return json.dumps(
                    value, ensure_ascii=False, separators=(",", ":"), default=str
                )
            except Exception:
                return list_sep.join(
                    [
                        str(
                            _flatten(
                                v, list_sep=list_sep, json_dump_lists=json_dump_lists
                            )
                        )
                        for v in value
                    ]
                )
        else:
            return list_sep.join(
                [
                    str(_flatten(v, list_sep=list_sep, json_dump_lists=json_dump_lists))
                    for v in value
                ]
            )
    # ObjectId and other classes
    try:
        return str(value)
    except Exception:
        return repr(value)


def _flatten_doc(
    doc: Dict[str, Any],
    *,
    list_sep: str = "; ",
    json_dump_lists: bool = False,
    prefix: str = "",
    out: Optional[Dict[str, Any]] = None,
    array_policy: str = "join",  # join|json|indexed
) -> Dict[str, Any]:
    """Recursively flattens nested structures to dot notation.

    array_policy:
      - join: join list elements into a delimited string
      - json: dump lists as compact JSON
      - indexed: expand lists into multiple fields: key.0, key.1, ... (items flattened recursively)
    """
    if out is None:
        out = {}
    for k, v in doc.items():
        key = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict):
            _flatten_doc(
                v,
                list_sep=list_sep,
                json_dump_lists=json_dump_lists,
                prefix=key,
                out=out,
                array_policy=array_policy,
            )
        elif isinstance(v, list) and array_policy == "indexed":
            for idx, item in enumerate(v):
                subkey = f"{key}.{idx}"
                if isinstance(item, dict):
                    _flatten_doc(
                        item,
                        list_sep=list_sep,
                        json_dump_lists=json_dump_lists,
                        prefix=subkey,
                        out=out,
                        array_policy=array_policy,
                    )
                else:
                    out[subkey] = _flatten(
                        item, list_sep=list_sep, json_dump_lists=json_dump_lists
                    )
        else:
            if isinstance(v, list):
                if json_dump_lists or array_policy == "json":
                    try:
                        out[key] = json.dumps(
                            v, ensure_ascii=False, separators=(",", ":"), default=str
                        )
                    except Exception:
                        out[key] = _flatten(v, list_sep=list_sep, json_dump_lists=True)
                else:  # join
                    out[key] = _flatten(v, list_sep=list_sep, json_dump_lists=False)
            else:
                out[key] = _flatten(
                    v, list_sep=list_sep, json_dump_lists=json_dump_lists
                )
    return out


def _infer_fieldnames(
    docs: Iterable[Dict[str, Any]],
    *,
    sample_size: int = 1000,
    list_sep: str = "; ",
    json_dump_lists: bool = False,
    array_policy: str = "join",
) -> List[str]:
    seen: Set[str] = set()
    count = 0
    for d in docs:
        flat = _flatten_doc(
            d,
            list_sep=list_sep,
            json_dump_lists=json_dump_lists,
            array_policy=array_policy,
        )
        seen.update(flat.keys())
        count += 1
        if sample_size and count >= sample_size:
            break
    # Keep a stable order: sort by name, but prefer _id first if present
    ordered = sorted(seen)
    if "_id" in seen:
        ordered.remove("_id")
        ordered = ["_id"] + ordered
    return ordered


def export_collection_to_csv(
    collection: str = typer.Option(
        ..., "--collection", "-c", help="MongoDB collection name"
    ),
    query: str = typer.Option(
        "{}", "--query", "-q", help="JSON filter for selecting documents"
    ),
    fields: Optional[str] = typer.Option(
        None, "--fields", "-f", help="Comma-separated list of fields to include"
    ),
    limit: int = typer.Option(
        0, "--limit", "-l", help="Max documents to export (0 = all)"
    ),
    skip: int = typer.Option(0, "--skip", help="Skip N documents before exporting"),
    output: str = typer.Option(
        "", "--output", "-o", help="Output CSV file path (default auto)"
    ),
    db_name: str = typer.Option(
        "", "--db-name", help="Override MongoDB database name (env MONGO_DB_NAME)"
    ),
    list_sep: str = typer.Option(
        "; ", "--list-sep", help="Separator used when joining list values"
    ),
    json_lists: bool = typer.Option(
        False,
        "--json-lists",
        help="Export lists as compact JSON instead of joined strings (ignored if --array-policy=indexed)",
    ),
    array_policy: str = typer.Option(
        "join", "--array-policy", help="List flatten policy: join|json|indexed"
    ),
    sample_size: int = typer.Option(
        1000,
        "--sample-size",
        help="Docs to sample for inferring fields when --fields not provided",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose logging"),
) -> None:
    """Export documents from a MongoDB collection to a flattened CSV file."""
    ui_command_header("Export Collection", "Flattened CSV export with filters")
    ui_info(f"Collection: {collection}")

    if db_name:
        os.environ["MONGO_DB_NAME"] = db_name
    if verbose:
        setup_logging(structured=False)

    # Parse query JSON
    try:
        q: Dict[str, Any] = json.loads(query) if isinstance(query, str) else dict(query)
        if not isinstance(q, dict):
            raise ValueError("Query must be a JSON object")
    except Exception as e:
        ui_err(f"Invalid --query JSON: {e}")
        raise typer.Exit(1)

    # Prepare output path
    if not output:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output = f"export_{collection}_{ts}.csv"

    db = get_db()
    coll = db[collection]

    # Build cursor (apply skip/limit later if fields inference is needed)
    try:
        base_cursor = coll.find(q)
    except Exception as e:
        ui_err(f"Query error: {e}")
        raise typer.Exit(1)

    # Determine fieldnames
    if fields:
        fieldnames = [f.strip() for f in fields.split(",") if f.strip()]
    else:
        # Infer from a sample of documents
        try:
            sample_docs = list(base_cursor.clone().limit(sample_size))  # type: ignore[attr-defined]
        except Exception:
            # Some cursor implementations may not support clone(); fallback to requery
            sample_docs = list(coll.find(q).limit(sample_size))
        fieldnames = _infer_fieldnames(
            sample_docs,
            sample_size=sample_size,
            list_sep=list_sep,
            json_dump_lists=json_lists,
            array_policy=array_policy,
        )

    # Apply skip/limit for main export
    cursor = coll.find(q).skip(skip)
    if limit:
        cursor = cursor.limit(limit)

    # Write CSV
    exported = 0
    with open(output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for doc in cursor:
            flat = _flatten_doc(
                doc,
                list_sep=list_sep,
                json_dump_lists=json_lists,
                array_policy=array_policy,
            )
            row = {k: flat.get(k, "") for k in fieldnames}
            writer.writerow(row)
            exported += 1

    ui_ok(f"✅ Exported {exported} documents to {output}")
