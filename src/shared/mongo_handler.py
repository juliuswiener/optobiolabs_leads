import logging
import time  # Import time module
from typing import Any, Dict, List, Optional

from bson import ObjectId
from pymongo import MongoClient, UpdateOne
from pymongo import errors as pymongo_errors

from .config import config  # Uses config instance directly
from .pydantic_models import Lead  # Added for Phase 2
from .pydantic_models import Organization  # Added for Phase 2
from .pydantic_models import ProxyCurlCompanyData  # Added for Phase 2
from .pydantic_models import ProxyCurlPersonData  # Added for Phase 2
from .pydantic_models import ResearchArticle  # Added for Phase 2
from .pydantic_models import PersonnelExtractionResult

logger = logging.getLogger(__name__)
_mongo_client: Optional[MongoClient] = None


def _safe_object_id(value: Any) -> Optional[ObjectId]:
    """Safely convert a value to ObjectId, returning None if invalid."""
    if not value:
        return None
    try:
        if isinstance(value, ObjectId):
            return value
        elif isinstance(value, str):
            return ObjectId(value)
        else:
            logger.warning(f"Cannot convert {type(value)} to ObjectId: {value}")
            return None
    except Exception as e:
        logger.error(f"Invalid ObjectId conversion for value '{value}': {e}")
        return None


def get_mongo_client() -> MongoClient:
    global _mongo_client
    if _mongo_client is None:
        try:
            _mongo_client = MongoClient(
                config.env.mongo_uri, serverSelectionTimeoutMS=5000
            )  # Added timeout
            _mongo_client.admin.command("ping")
            logger.info(
                f"Successfully connected to MongoDB: {config.env.mongo_uri.split('@')[-1] if '@' in config.env.mongo_uri else config.env.mongo_uri}."
            )  # Avoid logging full URI with creds
        except pymongo_errors.ConnectionFailure as e:
            logger.critical(f"Failed to connect to MongoDB: {e}")
            raise
    return _mongo_client


def get_db():
    client = get_mongo_client()
    return client[config.app.database.name]


# --- New Collection Access Functions (Phase 2) ---


def get_leads_collection():
    """Returns the MongoDB collection for Leads."""
    db = get_db()
    return db[config.app.database.collections["leads"]]


def get_organizations_collection():
    """Returns the MongoDB collection for Organizations."""
    db = get_db()
    return db[config.app.database.collections["organizations"]]


def get_research_articles_collection():
    """Returns the MongoDB collection for Research Articles."""
    db = get_db()
    return db[config.app.database.collections["research_articles"]]


# --- Existing Functions ---


def get_researchers_to_process(
    query_filter: Optional[Dict[str, Any]] = None, limit: int = 0
) -> List[Dict[str, Any]]:
    """
    Fetch researchers to process based on query filter and limit.

    Args:
        query_filter: MongoDB query filter for researcher selection
        limit: Maximum number of researchers to return (0 for no limit)

    Returns:
        List of researcher documents
    """
    db = get_db()
    if query_filter is None:
        query_filter = {
            "pipeline_status": {
                "$ne": config.app.pipeline_statuses.researcher.discovery_completed
            }
        }  # Example

    logger.debug(
        f"Fetching researchers with filter: {query_filter}, limit: {limit if limit > 0 else 'no limit'}"
    )

    cursor = db[
        config.app.database.collections.get("researchers_input", "researchers")
    ].find(query_filter)
    if limit > 0:
        cursor = cursor.limit(limit)

    return list(cursor)


def get_researchers_by_ids(researcher_ids: List[str]) -> List[Dict[str, Any]]:
    """
    Fetch researchers by their MongoDB ObjectIds.

    Args:
        researcher_ids: List of researcher ObjectId strings

    Returns:
        List of researcher documents
    """
    if not researcher_ids:
        return []

    db = get_db()
    object_ids = []

    for rid in researcher_ids:
        obj_id = _safe_object_id(rid)
        if obj_id:
            object_ids.append(obj_id)
        else:
            logger.warning(f"Invalid ObjectId skipped: {rid}")

    if not object_ids:
        logger.warning("No valid ObjectIds provided")
        return []

    query_filter = {"_id": {"$in": object_ids}}
    logger.debug(f"Fetching {len(object_ids)} researchers by ID")

    return list(
        db[
            config.app.database.collections.get("researchers_input", "researchers")
        ].find(query_filter)
    )


def get_researchers_by_status(status: str, limit: int = 100) -> List[Dict[str, Any]]:
    """
    Fetch researchers by their pipeline status.

    Args:
        status: Pipeline status to filter by
        limit: Maximum number of researchers to return

    Returns:
        List of researcher documents
    """
    db = get_db()
    query_filter = {"pipeline_status": status}
    logger.debug(f"Fetching researchers with status: {status}, limit: {limit}")

    return list(
        db[config.app.database.collections.get("researchers_input", "researchers")]
        .find(query_filter)
        .limit(limit)
    )


def get_all_researchers(limit: int = 0) -> List[Dict[str, Any]]:
    """
    Fetch all researchers regardless of status.

    Args:
        limit: Maximum number of researchers to return (0 for no limit)

    Returns:
        List of researcher documents
    """
    db = get_db()
    logger.debug(f"Fetching all researchers, limit: {limit}")

    cursor = db[
        config.app.database.collections.get("researchers_input", "researchers")
    ].find({})
    if limit > 0:
        cursor = cursor.limit(limit)

    return list(cursor)


def count_researchers_by_status() -> Dict[str, int]:
    """
    Count researchers grouped by their pipeline status.

    Returns:
        Dictionary with status as key and count as value
    """
    db = get_db()

    try:
        # Use aggregation to group by status and count
        pipeline = [{"$group": {"_id": "$pipeline_status", "count": {"$sum": 1}}}]

        result = list(
            db[
                config.app.database.collections.get("researchers_input", "researchers")
            ].aggregate(pipeline)
        )

        # Convert to dictionary and handle None status
        status_counts = {}
        for item in result:
            status = item["_id"] if item["_id"] is not None else "null"
            status_counts[status] = item["count"]

        logger.debug(f"Researcher status counts: {status_counts}")
        return status_counts

    except Exception as e:
        logger.error(f"Error counting researchers by status: {e}")
        return {}


def update_researcher_status(
    researcher_id: Any, new_status: str, details: Optional[Dict[str, Any]] = None
):
    if not researcher_id or not new_status:
        logger.error("Missing required parameters: researcher_id or new_status")
        return

    db = get_db()
    update_doc = {
        "$set": {"pipeline_status": new_status, "last_processed_at": time.time()}
    }
    if details:
        update_doc["$set"]["status_details"] = details
    try:
        result = db[
            config.app.database.collections.get("researchers_input", "researchers")
        ].update_one({"_id": researcher_id}, update_doc)
        logger.debug(
            f"Updated researcher {researcher_id} status to {new_status}: Matched {result.matched_count}, Modified {result.modified_count}"
        )
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error updating researcher {researcher_id} status: {e}")
    except Exception as e:
        logger.error(
            f"Unexpected error updating researcher {researcher_id} status: {e}"
        )


def store_candidate_urls(candidate_data_list: List[Dict[str, Any]]):
    """
    Stores candidate lab URLs. This operation should be idempotent.
    If a URL for a specific original researcher is already a candidate, avoid duplication.
    A unique compound index on (original_researcher_doc_id, url) in MongoDB can enforce this.
    Alternatively, check for existence before inserting if strict idempotency is needed without index.
    """
    if not candidate_data_list:
        return
    db = get_db()
    # For idempotency: Consider adding a unique index in MongoDB on
    # (original_researcher_doc_id, url) for the MONGO_CANDIDATES_COLLECTION
    # or perform checks here if needed. For simplicity, insert_many is used.
    # To make it more idempotent, one could iterate and upsert.
    operations = [
        UpdateOne(
            {
                "original_researcher_doc_id": cand.get("original_researcher_doc_id"),
                "url": cand.get("url"),
            },
            {"$setOnInsert": cand},  # Only inserts if it doesn't exist based on filter
            upsert=True,
        )
        for cand in candidate_data_list
    ]
    if not operations:
        return
    try:
        result = db[config.app.database.collections["candidate_urls"]].bulk_write(
            operations, ordered=False
        )
        logger.info(
            f"Upserted {result.upserted_count} new candidate URLs (modified {result.modified_count})."
        )
    except pymongo_errors.BulkWriteError as bwe:
        logger.error(f"MongoDB bulk write error storing candidate URLs: {bwe.details}")
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error storing candidate URLs: {e}")


def get_candidate_urls_to_extract(limit: int = 10) -> List[Dict[str, Any]]:
    db = get_db()
    return list(
        db[config.app.database.collections["candidate_urls"]]
        .find({"status": config.app.pipeline_statuses.candidate.pending_extraction})
        .limit(limit)
    )


def update_candidate_status(
    candidate_id: Any, new_status: str, details: Optional[Dict[str, Any]] = None
):
    if not candidate_id or not new_status:
        logger.error("Missing required parameters: candidate_id or new_status")
        return

    db = get_db()
    update_doc = {"$set": {"status": new_status, "last_processed_at": time.time()}}
    if details:
        update_doc["$set"]["status_details"] = details
    try:
        result = db[config.app.database.collections["candidate_urls"]].update_one(
            {"_id": candidate_id}, update_doc
        )
        logger.debug(
            f"Updated candidate {candidate_id} status to {new_status}: Matched {result.matched_count}, Modified {result.modified_count}"
        )
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error updating candidate {candidate_id} status: {e}")
    except Exception as e:
        logger.error(f"Unexpected error updating candidate {candidate_id} status: {e}")


def store_extracted_personnel_data(
    candidate_id: Any, lab_url: str, extraction_result: PersonnelExtractionResult
):
    """
    Stores extracted personnel data. Uses upsert for idempotency based on name and lab_url.
    """
    db = get_db()
    operations = []
    for person in extraction_result.personnel:
        person_doc = person.model_dump()
        person_doc["source_lab_url"] = lab_url
        person_doc["source_candidate_id"] = candidate_id
        person_doc["extracted_at"] = time.time()
        operations.append(
            UpdateOne(
                {"name": person.name, "source_lab_url": lab_url},
                {"$set": person_doc},
                upsert=True,
            )
        )
    if not operations:
        logger.info(
            f"No personnel data to store from {lab_url} for candidate {candidate_id}."
        )
        return

    try:
        result = db[config.app.database.collections["extracted_personnel"]].bulk_write(
            operations, ordered=False
        )
        logger.info(
            f"Stored/updated {result.upserted_count + result.modified_count} personnel records from {lab_url} (Candidate ID: {candidate_id})."
        )
    except pymongo_errors.BulkWriteError as bwe:
        logger.error(
            f"MongoDB bulk write error storing extracted personnel data for {lab_url}: {bwe.details}"
        )
    except pymongo_errors.PyMongoError as e:
        logger.error(
            f"MongoDB error storing extracted personnel data for {lab_url}: {e}"
        )


def store_discovered_profile_candidates(
    profile_links: List[Dict], parent_candidate_id: str
) -> None:
    """
    Store verified profile links as new candidate URLs.
    Includes deduplication check to prevent storing duplicate URLs.

    Args:
        profile_links: List of dicts containing verified profile link data
                       Each dict should have keys: url, text, context, and verification results
        parent_candidate_id: The ObjectId of the candidate that led to this discovery
    """
    if not profile_links:
        logger.debug("No profile links to store.")
        return

    db = get_db()
    operations = []

    for link in profile_links:
        # Extract required fields from the link data
        url = link.get("url")
        if not url:
            logger.warning("Skipping profile link without URL")
            continue

        # Create candidate document with required fields
        candidate_doc = {
            "url": url,
            "status": config.app.pipeline_statuses.candidate.pending_extraction,
            "discovery_source": "profile_link",
            "parent_candidate_id": _safe_object_id(parent_candidate_id),
            "profile_verification": {
                "confidence_score": link.get("confidence_score"),
                "reasoning": link.get("reasoning"),
                "verified_at": time.time(),
            },
            "link_text": link.get("text", ""),
            "link_context": link.get("context", ""),
            "discovered_at": time.time(),
            "last_processed_at": time.time(),
        }

        # Add upsert operation for deduplication based on URL
        operations.append(
            UpdateOne(
                {"url": url},  # Deduplication filter - prevent duplicate URLs
                {"$setOnInsert": candidate_doc},  # Only insert if URL doesn't exist
                upsert=True,
            )
        )

    if not operations:
        logger.warning("No valid profile links to store after validation.")
        return

    try:
        result = db[config.app.database.collections["candidate_urls"]].bulk_write(
            operations, ordered=False
        )
        logger.info(
            f"Stored {result.upserted_count} new profile candidates from parent candidate {parent_candidate_id} "
            f"(skipped {len(operations) - result.upserted_count} duplicates)."
        )
    except pymongo_errors.BulkWriteError as bwe:
        logger.error(
            f"MongoDB bulk write error storing profile candidates: {bwe.details}"
        )
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error storing profile candidates: {e}")


# --- New Data Access Functions (Phase 2) ---


def get_leads_by_filter(query_filter: dict, limit: int = 0) -> List[Dict]:
    """Fetches leads from the leads collection based on a filter."""
    try:
        collection = get_leads_collection()
        if limit > 0:
            return list(collection.find(query_filter).limit(limit))
        else:
            return list(collection.find(query_filter))
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error fetching leads by filter {query_filter}: {e}")
        return []


def get_organizations_by_filter(query_filter: dict, limit: int = 0) -> List[Dict]:
    """Fetches organizations from the organizations collection based on a filter."""
    try:
        collection = get_organizations_collection()
        if limit > 0:
            return list(collection.find(query_filter).limit(limit))
        else:
            return list(collection.find(query_filter))
    except pymongo_errors.PyMongoError as e:
        logger.error(
            f"MongoDB error fetching organizations by filter {query_filter}: {e}"
        )
        return []


def store_lead(lead_data: dict) -> Optional[str]:
    """Stores a single lead document in the leads collection."""
    try:
        collection = get_leads_collection()
        # Optional: Add validation using Pydantic model before insert
        # Lead(**lead_data)
        result = collection.insert_one(lead_data)
        logger.debug(f"Stored lead with ID: {result.inserted_id}")
        return str(result.inserted_id)
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error storing lead: {e}")
        return None
    except Exception as e:
        logger.error(f"Error validating or storing lead data: {e}")
        return None


def store_organization(org_data: dict) -> Optional[str]:
    """Stores a single organization document in the organizations collection."""
    try:
        collection = get_organizations_collection()
        # Optional: Add validation using Pydantic model before insert
        # Organization(**org_data)
        result = collection.insert_one(org_data)
        logger.debug(f"Stored organization with ID: {result.inserted_id}")
        return str(result.inserted_id)
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error storing organization: {e}")
        return None
    except Exception as e:
        logger.error(f"Error validating or storing organization data: {e}")
        return None


def update_lead_with_proxycurl_data(lead_id: str, proxycurl_data: dict):
    """Updates a lead document with ProxyCurl person data."""
    try:
        collection = get_leads_collection()
        # Optional: Validate proxycurl_data using Pydantic model
        # ProxyCurlPersonData(**proxycurl_data)
        update_doc = {
            "$set": {
                "proxycurl_person_data": proxycurl_data,
                "proxycurl_enriched_at": time.time(),
            }
        }
        object_id = _safe_object_id(lead_id)
        if not object_id:
            logger.error(f"Invalid lead_id for ProxyCurl update: {lead_id}")
            return
        result = collection.update_one({"_id": object_id}, update_doc)
        logger.debug(
            f"Updated lead {lead_id} with ProxyCurl data: Matched {result.matched_count}, Modified {result.modified_count}"
        )
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error updating lead {lead_id} with ProxyCurl data: {e}")
    except Exception as e:
        logger.error(
            f"Error validating or updating lead {lead_id} with ProxyCurl data: {e}"
        )


def update_organization_with_proxycurl_data(org_id: str, proxycurl_data: dict):
    """Updates an organization document with ProxyCurl company data."""
    try:
        collection = get_organizations_collection()
        # Optional: Validate proxycurl_data using Pydantic model
        # ProxyCurlCompanyData(**proxycurl_data)
        update_doc = {
            "$set": {
                "proxycurl_company_data": proxycurl_data,
                "proxycurl_enriched_at": time.time(),
            }
        }
        object_id = _safe_object_id(org_id)
        if not object_id:
            logger.error(f"Invalid org_id for ProxyCurl update: {org_id}")
            return
        result = collection.update_one({"_id": object_id}, update_doc)
        logger.debug(
            f"Updated organization {org_id} with ProxyCurl data: Matched {result.matched_count}, Modified {result.modified_count}"
        )
    except pymongo_errors.PyMongoError as e:
        logger.error(
            f"MongoDB error updating organization {org_id} with ProxyCurl data: {e}"
        )
    except Exception as e:
        logger.error(
            f"Error validating or updating organization {org_id} with ProxyCurl data: {e}"
        )


def get_leads_needing_enrichment(limit: int = 50) -> List[Dict]:
    """
    Finds leads with a LinkedIn URL but no ProxyCurl data.
    Assumes LinkedIn URL is stored in a field like 'linkedin_url'.
    """
    try:
        collection = get_leads_collection()
        query_filter = {
            "linkedin_url": {"$exists": True, "$ne": None, "$ne": ""},
            "proxycurl_person_data": {"$exists": False},
        }
        return list(collection.find(query_filter).limit(limit))
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error fetching leads needing enrichment: {e}")
        return []


def get_organizations_needing_enrichment(limit: int = 50) -> List[Dict]:
    """
    Finds organizations with a LinkedIn URL but no ProxyCurl data.
    Assumes LinkedIn URL is stored in a field like 'linkedin_url'.
    """
    try:
        collection = get_organizations_collection()
        query_filter = {
            "linkedin_url": {"$exists": True, "$ne": None, "$ne": ""},
            "proxycurl_company_data": {"$exists": False},
        }
        return list(collection.find(query_filter).limit(limit))
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error fetching organizations needing enrichment: {e}")
        return []


# --- Data Migration Utilities (Phase 2) ---


def migrate_scientific_authors_to_leads() -> Dict[str, int]:
    """
    Migrates data from the scientific_authors collection to the leads collection.
    Uses upsert operations for safe deduplication based on LinkedIn URL, then email/name.
    """
    stats = {"total_migrated": 0, "skipped_duplicates": 0, "errors": 0}
    db = get_db()
    authors_collection = db["scientific_authors"]  # Use actual collection name
    leads_collection = get_leads_collection()

    # Check if authors collection exists
    if "scientific_authors" not in db.list_collection_names():
        logger.warning("Scientific authors collection not found, skipping migration")
        return stats

    # Use bulk operations for efficiency
    operations = []
    batch_size = 1000

    # Iterate through authors
    for author in authors_collection.find():
        try:
            # Skip if no name (required field)
            if not author.get("name"):
                stats["errors"] += 1
                logger.warning(
                    f"Skipping author with no name (ID: {author.get('_id')})"
                )
                continue

            # Create new lead document (adjust field mapping based on actual schema)
            lead_doc = {
                "name": author.get("name"),
                "email": author.get("email"),
                "source_article_doi": author.get("article_doi"),
                "linkedin_url": author.get("linkedin_url"),
                "affiliation": author.get("affiliation"),
                "job_title": author.get("role") or author.get("job_title"),
                "research_fields": author.get("research_fields", []),
                "migrated_from": "scientific_authors",
                "migrated_at": time.time(),
                "original_id": str(author.get("_id")),
                "pipeline_status": "migrated",
            }

            # Determine deduplication key - prefer LinkedIn URL, then email+name, then name only
            filter_query = {}
            if author.get("linkedin_url"):
                filter_query = {"linkedin_url": author["linkedin_url"]}
            elif author.get("email") and author.get("name"):
                filter_query = {"email": author["email"], "name": author["name"]}
            else:
                filter_query = {"name": author["name"], "email": {"$exists": False}}

            # Use upsert to handle duplicates gracefully
            operations.append(
                UpdateOne(
                    filter_query,
                    {"$setOnInsert": lead_doc},
                    upsert=True,
                )
            )

            # Process in batches
            if len(operations) >= batch_size:
                result = leads_collection.bulk_write(operations, ordered=False)
                stats["total_migrated"] += result.upserted_count
                stats["skipped_duplicates"] += result.matched_count
                operations = []

        except pymongo_errors.PyMongoError as e:
            stats["errors"] += 1
            logger.error(f"MongoDB error migrating author {author.get('_id')}: {e}")
        except Exception as e:
            stats["errors"] += 1
            logger.error(
                f"Error processing author {author.get('_id')} during migration: {e}"
            )

    # Process remaining operations
    if operations:
        result = leads_collection.bulk_write(operations, ordered=False)
        stats["total_migrated"] += result.upserted_count
        stats["skipped_duplicates"] += result.matched_count

    logger.info(f"Migration from scientific_authors to leads completed. Stats: {stats}")
    return stats


def migrate_extracted_personnel_to_leads() -> Dict[str, int]:
    """
    Migrates data from the extracted_personnel_data_v4 collection to the leads collection.
    Uses upsert operations for safe deduplication based on LinkedIn URL, then email/name.
    """
    stats = {"total_migrated": 0, "skipped_duplicates": 0, "errors": 0}
    db = get_db()
    personnel_collection = db[config.app.database.collections["extracted_personnel"]]
    leads_collection = get_leads_collection()

    # Check if personnel collection exists
    if "extracted_personnel" not in db.list_collection_names():
        logger.warning("Extracted personnel collection not found, skipping migration")
        return stats

    # Use bulk operations for efficiency
    operations = []
    batch_size = 1000

    # Iterate through extracted personnel
    for person in personnel_collection.find():
        try:
            # Skip if no name (required field)
            if not person.get("name"):
                stats["errors"] += 1
                logger.warning(
                    f"Skipping personnel with no name (ID: {person.get('_id')})"
                )
                continue

            # Create new lead document (adjust field mapping based on actual schema)
            lead_doc = {
                "name": person.get("name"),
                "email": person.get("email"),
                "extracted_from_url": person.get("source_lab_url"),
                "job_title": person.get("role"),
                "research_fields": person.get("research_fields", []),
                "linkedin_url": person.get("linkedin_url"),
                "affiliation": person.get("affiliation"),
                "phone": person.get("phone"),
                "address": person.get("address"),
                "migrated_from": "extracted_personnel_data_v4",
                "migrated_at": time.time(),
                "original_id": str(person.get("_id")),
                "pipeline_status": "migrated",
            }

            # Determine deduplication key - prefer LinkedIn URL, then email+name, then name only
            filter_query = {}
            if person.get("linkedin_url"):
                filter_query = {"linkedin_url": person["linkedin_url"]}
            elif person.get("email") and person.get("name"):
                filter_query = {"email": person["email"], "name": person["name"]}
            else:
                filter_query = {"name": person["name"], "email": {"$exists": False}}

            # Use upsert to handle duplicates gracefully
            operations.append(
                UpdateOne(
                    filter_query,
                    {"$setOnInsert": lead_doc},
                    upsert=True,
                )
            )

            # Process in batches
            if len(operations) >= batch_size:
                result = leads_collection.bulk_write(operations, ordered=False)
                stats["total_migrated"] += result.upserted_count
                stats["skipped_duplicates"] += result.matched_count
                operations = []

        except pymongo_errors.PyMongoError as e:
            stats["errors"] += 1
            logger.error(f"MongoDB error migrating personnel {person.get('_id')}: {e}")
        except Exception as e:
            stats["errors"] += 1
            logger.error(
                f"Error processing personnel {person.get('_id')} during migration: {e}"
            )

    # Process remaining operations
    if operations:
        result = leads_collection.bulk_write(operations, ordered=False)
        stats["total_migrated"] += result.upserted_count
        stats["skipped_duplicates"] += result.matched_count

    logger.info(
        f"Migration from extracted_personnel_data_v4 to leads completed. Stats: {stats}"
    )
    return stats


def migrate_scientific_articles_to_research_articles() -> Dict[str, int]:
    """
    Migrates data from the scientific_articles collection to the research_articles collection.
    Uses upsert operations for safe deduplication. DOI is optional - articles without DOI are migrated using title-based deduplication.
    """
    stats = {"total_migrated": 0, "skipped_duplicates": 0, "errors": 0}
    db = get_db()
    articles_collection = db["scientific_articles"]  # Use actual collection name
    research_articles_collection = get_research_articles_collection()

    # Check if articles collection exists
    if "scientific_articles" not in db.list_collection_names():
        logger.warning("Scientific articles collection not found, skipping migration")
        return stats

    # Use bulk operations for efficiency
    operations = []
    batch_size = 1000

    # Iterate through scientific articles
    for article in articles_collection.find():
        try:
            # Skip if no title (required field)
            if not article.get("title"):
                stats["errors"] += 1
                logger.warning(
                    f"Skipping article with no title (ID: {article.get('_id')})"
                )
                continue

            # Create new research article document (adjust field mapping based on actual schema)
            research_article_doc = {
                "doi": article.get("doi"),  # DOI is now optional
                "title": article.get("title"),
                "abstract": article.get("abstract"),
                "publication_date": article.get("publication_date"),
                "journal": article.get("journal"),
                "authors": article.get("authors", []),
                "keywords": article.get("keywords", []),
                "categories": article.get("categories", []),
                "pmid": article.get("pmid"),
                "arxiv_id": article.get("arxiv_id"),
                "pmc_id": article.get("pmc_id"),
                "mesh_headings": article.get("mesh_headings", []),
                "publication_types": article.get("publication_types", []),
                # Add other relevant fields from scientific_articles
                "migrated_from": "scientific_articles",
                "migrated_at": time.time(),
                "original_id": str(article.get("_id")),
                "pipeline_status": "migrated",
            }

            # Determine deduplication key - prefer DOI, then fallback to title
            filter_query = {}
            doi = article.get("doi")
            if doi:
                filter_query = {"doi": doi}
            else:
                # Use title for deduplication when DOI is not available
                filter_query = {"title": article["title"], "doi": {"$exists": False}}

            # Use upsert to handle duplicates gracefully
            operations.append(
                UpdateOne(
                    filter_query,
                    {"$setOnInsert": research_article_doc},
                    upsert=True,
                )
            )

            # Process in batches
            if len(operations) >= batch_size:
                result = research_articles_collection.bulk_write(
                    operations, ordered=False
                )
                stats["total_migrated"] += result.upserted_count
                stats["skipped_duplicates"] += result.matched_count
                operations = []

        except pymongo_errors.PyMongoError as e:
            stats["errors"] += 1
            logger.error(f"MongoDB error migrating article {article.get('_id')}: {e}")
        except Exception as e:
            stats["errors"] += 1
            logger.error(
                f"Error processing article {article.get('_id')} during migration: {e}"
            )

    # Process remaining operations
    if operations:
        result = research_articles_collection.bulk_write(operations, ordered=False)
        stats["total_migrated"] += result.upserted_count
        stats["skipped_duplicates"] += result.matched_count

    logger.info(
        f"Migration from scientific_articles to research_articles completed. Stats: {stats}"
    )
    return stats


# --- Collection Management Functions (Phase 2) ---


def create_new_collections_with_indexes():
    """
    Creates the new collections (leads, organizations, research_articles)
    with appropriate indexes if they don't exist.
    """
    db = get_db()

    # Leads Collection Indexes
    leads_collection = get_leads_collection()
    try:
        # Index for LinkedIn URL (for enrichment and deduplication)
        try:
            leads_collection.create_index(
                [("linkedin_url", 1)], unique=True, sparse=True, background=True
            )
        except pymongo_errors.DuplicateKeyError:
            logger.debug("LinkedIn URL index already exists for leads collection")
        except Exception as e:
            logger.warning(f"Could not create LinkedIn URL index for leads: {e}")

        # Index for email and name (for fallback deduplication)
        try:
            leads_collection.create_index(
                [("email", 1), ("name", 1)],
                unique=True,
                partialFilterExpression={"email": {"$exists": True, "$ne": None}},
                background=True,
            )
        except pymongo_errors.DuplicateKeyError:
            logger.debug("Email+name index already exists for leads collection")
        except Exception as e:
            logger.warning(f"Could not create email+name index for leads: {e}")

        # Index for name only (for further fallback deduplication)
        try:
            leads_collection.create_index([("name", 1)], sparse=True, background=True)
        except Exception as e:
            logger.warning(f"Could not create name index for leads: {e}")

        # Index for proxycurl_enriched_at (for finding leads needing enrichment)
        try:
            leads_collection.create_index(
                [("proxycurl_enriched_at", 1)], sparse=True, background=True
            )
        except Exception as e:
            logger.warning(
                f"Could not create proxycurl_enriched_at index for leads: {e}"
            )

        logger.info("Ensured indexes for leads collection.")
    except pymongo_errors.PyMongoError as e:
        logger.error(f"MongoDB error creating indexes for leads collection: {e}")
    except Exception as e:
        logger.error(f"Unexpected error creating indexes for leads collection: {e}")

    # Organizations Collection Indexes
    organizations_collection = get_organizations_collection()
    try:
        # Index for website_url (for enrichment and deduplication)
        organizations_collection.create_index(
            [("website_url", 1)], unique=True, sparse=True
        )
        # Index for name (for fallback deduplication)
        organizations_collection.create_index([("name", 1)], sparse=True)
        # Index for proxycurl_enriched_at (for finding orgs needing enrichment)
        organizations_collection.create_index(
            [("proxycurl_enriched_at", 1)], sparse=True
        )
        logger.info("Ensured indexes for organizations collection.")
    except pymongo_errors.PyMongoError as e:
        logger.error(
            f"MongoDB error creating indexes for organizations collection: {e}"
        )

    # Research Articles Collection Indexes
    research_articles_collection = get_research_articles_collection()
    try:
        # Index for DOI (for deduplication)
        research_articles_collection.create_index(
            [("doi", 1)],
            unique=True,
            partialFilterExpression={"doi": {"$exists": True, "$ne": None}},
        )
        logger.info("Ensured indexes for research_articles collection.")
    except pymongo_errors.PyMongoError as e:
        logger.error(
            f"MongoDB error creating indexes for research_articles collection: {e}"
        )


def backup_existing_collections(backup_suffix: str):
    """
    Creates backups of existing collections by copying their data
    to new collections with a specified suffix.
    """
    db = get_db()
    collections_to_backup = [
        config.app.database.collections.get("researchers_input", "researchers"),
        config.app.database.collections["candidate_urls"],
        config.app.database.collections["extracted_personnel"],
        config.app.database.collections["articles"],
        config.app.database.collections["authors"],
        config.app.database.collections["api_data"],
    ]

    for collection_name in collections_to_backup:
        backup_collection_name = f"{collection_name}_{backup_suffix}"
        try:
            # Use aggregate with $out to copy data
            # This is generally more efficient than fetching all documents and inserting
            db[collection_name].aggregate(
                [{"$match": {}}, {"$out": backup_collection_name}]
            )
            logger.info(
                f"Backed up collection '{collection_name}' to '{backup_collection_name}'."
            )
        except pymongo_errors.PyMongoError as e:
            logger.error(
                f"MongoDB error backing up collection '{collection_name}': {e}"
            )
        except Exception as e:
            logger.error(f"Error backing up collection '{collection_name}': {e}")


def validate_migration_integrity() -> Dict[str, bool]:
    """
    Validates data consistency between old and new collections after migration.
    This is a basic validation and can be extended.
    """
    validation_results = {}
    db = get_db()

    # Validate scientific_authors to leads migration
    authors_count = db[config.app.database.collections["authors"]].count_documents({})
    leads_migrated_from_authors_count = get_leads_collection().count_documents(
        {"migrated_from": "scientific_authors"}
    )
    # Note: This doesn't account for deduplication, so counts won't necessarily match
    validation_results["scientific_authors_to_leads_count_match"] = (
        leads_migrated_from_authors_count <= authors_count
    )
    logger.info(
        f"Validation: scientific_authors count ({authors_count}), leads migrated from authors count ({leads_migrated_from_authors_count})."
    )

    # Validate extracted_personnel_data_v4 to leads migration
    personnel_count = db[
        config.app.database.collections["extracted_personnel"]
    ].count_documents({})
    leads_migrated_from_personnel_count = get_leads_collection().count_documents(
        {"migrated_from": "extracted_personnel_data_v4"}
    )
    # Note: This doesn't account for deduplication
    validation_results["extracted_personnel_to_leads_count_match"] = (
        leads_migrated_from_personnel_count <= personnel_count
    )
    logger.info(
        f"Validation: extracted_personnel_data_v4 count ({personnel_count}), leads migrated from personnel count ({leads_migrated_from_personnel_count})."
    )

    # Validate scientific_articles to research_articles migration
    articles_count = db[config.app.database.collections["articles"]].count_documents({})
    research_articles_count = get_research_articles_collection().count_documents({})
    # Note: This doesn't account for deduplication
    validation_results["scientific_articles_to_research_articles_count_match"] = (
        research_articles_count <= articles_count
    )
    logger.info(
        f"Validation: scientific_articles count ({articles_count}), research_articles count ({research_articles_count})."
    )

    # Add more specific validation checks here if needed, e.g., checking a sample of documents

    logger.info(f"Migration integrity validation results: {validation_results}")
    return validation_results


# --- NEW: Connection and Organization Management Functions ---


def add_connection_to_lead(lead_id: str, connection) -> bool:
    """Add a connection to a lead document."""
    try:
        from datetime import datetime

        object_id = _safe_object_id(lead_id)
        if not object_id:
            logger.error(f"Invalid lead_id for connection: {lead_id}")
            return False
        result = get_leads_collection().update_one(
            {"_id": object_id},
            {
                "$addToSet": {"connections": connection.model_dump()},
                "$set": {"last_connection_update": datetime.now().isoformat()},
            },
        )
        return result.modified_count > 0
    except Exception as e:
        logger.error(f"Error adding connection to lead {lead_id}: {e}")
        return False


def add_organization_link_to_lead(lead_id: str, org_link) -> bool:
    """Add an organization link to a lead document."""
    try:
        from datetime import datetime

        object_id = _safe_object_id(lead_id)
        if not object_id:
            logger.error(f"Invalid lead_id for organization link: {lead_id}")
            return False
        result = get_leads_collection().update_one(
            {"_id": object_id},
            {
                "$addToSet": {"organization_links": org_link.model_dump()},
                "$set": {"last_organization_update": datetime.now().isoformat()},
            },
        )
        return result.modified_count > 0
    except Exception as e:
        logger.error(f"Error adding organization link to lead {lead_id}: {e}")
        return False


def find_leads_by_organization(org_id: str) -> List[Dict]:
    """Find all leads associated with an organization."""
    try:
        return list(
            get_leads_collection().find({"organization_links.organization_id": org_id})
        )
    except Exception as e:
        logger.error(f"Error finding leads by organization {org_id}: {e}")
        return []


def get_lead_connections(lead_id: str) -> List[Dict]:
    """Get all connections for a lead."""
    try:
        object_id = _safe_object_id(lead_id)
        if not object_id:
            logger.error(f"Invalid lead_id for getting connections: {lead_id}")
            return []
        lead = get_leads_collection().find_one({"_id": object_id})
        if lead:
            return lead.get("connections", [])
        return []
    except Exception as e:
        logger.error(f"Error getting connections for lead {lead_id}: {e}")
        return []


def find_organization_by_name_variations(name: str) -> Optional[Dict]:
    """Find organization by name or name variations."""
    try:
        # Try exact name match first
        org = get_organizations_collection().find_one({"name": name})
        if org:
            return org

        # Try name variations
        org = get_organizations_collection().find_one({"name_variations": name})
        if org:
            return org

        # Try case-insensitive regex match
        org = get_organizations_collection().find_one(
            {"name": {"$regex": f"^{name}$", "$options": "i"}}
        )
        return org

    except Exception as e:
        logger.error(f"Error finding organization by name {name}: {e}")
        return None


def create_connection_indexes():
    """Create indexes for connection and organization features."""
    try:
        leads_collection = get_leads_collection()
        orgs_collection = get_organizations_collection()

        # Connection indexes
        leads_collection.create_index([("connections.connected_person_id", 1)])
        leads_collection.create_index([("connections.connection_type", 1)])
        leads_collection.create_index([("connections.source_type", 1)])

        # Organization link indexes
        leads_collection.create_index([("organization_links.organization_id", 1)])
        leads_collection.create_index([("organization_links.current", 1)])

        # Organization indexes
        orgs_collection.create_index([("name", 1)])
        orgs_collection.create_index([("name_variations", 1)])
        orgs_collection.create_index([("canonical_name", 1)])
        orgs_collection.create_index([("organization_type", 1)])
        orgs_collection.create_index([("member_count", 1)])

        logger.info("Created connection and organization indexes")

    except Exception as e:
        logger.error(f"Error creating connection indexes: {e}")


# --- MongoHandler Class (Required by API blueprints) ---


class MongoHandler:
    """
    MongoDB handler class that provides a simplified interface to database operations.
    This class wraps the existing function-based MongoDB operations for use by API blueprints.
    """

    def __init__(self):
        """Initialize the MongoHandler with database connection."""
        self._db = None

    @property
    def db(self):
        """Get the database instance."""
        if self._db is None:
            self._db = get_db()
        return self._db

    @staticmethod
    def serialize_document(doc: Dict[str, Any]) -> Dict[str, Any]:
        """
        Serialize a MongoDB document for JSON response.
        Converts ObjectId and other BSON types to JSON-serializable formats.

        Args:
            doc: MongoDB document dictionary

        Returns:
            JSON-serializable dictionary
        """
        if not doc:
            return doc

        serialized = {}
        for key, value in doc.items():
            if isinstance(value, ObjectId):
                serialized[key] = str(value)
            elif isinstance(value, dict):
                serialized[key] = MongoHandler.serialize_document(value)
            elif isinstance(value, list):
                serialized[key] = [
                    (
                        MongoHandler.serialize_document(item)
                        if isinstance(item, dict)
                        else str(item)
                        if isinstance(item, ObjectId)
                        else item
                    )
                    for item in value
                ]
            else:
                serialized[key] = value

        return serialized

    def get_collection(self, collection_name: str):
        """Get a specific collection from the database."""
        return self.db[collection_name]

    def find_one(
        self, collection_name: str, query: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Find a single document in a collection."""
        try:
            result = self.db[collection_name].find_one(query)
            return self.serialize_document(result) if result else None
        except Exception as e:
            logger.error(f"Error finding document in {collection_name}: {e}")
            return None

    def find_many(
        self, collection_name: str, query: Dict[str, Any], limit: int = 0
    ) -> List[Dict[str, Any]]:
        """Find multiple documents in a collection."""
        try:
            cursor = self.db[collection_name].find(query)
            if limit > 0:
                cursor = cursor.limit(limit)
            return [self.serialize_document(doc) for doc in cursor]
        except Exception as e:
            logger.error(f"Error finding documents in {collection_name}: {e}")
            return []

    def insert_one(
        self, collection_name: str, document: Dict[str, Any]
    ) -> Optional[str]:
        """Insert a single document into a collection."""
        try:
            result = self.db[collection_name].insert_one(document)
            return str(result.inserted_id)
        except Exception as e:
            logger.error(f"Error inserting document into {collection_name}: {e}")
            return None

    def update_one(
        self, collection_name: str, query: Dict[str, Any], update: Dict[str, Any]
    ) -> bool:
        """Update a single document in a collection."""
        try:
            result = self.db[collection_name].update_one(query, update)
            return result.modified_count > 0
        except Exception as e:
            logger.error(f"Error updating document in {collection_name}: {e}")
            return False

    def delete_one(self, collection_name: str, query: Dict[str, Any]) -> bool:
        """Delete a single document from a collection."""
        try:
            result = self.db[collection_name].delete_one(query)
            return result.deleted_count > 0
        except Exception as e:
            logger.error(f"Error deleting document from {collection_name}: {e}")
            return False
