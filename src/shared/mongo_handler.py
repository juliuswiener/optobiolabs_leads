import os
from typing import Any, Optional, Dict, List

# Optional imports for test environments without pymongo
try:  # pragma: no cover - import guard
    from bson import ObjectId  # type: ignore
    from bson.errors import InvalidId
except Exception:  # pragma: no cover - minimal fallback

    class ObjectId(str):  # type: ignore
        def __new__(cls, value: Any = ""):
            return str.__new__(cls, str(value))

    class InvalidId(ValueError):
        pass


try:  # pragma: no cover - import guard
    from pymongo import MongoClient  # type: ignore
    from pymongo.errors import PyMongoError  # type: ignore
    from pymongo.operations import UpdateOne  # type: ignore
except Exception:  # pragma: no cover - minimal fallbacks for tests
    MongoClient = object  # type: ignore

    class PyMongoError(Exception):  # type: ignore
        pass

    class UpdateOne:  # type: ignore
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.args = args
            self.kwargs = kwargs


from datetime import datetime

# Import the new configuration system

# Try to import legacy config (as used by tests) for constants; fall back to local values if unavailable.
try:
    from src.shared import config as legacy_config  # type: ignore
except Exception:  # pragma: no cover - fallback for alternate import path
    try:
        from shared import config as legacy_config  # type: ignore
    except Exception:  # pragma: no cover
        legacy_config = None

# Import DI container
# from shared.di_container import container  # Removed to avoid circular imports

# Initialize config once
# config_manager = ConfigManager()  # Removed old config manager

# Import underlying implementation module, but provide wrappers to allow monkeypatching
from infrastructure.database import mongodb_client as _mc

# Global database override for testing
_test_db_override: Optional[str] = None

# Collection constants
MONGO_CANDIDATES_COLLECTION = "candidate_urls"
MONGO_LEADS_COLLECTION = "leads"
MONGO_ARTICLES_COLLECTION = "articles"
MONGO_AUTHORS_COLLECTION = "researchers"  # For backwards compatibility with scrapers
MONGO_RESEARCHERS_COLLECTION = "researchers"
MONGO_ORGANIZATIONS_COLLECTION = "organizations"
MONGO_LLM_USAGE_COLLECTION = "llm_usage"


def get_mongo_client() -> Any:
    """Return a Mongo client (wrappable in tests)."""
    return _mc.get_mongo_client()


def get_db() -> Any:
    """Return the database using this module's get_mongo_client (supports monkeypatch)."""
    client = get_mongo_client()
    db_name = os.getenv("MONGO_DB_NAME", "optoleads")
    return client[db_name]


def close_mongo_client() -> None:
    _mc.close_mongo_client()


def init_db() -> None:
    _mc.init_db()


def get_leads_collection() -> Any:
    """
    Get the leads collection from MongoDB.

    Returns:
        MongoDB collection instance for leads
    """
    db = get_db()
    if _test_db_override:
        db = db[_test_db_override]
    return db["researchers"]


def set_db_override(db_name: str) -> None:
    """
    Set a database override for testing purposes.

    Args:
        db_name: Name of the database to use for testing
    """
    global _test_db_override
    _test_db_override = db_name


def get_collection(collection_name: str) -> Any:
    """
    Get a collection from MongoDB.

    Args:
        collection_name: Name of the collection to retrieve

    Returns:
        MongoDB collection instance
    """
    db = get_db()
    if _test_db_override:
        db = db[_test_db_override]
    return db[collection_name]


def get_llm_usage_collection() -> Any:
    """Return the collection used to store LLM usage/cost events."""
    return get_collection(MONGO_LLM_USAGE_COLLECTION)


def record_llm_usage(
    *,
    provider: str,
    model: str,
    usage: Dict[str, Any],
    response_id: Optional[str] = None,
    source: str = "completions",
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """Persist a single LLM usage event for auditing and reporting.

    The `usage` dict may include: cost, prompt_tokens, completion_tokens,
    reasoning_tokens, cached_tokens, cost_details, etc.
    """
    try:
        coll = get_llm_usage_collection()
        doc: Dict[str, Any] = {
            "provider": provider,
            "model": model,
            "timestamp": datetime.utcnow(),
            "source": source,
            "response_id": response_id,
            "usage": dict(usage),
        }
        # Flatten common fields for easier aggregation
        for k in (
            "cost",
            "prompt_tokens",
            "completion_tokens",
            "reasoning_tokens",
            "cached_tokens",
        ):
            if usage.get(k) is not None:
                doc[k] = usage.get(k)
        if extra:
            doc["extra"] = dict(extra)
        if hasattr(coll, "insert_one"):
            coll.insert_one(doc)
        else:
            # Fallback for fake collections in tests
            docs = getattr(coll, "docs", None)
            if isinstance(docs, list):
                docs.append(doc)
    except Exception:
        # Best-effort persistence
        pass


def get_leads_by_filter(
    filter_query: Dict[str, Any], limit: Optional[int] = None
) -> List[Dict[str, Any]]:
    """
    Get leads from the database that match a filter query.

    Args:
        filter_query: MongoDB filter query
        limit: Optional maximum number of documents to return

    Returns:
        List of lead documents matching the filter
    """
    collection = get_leads_collection()
    cursor = collection.find(filter_query)
    if limit is not None:
        cursor = cursor.limit(limit)
    return list(cursor)


def get_organizations_collection() -> Any:
    db = get_db()
    if _test_db_override:
        db = db[_test_db_override]
    return db[MONGO_ORGANIZATIONS_COLLECTION]


def get_organizations_by_filter(filter_query: Dict[str, Any]) -> List[Dict[str, Any]]:
    collection = get_organizations_collection()
    return list(collection.find(filter_query))


def store_organization(org_data: Dict[str, Any]) -> Optional[str]:
    collection = get_organizations_collection()
    if "_id" in org_data:
        collection.replace_one({"_id": org_data["_id"]}, org_data, upsert=True)
        return str(org_data["_id"])
    else:
        # Upsert by canonical name if available, else name
        key = org_data.get("canonical_name") or org_data.get("name")
        if key:
            collection.update_one(
                {"canonical_name": key}, {"$set": org_data}, upsert=True
            )
            return key  # Return a stable identifier for tests
        collection.insert_one(org_data)
        return str(org_data.get("_id")) if org_data.get("_id") else None


def store_lead(lead_data: Dict[str, Any]) -> None:
    """
    Store a lead document in the leads collection.

    Args:
        lead_data: Dictionary containing lead data to store
    """
    collection = get_leads_collection()
    # Insert or update the lead document using update_one for test fakes
    try:
        if hasattr(collection, "insert_one"):
            collection.insert_one(lead_data)
        else:
            # Fallback to update_one upsert if available
            collection.update_one(
                {"_id": lead_data.get("_id")}, {"$set": lead_data}, upsert=True
            )
    except AttributeError:
        # Last resort: append to in-memory list if present
        docs = getattr(collection, "docs", None)
        if isinstance(docs, list):
            docs.append(dict(lead_data))


def store_discovered_profile_candidates(
    links: List[Dict[str, Any]], parent_candidate_id: Optional[str] = None
) -> None:
    """
    Store discovered profile candidates in the database.

    Args:
        links: List of candidate link dictionaries
        parent_candidate_id: Optional parent candidate ID
    """
    collection = get_collection(MONGO_CANDIDATES_COLLECTION)

    # Prepare bulk upserts for efficiency and FakeCollection compatibility
    operations: List[Any] = []
    for link in links:
        # Skip invalid entries (no URL)
        if "url" not in link or not link["url"]:
            continue

        # Create candidate document
        now = datetime.utcnow()
        candidate_doc = {
            "url": link["url"],
            "link_text": link.get("text", ""),
            "link_context": link.get("context", ""),
            "confidence_score": link.get("confidence_score", 0.0),
            "reasoning": link.get("reasoning", ""),
            "status": "pending_extraction",
            "discovered_at": now,
            "last_processed_at": now,
            "profile_verification": {"verified_at": now},
        }

        # Add parent ID if provided
        if parent_candidate_id:
            candidate_doc["parent_candidate_id"] = parent_candidate_id

        if "url" in candidate_doc:
            try:
                # Prefer bulk_write with UpdateOne if available
                operations.append(
                    UpdateOne(
                        {"url": candidate_doc["url"]},
                        {"$setOnInsert": candidate_doc},
                        upsert=True,
                    )
                )
            except Exception:
                # Fallback to insert_one
                if hasattr(collection, "insert_one"):
                    collection.insert_one(candidate_doc)
                else:
                    docs = getattr(collection, "docs", None)
                    if isinstance(docs, list) and not any(
                        d.get("url") == candidate_doc["url"] for d in docs
                    ):
                        docs.append(dict(candidate_doc))

    # Execute bulk write if any operations prepared
    if operations and hasattr(collection, "bulk_write"):
        collection.bulk_write(operations)


def get_candidate_urls_to_extract(limit: int = 10) -> List[Dict[str, Any]]:
    """Return up to `limit` candidate URL docs with pending status."""
    collection = get_collection(MONGO_CANDIDATES_COLLECTION)
    try:
        pending = list(collection.find({"status": "pending_extraction"}))
    except Exception:
        # Fallback for very simple fakes
        pending = getattr(collection, "docs", [])
        pending = [d for d in pending if d.get("status") == "pending_extraction"]
    return pending[: max(0, int(limit))]


# ---- Discovery helpers used by researcher discovery scraper ----


def update_lead_with_candidate_urls(lead_id: Any, urls: List[str]) -> None:
    """Set candidate_urls and candidates_last_searched_at on a lead."""
    coll = get_leads_collection()
    try:
        coll.update_one(
            {"_id": lead_id},
            {
                "$set": {
                    "candidate_urls": list(dict.fromkeys([u for u in urls if u])),
                    "candidates_last_searched_at": datetime.utcnow(),
                }
            },
        )
    except Exception:
        pass


def update_lead_discovery_failed(lead_id: Any, provider: str) -> None:
    """Mark lead discovery as failed/none found."""
    coll = get_leads_collection()
    try:
        coll.update_one(
            {"_id": lead_id},
            {
                "$set": {
                    "status": "discovery_no_lab_url_confirmed",
                    "discovery_provider": provider,
                    "updated_at": datetime.utcnow(),
                }
            },
        )
    except Exception:
        pass


def update_lead_with_lab_url(
    lead_id: Any,
    candidate_data: Dict[str, Any],
    provider: str,
    *,
    discovery_score: Optional[int] = None,
    matched_criteria: Optional[List[str]] = None,
    website_type: Optional[str] = None,
) -> None:
    """Persist selected lab URL and discovery metadata on the lead."""
    coll = get_leads_collection()
    url = candidate_data.get("url")
    sets: Dict[str, Any] = {
        "lab_url": url,
        "lab_url_title": candidate_data.get("page_title", ""),
        "lab_url_snippet": candidate_data.get("search_snippet", ""),
        "discovery_provider": provider,
        "status": "discovery_lab_url_found",
        "updated_at": datetime.utcnow(),
    }
    # Discovery details (nested)
    details: Dict[str, Any] = {}
    if discovery_score is not None:
        details["score"] = int(discovery_score)
    if matched_criteria is not None:
        details["matched_criteria"] = list(matched_criteria)
    if website_type:
        details["website_type"] = website_type
    if details:
        sets.setdefault("discovery", {}).update(details)

    try:
        coll.update_one({"_id": lead_id}, {"$set": sets})

        # Create same_lab relationships with other leads sharing this lab URL
        try:
            from shared.relationship_handler import find_same_lab_relationships
            if url:
                find_same_lab_relationships(lead_id, url)
        except Exception as e:
            # Don't fail the update if relationship creation fails
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(f"Failed to create same_lab relationships for lead {lead_id}: {e}")
    except Exception:
        pass


def store_processed_urls(results: List[Dict[str, Any]]) -> None:
    """Store processed URL evaluations in a separate collection for audit/debug.

    Upserts by URL; attaches last_processed_at.
    """
    try:
        coll = get_collection("processed_urls")
        ops: List[Any] = []
        now = datetime.utcnow()
        for r in results:
            url = r.get("url") or r.get("link")
            if not url:
                continue
            doc = dict(r)
            doc["last_processed_at"] = now
            try:
                ops.append(UpdateOne({"url": url}, {"$set": doc}, upsert=True))
            except Exception:
                # fallback insert
                if hasattr(coll, "insert_one"):
                    coll.insert_one(doc)
        if ops and hasattr(coll, "bulk_write"):
            coll.bulk_write(ops)
    except Exception:
        # Best-effort; ignore storage errors
        pass


def filter_out_processed_urls(urls: List[str]) -> List[str]:
    """
    Filter out URLs that have already been processed.

    Args:
        urls: List of URLs to check

    Returns:
        List of URLs that have NOT been processed yet
    """
    if not urls:
        return []

    try:
        coll = get_collection("processed_urls")
        # Query for URLs that exist in the processed_urls collection
        processed = coll.find({"url": {"$in": urls}}, {"url": 1})
        processed_urls_set = {doc.get("url") for doc in processed if doc.get("url")}

        # Return only URLs that are NOT in the processed set
        return [url for url in urls if url not in processed_urls_set]
    except Exception:
        # If there's an error, return all URLs (fail-safe)
        return urls


# (No-op) re-exports are unnecessary; wrapper functions above are patchable in tests


def persist_linkedin_selection(
    lead_id: Any,
    *,
    candidates: List[Dict[str, Any]],
    best_url: Optional[str],
    search_provider: str,
    best_score: Optional[int] = None,
    min_accept_score: Optional[int] = None,
) -> None:
    """Persist LinkedIn selection evaluation for auditability.

    Stores under `linkedin_selection` nested document:
      - candidates: list of evaluated candidates with local 0–100 score and fields
      - best_url: chosen best URL (may be None)
      - search_provider: which web search provider produced the candidates
      - best_score: best 0–100 score among candidates
      - min_accept_score: threshold used to accept a match
      - evaluated_at: timestamp
    """
    coll = get_leads_collection()
    try:
        coll.update_one(
            {"_id": lead_id},
            {
                "$set": {
                    "linkedin_selection": {
                        "candidates": candidates,
                        "best_url": best_url,
                        "search_provider": search_provider,
                        "best_score": best_score,
                        "min_accept_score": min_accept_score,
                        "evaluated_at": datetime.utcnow(),
                    }
                }
            },
        )
    except Exception:
        # Non-fatal
        pass
