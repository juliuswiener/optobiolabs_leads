"""
Prefect tasks for MongoDB database operations.

Provides cacheable, retryable tasks for CRUD operations on leads, articles,
and organizations.
"""

from typing import Dict, Any, List, Optional

from db.connection import get_db


# ============================================================================
# Lead (Researcher) Tasks
# ============================================================================

def get_lead_by_id(lead_id: str) -> Optional[Dict[str, Any]]:
    """
    Get a single lead by ID.

    Args:
        lead_id: MongoDB ObjectId as string

    Returns:
        Lead document or None if not found

    Example:
        ... def get_lead_flow(lead_id):
        ...     lead = get_lead_by_id(lead_id)
        ...     if lead:
        ...         print(f"Found: {lead['name']}")
        ...     return lead
    """
    db = get_db()
    lead = db["researchers"].find_one({"_id": lead_id})
    return lead


def find_leads(
    query: Dict[str, Any],
    limit: int = 100,
    sort: Optional[List[tuple]] = None,
) -> List[Dict[str, Any]]:
    """
    Find leads matching a MongoDB query.

    Args:
        query: MongoDB query dict (e.g., {"affiliation": "Stanford"})
        limit: Maximum number of results
        sort: Sort specification (e.g., [("name", 1)])

    Returns:
        List of lead documents

    Example:
        ... def find_stanford_leads():
        ...     leads = find_leads(
        ...         query={"affiliation": "Stanford University"},
        ...         limit=50,
        ...         sort=[("name", 1)]
        ...     )
        ...     return leads
    """
    db = get_db()
    cursor = db["researchers"].find(query)

    if sort:
        cursor = cursor.sort(sort)

    cursor = cursor.limit(limit)

    return list(cursor)


def save_lead(lead_data: Dict[str, Any]) -> str:
    """
    Save or update a lead.

    Args:
        lead_data: Lead data dict (can be from Lead.to_mongo())

    Returns:
        MongoDB ObjectId as string

    Example:
        ... def create_lead_flow():
        ...     lead = Lead(
        ...         name="Dr. Smith",
        ...         email="smith@stanford.edu",
        ...         affiliation="Stanford"
        ...     )
        ...     lead_id = save_lead(lead.to_mongo())
        ...     return lead_id
    """
    db = get_db()

    if "_id" in lead_data and lead_data["_id"]:
        # Update existing
        db["researchers"].replace_one(
            {"_id": lead_data["_id"]},
            lead_data,
            upsert=True
        )
        return str(lead_data["_id"])
    else:
        # Insert new - remove _id if it's None
        insert_data = {k: v for k, v in lead_data.items() if not (k == "_id" and v is None)}
        result = db["researchers"].insert_one(insert_data)
        return str(result.inserted_id)


def update_lead(lead_id: str, updates: Dict[str, Any]) -> bool:
    """
    Update specific fields of a lead.

    Args:
        lead_id: MongoDB ObjectId as string
        updates: Dict of fields to update

    Returns:
        True if updated successfully

    Example:
        ... def update_email_flow(lead_id):
        ...     success = update_lead(
        ...         lead_id,
        ...         {"email": "newemail@stanford.edu"}
        ...     )
        ...     return success
    """
    from bson import ObjectId

    db = get_db()

    # Convert string ID to ObjectId
    try:
        object_id = ObjectId(lead_id)
    except Exception:
        # If it's already an ObjectId or invalid, use as-is
        object_id = lead_id

    result = db["researchers"].update_one(
        {"_id": object_id},
        {"$set": updates}
    )
    return result.modified_count > 0


def update_lead_with_extraction(
    lead_id: str,
    extraction_result: Dict[str, Any],
    url: str,
) -> Dict[str, Any]:
    """
    Update a lead with extraction results (emails, phones, social links).

    This task processes extraction results from personnel extraction and updates
    the lead record with any contact information found. Also promotes fields from
    extracted_profile and recalculates derived fields.

    Args:
        lead_id: MongoDB ObjectId as string
        extraction_result: Dict from extract_personnel_flow with:
            - personnel: List of PersonDetail dicts
            - contact_info: Dict with emails, phones, social_links (optional)
        url: URL that was extracted

    Returns:
        Dict with:
            - success: Whether update succeeded
            - fields_updated: List of field names that were updated
            - lead_id: The lead ID

    Example:
        ... def extract_and_save_flow(lead_id, url):
        ...     extraction = extract_personnel_flow(url)
        ...     result = update_lead_with_extraction(
        ...         lead_id,
        ...         extraction,
        ...         url
        ...     )
        ...     return result
    """
    from bson import ObjectId
    from datetime import datetime
    from utils.lead_calculations import promote_extracted_profile_fields, enrich_lead_with_calculations

    db = get_db()

    # Convert string ID to ObjectId
    try:
        object_id = ObjectId(lead_id)
    except Exception:
        object_id = lead_id

    # Get existing lead to merge with
    lead = db["researchers"].find_one({"_id": object_id})
    if not lead:
        return {
            "success": False,
            "error": f"Lead {lead_id} not found",
            "fields_updated": [],
        }

    # Build updates dict
    updates = {
        "extracted_from_url": url,
        "last_extraction_date": datetime.utcnow(),
    }

    fields_updated = []

    # Extract contact info from personnel list
    personnel = extraction_result.get("personnel", [])
    contact_info = extraction_result.get("contact_info", {})

    # Collect all emails from personnel and contact_info
    all_emails = []
    all_phones = []

    # Get from contact_info first (general contact info from page)
    if contact_info:
        all_emails.extend(contact_info.get("emails", []))
        all_phones.extend(contact_info.get("phones", []))

    # Get from personnel
    for person in personnel:
        if person.get("email"):
            all_emails.append(person["email"])
        if person.get("phones"):
            all_phones.extend(person["phones"])
        elif person.get("phone"):  # Support both phone and phones
            all_phones.append(person["phone"])

    # Deduplicate
    all_emails = list(set(all_emails))
    all_phones = list(set(all_phones))

    # Update email if found and not already set
    if all_emails:
        updates["email"] = all_emails[0]  # Use first email as primary
        updates["email_source"] = "extraction"  # Track source
        fields_updated.append("email")

    # Update phone if found
    if all_phones:
        updates["phone"] = all_phones[0]  # Use first phone as primary
        updates["phone_source"] = "extraction"  # Track source
        fields_updated.append("phone")

    # Update social links if found in contact_info
    if contact_info.get("social_links"):
        social_updates = {}
        for platform, url_val in contact_info["social_links"].items():
            social_updates[f"social.{platform}"] = url_val
        updates.update(social_updates)
        fields_updated.append("social")

    # Store extracted_profile for reference
    updates["extracted_profile"] = {
        "personnel": personnel,
        "contact_info": contact_info,
        "extracted_at": datetime.utcnow(),
    }
    fields_updated.append("extracted_profile")

    # Apply updates first
    db["researchers"].update_one(
        {"_id": object_id},
        {"$set": updates}
    )

    # Re-fetch lead with updates to promote fields and calculate derived fields
    lead = db["researchers"].find_one({"_id": object_id})

    # Promote fields from extracted_profile
    promoted_fields = promote_extracted_profile_fields(lead)
    if promoted_fields:
        db["researchers"].update_one(
            {"_id": object_id},
            {"$set": promoted_fields}
        )
        fields_updated.extend(promoted_fields.keys())
        lead.update(promoted_fields)  # Update in-memory copy

    # Recalculate all derived fields (seniority, data_quality, etc.)
    lead = enrich_lead_with_calculations(lead)

    # Extract only the derived fields to update
    derived_fields = {
        "seniority": lead.get("seniority"),
        "seniority_signals": lead.get("seniority_signals", []),
        "is_pi": lead.get("is_pi", False),
        "data_quality_score": lead.get("data_quality_score"),
        "is_active": lead.get("is_active", True),
    }

    # Update with derived fields
    db["researchers"].update_one(
        {"_id": object_id},
        {"$set": derived_fields}
    )
    fields_updated.extend(derived_fields.keys())

    return {
        "success": True,
        "fields_updated": list(set(fields_updated)),  # Deduplicate
        "lead_id": str(lead_id),
        "emails_found": len(all_emails),
        "phones_found": len(all_phones),
    }


def update_lead_with_publications(lead_id: str) -> Dict[str, Any]:
    """
    Recalculate publication-based derived fields for a lead.

    This should be called after publications are added/updated to ensure
    publication_count, first_author_count, last_author_count, last_publication_date,
    and is_active are correctly calculated.

    Args:
        lead_id: MongoDB ObjectId as string

    Returns:
        Dict with:
            - success: Whether update succeeded
            - fields_updated: List of field names that were updated
            - publication_count: Number of publications

    Example:
        >>> # After adding publications to a lead
        >>> result = update_lead_with_publications("507f1f77bcf86cd799439011")
        >>> print(f"Updated {result['publication_count']} publications")
    """
    from bson import ObjectId
    from utils.lead_calculations import calculate_publication_metrics, enrich_lead_with_calculations

    db = get_db()

    # Convert string ID to ObjectId
    try:
        object_id = ObjectId(lead_id)
    except Exception:
        object_id = lead_id

    # Get lead
    lead = db["researchers"].find_one({"_id": object_id})
    if not lead:
        return {
            "success": False,
            "error": f"Lead {lead_id} not found",
            "fields_updated": [],
            "publication_count": 0,
        }

    # Calculate publication metrics
    pub_metrics = calculate_publication_metrics(lead)

    # Update the lead with publication metrics
    db["researchers"].update_one(
        {"_id": object_id},
        {"$set": pub_metrics}
    )

    # Re-fetch to get updated values
    lead = db["researchers"].find_one({"_id": object_id})

    # Recalculate all derived fields (seniority may depend on author counts)
    lead = enrich_lead_with_calculations(lead)

    # Extract derived fields to update
    derived_fields = {
        "seniority": lead.get("seniority"),
        "seniority_signals": lead.get("seniority_signals", []),
        "is_pi": lead.get("is_pi", False),
        "data_quality_score": lead.get("data_quality_score"),
    }

    # Update with all derived fields
    db["researchers"].update_one(
        {"_id": object_id},
        {"$set": derived_fields}
    )

    return {
        "success": True,
        "fields_updated": list(pub_metrics.keys()) + list(derived_fields.keys()),
        "publication_count": pub_metrics.get("publication_count", 0),
        "lead_id": str(lead_id),
    }


def bulk_update_leads_with_publications(lead_ids: List[str]) -> Dict[str, Any]:
    """
    Recalculate publication-based derived fields for multiple leads.

    Args:
        lead_ids: List of MongoDB ObjectIds as strings

    Returns:
        Dict with:
            - success_count: Number of leads updated successfully
            - failed_count: Number of leads that failed
            - total: Total leads processed

    Example:
        >>> lead_ids = ["507f1f77bcf86cd799439011", "507f1f77bcf86cd799439012"]
        >>> result = bulk_update_leads_with_publications(lead_ids)
        >>> print(f"Updated {result['success_count']}/{result['total']} leads")
    """
    success_count = 0
    failed_count = 0

    for lead_id in lead_ids:
        result = update_lead_with_publications(lead_id)
        if result.get("success"):
            success_count += 1
        else:
            failed_count += 1

    return {
        "success_count": success_count,
        "failed_count": failed_count,
        "total": len(lead_ids),
    }


def bulk_insert_leads(leads: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Insert multiple leads in one operation.

    Args:
        leads: List of lead dicts

    Returns:
        Dict with:
            - inserted_count: Number of leads inserted
            - inserted_ids: List of inserted IDs

    Example:
        ... def bulk_import_flow(lead_list):
        ...     result = bulk_insert_leads(lead_list)
        ...     print(f"Inserted {result['inserted_count']} leads")
        ...     return result
    """
    db = get_db()

    if not leads:
        return {"inserted_count": 0, "inserted_ids": []}

    result = db["researchers"].insert_many(leads, ordered=False)

    return {
        "inserted_count": len(result.inserted_ids),
        "inserted_ids": [str(id) for id in result.inserted_ids],
    }


# ============================================================================
# Article Tasks
# ============================================================================

def get_article_by_id(article_id: str) -> Optional[Dict[str, Any]]:
    """
    Get a single article by ID.

    Args:
        article_id: MongoDB ObjectId as string

    Returns:
        Article document or None if not found
    """
    db = get_db()
    article = db["articles"].find_one({"_id": article_id})
    return article


def find_articles(
    query: Dict[str, Any],
    limit: int = 100,
    sort: Optional[List[tuple]] = None,
) -> List[Dict[str, Any]]:
    """
    Find articles matching a MongoDB query.

    Args:
        query: MongoDB query dict
        limit: Maximum number of results
        sort: Sort specification

    Returns:
        List of article documents

    Example:
        ... def find_arxiv_articles():
        ...     articles = find_articles(
        ...         query={"source": "arxiv"},
        ...         limit=100,
        ...         sort=[("published_date", -1)]
        ...     )
        ...     return articles
    """
    db = get_db()
    cursor = db["articles"].find(query)

    if sort:
        cursor = cursor.sort(sort)

    cursor = cursor.limit(limit)

    return list(cursor)


def save_article(article_data: Dict[str, Any]) -> str:
    """
    Save or update an article.

    Args:
        article_data: Article data dict

    Returns:
        MongoDB ObjectId as string
    """
    db = get_db()

    if "_id" in article_data and article_data["_id"]:
        db["articles"].replace_one(
            {"_id": article_data["_id"]},
            article_data,
            upsert=True
        )
        return str(article_data["_id"])
    else:
        # Insert new - remove _id if it's None
        insert_data = {k: v for k, v in article_data.items() if not (k == "_id" and v is None)}
        result = db["articles"].insert_one(insert_data)
        return str(result.inserted_id)


# ============================================================================
# Organization Tasks
# ============================================================================

def get_organization_by_id(org_id: str) -> Optional[Dict[str, Any]]:
    """
    Get a single organization by ID.

    Args:
        org_id: MongoDB ObjectId as string

    Returns:
        Organization document or None if not found
    """
    db = get_db()
    org = db["organizations"].find_one({"_id": org_id})
    return org


def find_organizations(
    query: Dict[str, Any],
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """
    Find organizations matching a MongoDB query.

    Args:
        query: MongoDB query dict
        limit: Maximum number of results

    Returns:
        List of organization documents

    Example:
        ... def find_universities():
        ...     orgs = find_organizations(
        ...         query={"type": "university"},
        ...         limit=50
        ...     )
        ...     return orgs
    """
    db = get_db()
    cursor = db["organizations"].find(query).limit(limit)
    return list(cursor)


def save_organization(org_data: Dict[str, Any]) -> str:
    """
    Save or update an organization.

    Args:
        org_data: Organization data dict

    Returns:
        MongoDB ObjectId as string
    """
    db = get_db()

    if "_id" in org_data and org_data["_id"]:
        db["organizations"].replace_one(
            {"_id": org_data["_id"]},
            org_data,
            upsert=True
        )
        return str(org_data["_id"])
    else:
        # Insert new - remove _id if it's None
        insert_data = {k: v for k, v in org_data.items() if not (k == "_id" and v is None)}
        result = db["organizations"].insert_one(insert_data)
        return str(result.inserted_id)


# ============================================================================
# Query Helper Tasks
# ============================================================================

def count_documents(
    collection: str,
    query: Dict[str, Any],
) -> int:
    """
    Count documents in a collection matching a query.

    Args:
        collection: Collection name ("leads", "articles", "organizations")
        query: MongoDB query dict

    Returns:
        Number of matching documents

    Example:
        ... def count_stanford_leads():
        ...     count = count_documents(
        ...         "leads",
        ...         {"affiliation": "Stanford University"}
        ...     )
        ...     print(f"Found {count} Stanford leads")
        ...     return count
    """
    db = get_db()
    return db[collection].count_documents(query)


def get_database_stats() -> Dict[str, Any]:
    """
    Get statistics about all collections.

    Returns:
        Dict with counts for each collection

    Example:
        ... def stats_flow():
        ...     stats = get_database_stats()
        ...     print(f"Leads: {stats['leads']}")
        ...     print(f"Articles: {stats['articles']}")
        ...     return stats
    """
    db = get_db()

    return {
        "leads": db["researchers"].count_documents({}),
        "articles": db["articles"].count_documents({}),
        "organizations": db["organizations"].count_documents({}),
        "llm_usage": db["llm_usage"].count_documents({}),
    }


# ============================================================================
# Deduplication Helpers
# ============================================================================

def check_paper_exists(
    doi: Optional[str] = None,
    arxiv_id: Optional[str] = None,
    pmid: Optional[str] = None,
    pmcid: Optional[str] = None,
    paper_id: Optional[str] = None,
    canonical_id: Optional[str] = None,
) -> bool:
    """
    Check if a paper already exists in the database by identifiers.

    Checks by DOI, ArXiv ID, PMID, PMCID, Semantic Scholar paper ID, or canonical ID.

    Args:
        doi: DOI identifier
        arxiv_id: ArXiv identifier
        pmid: PubMed ID
        pmcid: PubMed Central ID
        paper_id: Semantic Scholar paper ID
        canonical_id: Canonical ID (from canonicalization)

    Returns:
        True if paper exists in database

    Example:
        >>> exists = check_paper_exists(doi="10.1038/s41586-021-03819-2")
        >>> if not exists:
        ...     # Process new paper
        ...     pass
    """
    db = get_db()
    articles = db["articles"]

    # Build query with $or for any matching identifier
    conditions = []

    if canonical_id:
        conditions.append({"canonical_id": canonical_id})
    if paper_id:
        conditions.append({"paperId": paper_id})
    if doi:
        conditions.append({"identifiers.doi": doi})
        conditions.append({"externalIds.DOI": doi})
    if arxiv_id:
        conditions.append({"identifiers.arxiv": arxiv_id})
        conditions.append({"externalIds.ArXiv": arxiv_id})
    if pmid:
        conditions.append({"identifiers.pmid": pmid})
        conditions.append({"externalIds.PubMed": pmid})
    if pmcid:
        conditions.append({"identifiers.pmcid": pmcid})
        conditions.append({"externalIds.PubMedCentral": pmcid})

    if not conditions:
        return False

    # Check if any document matches
    query = {"$or": conditions}
    result = articles.find_one(query, {"_id": 1})

    return result is not None


def filter_existing_papers(
    papers: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Filter out papers that already exist in the database.

    Checks each paper against the database using available identifiers
    (DOI, ArXiv, PMID, PMCID, paper ID, canonical ID).

    Args:
        papers: List of paper dicts with identifier fields

    Returns:
        List of papers that don't exist in database

    Example:
        >>> papers = get_recommended_papers()  # List of 100 papers
        >>> new_papers = filter_existing_papers(papers)
        >>> print(f"Found {len(new_papers)} new papers out of {len(papers)}")
    """
    new_papers = []

    for paper in papers:
        # Extract identifiers from paper
        doi = None
        arxiv_id = None
        pmid = None
        pmcid = None
        paper_id = paper.get("paperId")
        canonical_id = paper.get("canonical_id")

        # Check externalIds
        external_ids = paper.get("externalIds", {})
        if external_ids:
            doi = external_ids.get("DOI")
            arxiv_id = external_ids.get("ArXiv")
            pmid = external_ids.get("PubMed")
            pmcid = external_ids.get("PubMedCentral")

        # Also check identifiers field (alternative location)
        identifiers = paper.get("identifiers", {})
        if identifiers:
            if not doi:
                doi = identifiers.get("doi")
            if not arxiv_id:
                arxiv_id = identifiers.get("arxiv")
            if not pmid:
                pmid = identifiers.get("pmid")
            if not pmcid:
                pmcid = identifiers.get("pmcid")

        # Check if paper exists
        exists = check_paper_exists(
            doi=doi,
            arxiv_id=arxiv_id,
            pmid=pmid,
            pmcid=pmcid,
            paper_id=paper_id,
            canonical_id=canonical_id,
        )

        if not exists:
            new_papers.append(paper)

    return new_papers
