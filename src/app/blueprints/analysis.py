#!/usr/bin/env python3
"""
Analysis Blueprint for the API

Handles data analysis endpoints for the frontend Analysis tab:
- GET /api/v1/analysis/{collection}/fields - Get field metadata for a collection
- GET /api/v1/analysis/{collection}/{field}/stats - Get statistics for a specific field

Supports collections: leads, organizations, articles (research_articles)
"""

import logging
import os
import sys
from collections import Counter
from typing import Any, Dict, List, Optional, Union

from flask import Blueprint, jsonify

# Add project root to path for imports
project_root = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
sys.path.append(project_root)

from src.shared.mongo_handler import MongoHandler

logger = logging.getLogger(__name__)

# Create blueprint
analysis_bp = Blueprint("analysis", __name__)

# Collection mapping for URL params to actual collection names
COLLECTION_MAPPING = {
    "leads": "leads",
    "organizations": "organizations",
    "articles": "research_articles",
}


@analysis_bp.route("/<collection>/fields", methods=["GET"])
def get_collection_fields(collection: str):
    """
    Get field metadata for a collection.

    Args:
        collection: Collection name (leads, organizations, articles)

    Returns:
        JSON array of field objects with 'name' and 'type' properties:
        [
            {"name": "name", "type": "string"},
            {"name": "email", "type": "string"},
            {"name": "age", "type": "number"},
            ...
        ]
    """
    try:
        # Validate collection name
        if collection not in COLLECTION_MAPPING:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": f"Invalid collection name. Must be one of: {list(COLLECTION_MAPPING.keys())}",
                        "code": "INVALID_COLLECTION",
                    }
                ),
                400,
            )

        actual_collection_name = COLLECTION_MAPPING[collection]
        logger.info(
            f"Getting fields for collection: {collection} ({actual_collection_name})"
        )

        # Get the MongoDB collection using MongoHandler
        mongo_handler = MongoHandler()
        if actual_collection_name not in mongo_handler.db.list_collection_names():
            return (
                jsonify(
                    {
                        "success": False,
                        "error": f"Collection {actual_collection_name} not found",
                        "code": "COLLECTION_NOT_FOUND",
                    }
                ),
                404,
            )

        collection_obj = mongo_handler.db[actual_collection_name]

        # Get field information by analyzing collection schema
        fields = _analyze_collection_fields(collection_obj, actual_collection_name)

        logger.info(f"Found {len(fields)} fields for collection {collection}")
        return jsonify(fields), 200

    except Exception as e:
        logger.error(f"Error getting fields for collection {collection}: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve collection fields",
                    "message": str(e),
                    "code": "FIELDS_RETRIEVAL_ERROR",
                }
            ),
            500,
        )


@analysis_bp.route("/<collection>/<field>/stats", methods=["GET"])
def get_field_stats(collection: str, field: str):
    """
    Get statistics for a specific field in a collection.

    Args:
        collection: Collection name (leads, organizations, articles)
        field: Field name to analyze

    Returns:
        JSON object with field statistics:
        {
            "total_count": 1234,
            "unique_count": 567,
            "top_values": [
                {"value": "example@email.com", "count": 45},
                {"value": "another@email.com", "count": 32},
                ...
            ]
        }
    """
    try:
        # Validate collection name
        if collection not in COLLECTION_MAPPING:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": f"Invalid collection name. Must be one of: {list(COLLECTION_MAPPING.keys())}",
                        "code": "INVALID_COLLECTION",
                    }
                ),
                400,
            )

        actual_collection_name = COLLECTION_MAPPING[collection]
        logger.info(
            f"Getting stats for field '{field}' in collection: {collection} ({actual_collection_name})"
        )

        # Get the MongoDB collection using MongoHandler
        mongo_handler = MongoHandler()
        if actual_collection_name not in mongo_handler.db.list_collection_names():
            return (
                jsonify(
                    {
                        "success": False,
                        "error": f"Collection {actual_collection_name} not found",
                        "code": "COLLECTION_NOT_FOUND",
                    }
                ),
                404,
            )

        collection_obj = mongo_handler.db[actual_collection_name]

        # Calculate field statistics
        stats = _calculate_field_stats(collection_obj, field, actual_collection_name)

        if stats is None:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": f'Field "{field}" not found or has no data in collection {collection}',
                        "code": "FIELD_NOT_FOUND",
                    }
                ),
                404,
            )

        logger.info(f"Calculated stats for field '{field}' in collection {collection}")
        return jsonify(stats), 200

    except Exception as e:
        logger.error(
            f"Error getting stats for field '{field}' in collection {collection}: {e}"
        )
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve field statistics",
                    "message": str(e),
                    "code": "STATS_RETRIEVAL_ERROR",
                }
            ),
            500,
        )


def _analyze_collection_fields(
    collection, collection_name: str
) -> List[Dict[str, str]]:
    """
    Analyze a MongoDB collection to determine field names and types.

    Args:
        collection: MongoDB collection object
        collection_name: Name of the collection for logging

    Returns:
        List of field metadata dictionaries
    """
    try:
        # Use MongoDB aggregation to get all field names and sample values
        pipeline = [
            {"$limit": 1000},  # Sample first 1000 documents for performance
            {"$project": {"document": "$$ROOT"}},
            {"$project": {"fields": {"$objectToArray": "$document"}}},
            {"$unwind": "$fields"},
            {
                "$group": {
                    "_id": "$fields.k",
                    "sample_values": {"$addToSet": "$fields.v"},
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"_id": 1}},
        ]

        field_analysis = list(collection.aggregate(pipeline))
        fields = []

        for field_info in field_analysis:
            field_name = field_info["_id"]
            sample_values = field_info["sample_values"]

            # Skip system fields and fields with null/empty names
            if not field_name or field_name.startswith("_"):
                continue

            # Determine field type based on sample values
            field_type = _infer_field_type(sample_values)

            fields.append({"name": field_name, "type": field_type})

        # Sort fields alphabetically for consistent output
        fields.sort(key=lambda x: x["name"])

        logger.debug(f"Analyzed {len(fields)} fields for collection {collection_name}")
        return fields

    except Exception as e:
        logger.error(f"Error analyzing fields for collection {collection_name}: {e}")
        # Fallback: return common fields based on collection type
        return _get_fallback_fields(collection_name)


def _infer_field_type(sample_values: List[Any]) -> str:
    """
    Infer the type of a field based on sample values.

    Args:
        sample_values: List of sample values from the field

    Returns:
        Field type string ('string', 'number', 'boolean', 'array', 'object')
    """
    if not sample_values:
        return "string"

    # Remove None values for type analysis
    non_null_values = [v for v in sample_values if v is not None]
    if not non_null_values:
        return "string"

    # Count different types
    type_counts = Counter()
    for value in non_null_values[:50]:  # Analyze up to 50 sample values
        if isinstance(value, bool):
            type_counts["boolean"] += 1
        elif isinstance(value, (int, float)):
            type_counts["number"] += 1
        elif isinstance(value, list):
            type_counts["array"] += 1
        elif isinstance(value, dict):
            type_counts["object"] += 1
        else:
            type_counts["string"] += 1

    # Return the most common type
    if type_counts:
        return type_counts.most_common(1)[0][0]

    return "string"


def _get_fallback_fields(collection_name: str) -> List[Dict[str, str]]:
    """
    Get fallback field definitions for collections when analysis fails.

    Args:
        collection_name: Name of the collection

    Returns:
        List of field metadata dictionaries
    """
    fallback_fields = {
        "leads": [
            {"name": "name", "type": "string"},
            {"name": "email", "type": "string"},
            {"name": "linkedin_url", "type": "string"},
            {"name": "organization_links", "type": "array"},
            {"name": "connections", "type": "array"},
            {"name": "extracted_from_url", "type": "string"},
            {"name": "extracted_role", "type": "string"},
            {"name": "research_fields", "type": "array"},
            {"name": "source_article_doi", "type": "string"},
            {"name": "migrated_from", "type": "string"},
            {"name": "proxycurl_person_data", "type": "object"},
        ],
        "organizations": [
            {"name": "name", "type": "string"},
            {"name": "website_url", "type": "string"},
            {"name": "linkedin_url", "type": "string"},
            {"name": "organization_type", "type": "string"},
            {"name": "ror_id", "type": "string"},
            {"name": "canonical_name", "type": "string"},
            {"name": "name_variations", "type": "array"},
            {"name": "member_count", "type": "number"},
            {"name": "proxycurl_company_data", "type": "object"},
        ],
        "research_articles": [
            {"name": "doi", "type": "string"},
            {"name": "title", "type": "string"},
            {"name": "abstract", "type": "string"},
            {"name": "publication_date", "type": "string"},
            {"name": "journal", "type": "string"},
            {"name": "authors", "type": "array"},
            {"name": "retrieved_at", "type": "string"},
            {"name": "migrated_from", "type": "string"},
        ],
    }

    return fallback_fields.get(
        collection_name,
        [{"name": "name", "type": "string"}, {"name": "created_at", "type": "string"}],
    )


def _calculate_field_stats(
    collection, field: str, collection_name: str
) -> Optional[Dict[str, Any]]:
    """
    Calculate statistics for a specific field in a collection.

    Args:
        collection: MongoDB collection object
        field: Field name to analyze
        collection_name: Name of the collection for logging

    Returns:
        Dictionary with field statistics or None if field not found
    """
    try:
        # Check if field exists and has any non-null values
        field_exists_count = collection.count_documents(
            {field: {"$exists": True, "$ne": None}}
        )
        if field_exists_count == 0:
            return None

        # Calculate total count (documents with this field)
        total_count = field_exists_count

        # Use aggregation pipeline to calculate unique values and top values
        pipeline = [
            {"$match": {field: {"$exists": True, "$ne": None, "$ne": ""}}},
            {"$group": {"_id": f"${field}", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 100},  # Limit to top 100 values for performance
        ]

        unique_values = list(collection.aggregate(pipeline))
        unique_count = len(unique_values)

        # Format top values (limit to top 20 for frontend display)
        top_values = []
        for item in unique_values[:20]:
            value = item["_id"]
            count = item["count"]

            # Convert complex types to strings for JSON serialization
            if isinstance(value, (dict, list)):
                value = str(value)
            elif value is None:
                value = "null"

            top_values.append({"value": value, "count": count})

        stats = {
            "total_count": total_count,
            "unique_count": unique_count,
            "top_values": top_values,
        }

        logger.debug(
            f"Calculated stats for field '{field}' in {collection_name}: "
            f"total={total_count}, unique={unique_count}, top_values={len(top_values)}"
        )

        return stats

    except Exception as e:
        logger.error(
            f"Error calculating stats for field '{field}' in collection {collection_name}: {e}"
        )
        return None
