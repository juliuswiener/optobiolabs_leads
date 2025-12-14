"""
Database Index Definitions for OptoLeads

Defines all indexes for MongoDB collections to ensure optimal query performance.
"""

from pymongo import ASCENDING, DESCENDING, TEXT
from typing import Dict, List
from pymongo.database import Database


# Index definitions for all collections
INDEXES: Dict[str, List[Dict]] = {
    "leads": [
        # Unique email index (partial filter to exclude null emails)
        {
            "keys": [("email", ASCENDING)],
            "unique": True,
            "partialFilterExpression": {"email": {"$type": "string"}},
        },
        # Status queries (for pipeline filtering)
        {"keys": [("status", ASCENDING)]},
        # Name search
        {"keys": [("name", ASCENDING)]},
        # Lab URL lookups
        {"keys": [("lab_url", ASCENDING)]},
        # LinkedIn profile lookups
        {"keys": [("social.linkedin", ASCENDING)]},
        # Fit score queries (for high-value lead filtering)
        {"keys": [("fit_score", DESCENDING)]},
        # Completeness score queries
        {"keys": [("completeness_score", DESCENDING)]},
        # Combined score + status for prioritization
        {"keys": [("status", ASCENDING), ("fit_score", DESCENDING)]},
        # Affiliation lookups
        {"keys": [("affiliations.organization_id", ASCENDING)]},
        # Full-text search on name and affiliations
        {"keys": [("name", TEXT), ("affiliations.name", TEXT)]},
        # Created/updated timestamps
        {"keys": [("created_at", DESCENDING)]},
        {"keys": [("updated_at", DESCENDING)]},
    ],
    "articles": [
        # Unique DOI index
        {
            "keys": [("doi", ASCENDING)],
            "unique": True,
            "partialFilterExpression": {"doi": {"$type": "string"}},
        },
        # Unique ArXiv ID index
        {
            "keys": [("arxiv_id", ASCENDING)],
            "unique": True,
            "partialFilterExpression": {"arxiv_id": {"$type": "string"}},
        },
        # Unique PubMed ID index
        {
            "keys": [("pubmed_id", ASCENDING)],
            "unique": True,
            "partialFilterExpression": {"pubmed_id": {"$type": "string"}},
        },
        # Title search
        {"keys": [("title", ASCENDING)]},
        # Author email lookups (for linking articles to leads)
        {"keys": [("authors.email", ASCENDING)]},
        # Author name lookups
        {"keys": [("authors.name", ASCENDING)]},
        # Source filtering (arxiv, pubmed, europepmc)
        {"keys": [("source", ASCENDING)]},
        # Publication date queries (for recency filtering)
        {"keys": [("published_date", DESCENDING)]},
        # Processing status
        {"keys": [("processing_status", ASCENDING)]},
        # Full-text search
        {"keys": [("title", TEXT), ("abstract", TEXT)]},
        # Fetched timestamp
        {"keys": [("fetched_at", DESCENDING)]},
    ],
    "organizations": [
        # Unique name index
        {"keys": [("name", ASCENDING)], "unique": True},
        # ROR ID lookups
        {
            "keys": [("ror_id", ASCENDING)],
            "unique": True,
            "partialFilterExpression": {"ror_id": {"$type": "string"}},
        },
        # Type filtering (university, company, research_institute)
        {"keys": [("type", ASCENDING)]},
        # Country queries
        {"keys": [("country", ASCENDING)]},
        # Full-text search
        {"keys": [("name", TEXT), ("aliases", TEXT)]},
    ],
    "candidate_lab_urls": [
        # URL must be unique
        {"keys": [("url", ASCENDING)], "unique": True},
        # Status queries (pending_extraction, extraction_successful, etc.)
        {"keys": [("status", ASCENDING)]},
        # Source lead ID (for tracking where URL came from)
        {"keys": [("source_lead_id", ASCENDING)]},
        # Created timestamp
        {"keys": [("created_at", DESCENDING)]},
    ],
    "processed_urls": [
        # URL + context must be unique (same URL can be processed in different contexts)
        {"keys": [("url", ASCENDING), ("context", ASCENDING)], "unique": True},
        # Timestamp queries
        {"keys": [("processed_at", DESCENDING)]},
        # Success/failure filtering
        {"keys": [("success", ASCENDING)]},
    ],
    "llm_usage": [
        # Provider analytics
        {"keys": [("provider", ASCENDING)]},
        # Model analytics
        {"keys": [("model", ASCENDING)]},
        # Cost analytics (aggregate by date)
        {"keys": [("timestamp", DESCENDING)]},
        # Combined provider + model analytics
        {"keys": [("provider", ASCENDING), ("model", ASCENDING)]},
    ],
    "relationships": [
        # Find all relationships for a lead
        {"keys": [("lead_id_a", ASCENDING)]},
        {"keys": [("lead_id_b", ASCENDING)]},
        # Find relationships by type
        {"keys": [("relationship_type", ASCENDING)]},
        # Find strong relationships
        {"keys": [("strength", DESCENDING)]},
        # Compound: relationships for a lead of a specific type
        {"keys": [("lead_id_a", ASCENDING), ("relationship_type", ASCENDING)]},
        {"keys": [("lead_id_b", ASCENDING), ("relationship_type", ASCENDING)]},
        # Unique constraint: one relationship per pair per type
        {
            "keys": [
                ("lead_id_a", ASCENDING),
                ("lead_id_b", ASCENDING),
                ("relationship_type", ASCENDING),
            ],
            "unique": True,
        },
        # Evidence source lookups
        {"keys": [("evidence.source", ASCENDING)]},
        {"keys": [("evidence.source_id", ASCENDING)]},
        # Timestamps
        {"keys": [("created_at", DESCENDING)]},
        {"keys": [("updated_at", DESCENDING)]},
    ],
}


def create_indexes(db: Database) -> Dict[str, List[str]]:
    """
    Create all indexes defined in INDEXES.

    Args:
        db: MongoDB database instance

    Returns:
        Dict mapping collection names to list of created index names

    Example:
        >>> from db.connection import get_db
        >>> from db.indexes import create_indexes
        >>> db = get_db()
        >>> result = create_indexes(db)
        >>> print(f"Created {sum(len(v) for v in result.values())} indexes")
    """
    result = {}

    for collection_name, indexes in INDEXES.items():
        collection = db[collection_name]
        created = []

        for index_spec in indexes:
            keys = index_spec["keys"]
            options = {k: v for k, v in index_spec.items() if k != "keys"}

            try:
                # Create index and capture name
                index_name = collection.create_index(keys, **options)
                created.append(index_name)
            except Exception as e:
                # Log error but continue with other indexes
                print(f"Warning: Failed to create index {keys} on {collection_name}: {e}")
                # For duplicate key errors, suggest data cleanup
                if "duplicate key error" in str(e).lower() or "E11000" in str(e):
                    print("  → Data cleanup needed: duplicate values found for unique index")

        result[collection_name] = created

    return result


def drop_indexes(db: Database, exclude_id: bool = True) -> Dict[str, int]:
    """
    Drop all indexes from collections.

    Args:
        db: MongoDB database instance
        exclude_id: If True, keep the _id index (default: True)

    Returns:
        Dict mapping collection names to count of dropped indexes

    Example:
        >>> from db.connection import get_db
        >>> from db.indexes import drop_indexes
        >>> db = get_db()
        >>> result = drop_indexes(db)
        >>> print(f"Dropped {sum(result.values())} indexes")
    """
    result = {}

    for collection_name in INDEXES.keys():
        collection = db[collection_name]

        if exclude_id:
            # Drop all except _id
            existing_indexes = list(collection.list_indexes())
            dropped = 0
            for index in existing_indexes:
                if index["name"] != "_id_":
                    collection.drop_index(index["name"])
                    dropped += 1
            result[collection_name] = dropped
        else:
            # Drop all indexes
            collection.drop_indexes()
            result[collection_name] = len(list(collection.list_indexes()))

    return result


def list_indexes(db: Database) -> Dict[str, List[str]]:
    """
    List all indexes for collections.

    Args:
        db: MongoDB database instance

    Returns:
        Dict mapping collection names to list of index names

    Example:
        >>> from db.connection import get_db
        >>> from db.indexes import list_indexes
        >>> db = get_db()
        >>> result = list_indexes(db)
        >>> for coll, indexes in result.items():
        >>>     print(f"{coll}: {len(indexes)} indexes")
    """
    result = {}

    for collection_name in INDEXES.keys():
        collection = db[collection_name]
        index_names = [idx["name"] for idx in collection.list_indexes()]
        result[collection_name] = index_names

    return result
