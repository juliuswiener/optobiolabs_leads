import asyncio
import logging
from typing import Any, Dict

from shared import mongo_handler
from services.namsor.namsor_client import NamSorClient

logger = logging.getLogger(__name__)


async def enrich_leads_with_namsor_async(
    limit: int = 500,
    concurrency: int = 5,
    only_missing: bool = True,
    batch_size: int = 100,
    filter_non_person: bool = True,
) -> Dict[str, Any]:
    """
    Enrich leads with NamSor: split names, classify type, and infer gender.

    Notes/behavioral changes:
    - Requires NAMSOR_API_KEY. If missing, raises a RuntimeError so the CLI reports failure.
    - "processed" now reflects the number of eligible IDs actually attempted (e.g.,
      those classified as person when filter_non_person=True), not the total scanned.
    - Adds auxiliary counts to aid debugging.
    """
    coll = mongo_handler.get_leads_collection()
    query: Dict[str, Any] = {}
    if only_missing:
        query["$or"] = [
            {"clean.name.first": {"$exists": False}},
            {"demographics.gender": {"$exists": False}},
        ]

    client = NamSorClient()
    # Fail fast if no API key so users don't get a misleading "processed" count
    if not client.api_key:
        raise RuntimeError("NAMSOR_API_KEY is not set. See docs/namsor.md for setup.")

    cursor = coll.find(query).limit(limit)

    sem = asyncio.Semaphore(max(1, int(concurrency)))
    scanned = 0  # total docs examined
    processed = 0  # eligible docs we actually attempted to enrich
    updated = 0

    async def _process_batch(batch_docs: list[Dict[str, Any]]):
        nonlocal scanned, processed, updated
        async with sem:
            # Build input maps
            id_to_doc = {str(d["_id"]): d for d in batch_docs}
            id_to_name = {
                str(d["_id"]): (
                    d.get("name")
                    or (d.get("clean", {}).get("name", {}).get("canonical"))
                    or ""
                ).strip()
                for d in batch_docs
            }

            # Prepare slightly normalized full-name for API: if "Last, First ..." then flip
            def _flip_comma_name(nm: str) -> str:
                if "," in nm:
                    left, right = nm.split(",", 1)
                    left, right = left.strip(), right.strip()
                    if right:
                        return f"{right} {left}".strip()
                return nm

            id_to_api_name = {k: _flip_comma_name(v) for k, v in id_to_name.items()}
            scanned += len(id_to_doc)
            # Classify person vs non-person
            name_type_res = await client.name_type_batch(id_to_api_name)
            allowed_ids = set(id_to_doc.keys())
            if filter_non_person:
                allowed_ids = {
                    _id
                    for _id, res in name_type_res.items()
                    if (res or {}).get("nameType") in ("real", "person")
                }
                # Fallback: if classification returned nothing (API trouble), process non-empty names
                if not allowed_ids and name_type_res == {}:
                    logger.warning(
                        "NamSor nameTypeBatch returned no results; processing records with non-empty names."
                    )
                    allowed_ids = {
                        _id
                        for _id, nm in id_to_api_name.items()
                        if isinstance(nm, str) and nm.strip()
                    }

            # Split names in batch (only allowed ids)
            split_res = await client.split_batch(
                {k: v for k, v in id_to_api_name.items() if k in allowed_ids}
            )

            # Fallback: single-call split for IDs missing results
            missing_split_ids = [
                _id
                for _id in allowed_ids
                if _id not in split_res
                or not (
                    (split_res.get(_id) or {}).get("firstName")
                    or (split_res.get(_id) or {}).get("lastName")
                )
            ]
            if missing_split_ids:
                # Cap fallback volume to avoid hammering API; process up to 1000 per batch
                max_fallback = min(len(missing_split_ids), 1000)
                for _id in missing_split_ids[:max_fallback]:
                    try:
                        first, last, script = await client.split_name(
                            id_to_api_name.get(_id, "")
                        )
                        if first or last:
                            split_res[_id] = {
                                "firstName": first,
                                "lastName": last,
                                "script": script,
                            }
                    except Exception:
                        pass
            # Prepare gender batch for those with first+last
            gender_input = {}
            for _id, parts in split_res.items():
                first_name = (parts or {}).get("firstName")
                last_name = (parts or {}).get("lastName")
                if first_name and last_name:
                    gender_input[_id] = (first_name, last_name)

            gender_res = await client.gender_batch(gender_input)

            # For remaining docs (no split or no first/last), use full-name batch
            full_gender_input = {
                _id: id_to_api_name[_id]
                for _id in allowed_ids
                if _id not in gender_res and id_to_name.get(_id)
            }
            gender_full_res = await client.gender_full_batch(full_gender_input)

            def _persist_updates():
                nonlocal updated, processed
                # Count as processed only if eligible for enrichment (allowed_ids)
                for _id in allowed_ids:
                    doc = id_to_doc[_id]
                    processed += 1
                    parts = split_res.get(_id) or {}
                    g = gender_res.get(_id) or gender_full_res.get(_id) or {}
                    ntr = name_type_res.get(_id) or {}
                    set_fields: Dict[str, Any] = {}
                    # Split results
                    if parts.get("firstName") or parts.get("lastName"):
                        set_fields["clean.name.first"] = parts.get("firstName") or ""
                        set_fields["clean.name.last"] = parts.get("lastName") or ""
                    else:
                        # Last-resort heuristic: flip on comma pattern in original name
                        nm = id_to_name.get(_id) or ""
                        if "," in nm:
                            left, right = nm.split(",", 1)
                            left, right = left.strip(), right.strip()
                            if right:
                                set_fields["clean.name.first"] = right
                                set_fields["clean.name.last"] = left
                    if parts.get("script"):
                        set_fields["clean.name.script"] = parts.get("script")
                    # Gender results
                    if g.get("likely_gender"):
                        set_fields["demographics.gender"] = g.get("likely_gender")
                    if g.get("score") is not None:
                        set_fields["demographics.gender_score"] = g.get("score")
                    if g.get("probability") is not None:
                        set_fields["demographics.gender_probability"] = g.get(
                            "probability"
                        )
                    # Name type classification (store even if not person)
                    if ntr.get("nameType"):
                        set_fields["demographics.name_type"] = ntr.get("nameType")
                        if ntr.get("score") is not None:
                            set_fields["demographics.name_type_score"] = ntr.get(
                                "score"
                            )
                    if set_fields:
                        coll.update_one({"_id": doc["_id"]}, {"$set": set_fields})
                        updated += 1

            await asyncio.to_thread(_persist_updates)

    # Create batches
    batch: list[Dict[str, Any]] = []
    tasks: list[asyncio.Task] = []
    for d in cursor:
        batch.append(d)
        if len(batch) >= max(1, int(batch_size)):
            tasks.append(asyncio.create_task(_process_batch(batch)))
            batch = []
    if batch:
        tasks.append(asyncio.create_task(_process_batch(batch)))

    for c in asyncio.as_completed(tasks):
        await c
    await client.close()
    return {
        "scanned": scanned,
        "processed": processed,
        "updated": updated,
        "skipped_non_person_or_empty": max(0, scanned - processed),
    }
