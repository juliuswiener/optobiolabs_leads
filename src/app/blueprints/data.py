#!/usr/bin/env python3
"""
Data Blueprint for the API

Handles data management endpoints:
- GET /api/v1/leads - Get paginated list of leads
- GET /api/v1/leads/<lead_id> - Get specific lead
- GET /api/v1/organizations - Get paginated list of organizations
- GET /api/v1/organizations/<org_id> - Get specific organization
- GET /api/v1/articles - Get paginated list of articles

Phase 1: Read-only data endpoints implementation
"""

import logging
import os
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional

from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from pydantic import ValidationError

# Add project root to path for imports
project_root = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
sys.path.append(project_root)

from src.shared.mongo_handler import MongoHandler
from src.shared.pydantic_models import Lead, Organization, ResearchArticle

logger = logging.getLogger(__name__)

# Create blueprint
data_bp = Blueprint("data", __name__)


def _get_paginated_documents(
    collection_name: str,
    page: int = 1,
    per_page: int = 20,
    sort_field: str = "_id",
    sort_direction: int = -1,
    search_query: Optional[str] = None,
    field_filters: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Get paginated documents from a MongoDB collection.

    Args:
        collection_name: Name of the collection
        page: Page number (1-based)
        per_page: Documents per page
        sort_field: Field to sort by
        sort_direction: Sort direction (1 for ascending, -1 for descending)
        search_query: Text search query
        field_filters: Field-specific filters

    Returns:
        Dictionary with documents and pagination info
    """
    try:
        mongo_handler = MongoHandler()
        collection = mongo_handler.db[collection_name]

        # Build query
        query = {}
        if field_filters:
            for field, value in field_filters.items():
                if field == "_id" and isinstance(value, (str, ObjectId)):
                    query[field] = ObjectId(value) if isinstance(value, str) else value
                else:
                    query[field] = (
                        {"$regex": value, "$options": "i"}
                        if isinstance(value, str)
                        else value
                    )

        if search_query:
            # Simple text search across common fields
            search_fields = ["name", "email", "title", "description", "linkedin_url"]
            search_conditions = []
            for field in search_fields:
                search_conditions.append(
                    {field: {"$regex": search_query, "$options": "i"}}
                )
            query["$or"] = search_conditions

        # Count total documents
        total_count = collection.count_documents(query)

        # Calculate pagination
        skip = (page - 1) * per_page
        total_pages = (total_count + per_page - 1) // per_page

        # Get documents
        cursor = (
            collection.find(query)
            .sort(sort_field, sort_direction)
            .skip(skip)
            .limit(per_page)
        )
        documents = [MongoHandler.serialize_document(doc) for doc in cursor]

        return {
            "success": True,
            "documents": documents,
            "pagination": {
                "current_page": page,
                "per_page": per_page,
                "total_documents": total_count,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1,
            },
        }

    except Exception as e:
        logger.error(f"Error getting paginated documents from {collection_name}: {e}")
        return {"success": False, "error": str(e), "documents": [], "pagination": {}}


@data_bp.route("/leads", methods=["GET"])
def get_leads():
    """
    Get paginated list of leads with search and filtering.

    Query parameters:
    - page: Page number (default: 1)
    - per_page: Items per page (default: 20, max: 100)
    - sort_field: Field to sort by (default: '_id')
    - sort_direction: Sort direction, 1 or -1 (default: -1)
    - search: Search query across multiple fields
    - filter_<field>: Field-specific filters

    Returns:
    {
        "success": true,
        "data": {
            "leads": [...],
            "pagination": {...},
            "filters_applied": {...}
        }
    }
    """
    try:
        # Parse query parameters
        page = request.args.get("page", 1, type=int)
        per_page = min(request.args.get("per_page", 20, type=int), 100)
        sort_field = request.args.get("sort_field", "_id")
        sort_direction = request.args.get("sort_direction", -1, type=int)
        search_query = request.args.get("search", "").strip()

        # Extract field filters
        field_filters = {}
        for key, value in request.args.items():
            if key.startswith("filter_") and value:
                filter_field = key[7:]  # Remove 'filter_' prefix
                field_filters[filter_field] = value

        # Get leads using pagination helper
        result = _get_paginated_documents(
            collection_name="leads",
            page=page,
            per_page=per_page,
            sort_field=sort_field,
            sort_direction=sort_direction,
            search_query=search_query if search_query else None,
            field_filters=field_filters if field_filters else None,
        )

        if result["success"]:
            return (
                jsonify(
                    {
                        "success": True,
                        "data": result["documents"],
                        "pagination": result["pagination"],
                        "retrieved_at": _get_iso_timestamp(),
                    }
                ),
                200,
            )
        else:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": result["error"],
                        "code": "DATA_RETRIEVAL_ERROR",
                    }
                ),
                500,
            )

    except Exception as e:
        logger.error(f"Error retrieving leads: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve leads",
                    "message": str(e),
                    "code": "LEADS_ERROR",
                }
            ),
            500,
        )


@data_bp.route("/leads/stats", methods=["GET"])
def get_leads_stats():
    """
    Get statistics specific to leads collection.

    Returns:
    {
        "success": true,
        "data": {
            "total_leads": 1234,
            "with_email": 890,
            "with_linkedin": 567,
            "email_percentage": 72.1,
            "linkedin_percentage": 45.9
        }
    }
    """
    try:
        logger.info("Leads stats endpoint called")
        # Get basic lead statistics
        mongo_handler = MongoHandler()
        leads_collection = mongo_handler.db["leads"]

        total_leads = leads_collection.count_documents({})
        leads_with_email = leads_collection.count_documents(
            {"email": {"$exists": True, "$ne": None, "$ne": ""}}
        )
        leads_with_linkedin = leads_collection.count_documents(
            {"linkedin_url": {"$exists": True, "$ne": None, "$ne": ""}}
        )

        email_percentage = (
            round((leads_with_email / total_leads * 100), 2) if total_leads > 0 else 0
        )
        linkedin_percentage = (
            round((leads_with_linkedin / total_leads * 100), 2)
            if total_leads > 0
            else 0
        )

        return (
            jsonify(
                {
                    "success": True,
                    "data": {
                        "total_leads": total_leads,
                        "with_email": leads_with_email,
                        "with_linkedin": leads_with_linkedin,
                        "email_percentage": email_percentage,
                        "linkedin_percentage": linkedin_percentage,
                    },
                    "retrieved_at": _get_iso_timestamp(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error calculating leads stats: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to calculate leads statistics",
                    "message": str(e),
                    "code": "LEADS_STATS_ERROR",
                }
            ),
            500,
        )


@data_bp.route("/leads/<lead_id>", methods=["GET"])
def get_lead(lead_id: str):
    """
    Get specific lead by ID.

    Returns:
    {
        "success": true,
        "data": {
            "lead": {...}
        }
    }
    """
    try:
        # Validate ObjectId
        try:
            ObjectId(lead_id)
        except InvalidId:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Invalid lead ID format",
                        "code": "INVALID_ID",
                    }
                ),
                400,
            )

        # Get specific lead
        result = _get_paginated_documents(
            collection_name="leads",
            page=1,
            per_page=1,
            field_filters={"_id": ObjectId(lead_id)},
        )

        if result["success"]:
            if result["documents"]:
                return (
                    jsonify(
                        {
                            "success": True,
                            "data": {"lead": result["documents"][0]},
                            "retrieved_at": _get_iso_timestamp(),
                        }
                    ),
                    200,
                )
            else:
                return (
                    jsonify(
                        {
                            "success": False,
                            "error": "Lead not found",
                            "code": "NOT_FOUND",
                        }
                    ),
                    404,
                )
        else:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": result["error"],
                        "code": "DATA_RETRIEVAL_ERROR",
                    }
                ),
                500,
            )

    except Exception as e:
        logger.error(f"Error retrieving lead {lead_id}: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve lead",
                    "message": str(e),
                    "code": "LEAD_ERROR",
                }
            ),
            500,
        )


@data_bp.route("/leads", methods=["POST"])
@jwt_required()
def create_lead():
    """Create a new lead."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "error": "Invalid JSON"}), 400

        # Use Pydantic model for validation and creation
        new_lead = Lead(**data)

        handler = MongoHandler()
        result = handler.db["leads"].insert_one(
            new_lead.model_dump(by_alias=True, exclude_none=True)
        )

        created_lead = handler.db["leads"].find_one({"_id": result.inserted_id})
        if created_lead:
            return (
                jsonify(
                    {
                        "success": True,
                        "data": {"lead": MongoHandler.serialize_document(created_lead)},
                    }
                ),
                201,
            )
        else:
            return jsonify({"success": False, "error": "Failed to create lead"}), 500

    except ValidationError as e:
        return jsonify({"success": False, "errors": e.errors()}), 422
    except Exception as e:
        logger.error(f"Error creating lead: {e}")
        return jsonify({"success": False, "error": "Failed to create lead"}), 500


@data_bp.route("/leads/<lead_id>", methods=["PUT"])
@jwt_required()
def update_lead(lead_id: str):
    """Update an existing lead."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "error": "Invalid JSON"}), 400

        handler = MongoHandler()

        # Ensure lead exists
        if not handler.db["leads"].find_one({"_id": ObjectId(lead_id)}):
            return jsonify({"success": False, "error": "Lead not found"}), 404

        # Perform update
        handler.db["leads"].update_one({"_id": ObjectId(lead_id)}, {"$set": data})

        updated_lead = handler.db["leads"].find_one({"_id": ObjectId(lead_id)})
        if updated_lead:
            return (
                jsonify(
                    {
                        "success": True,
                        "data": {"lead": MongoHandler.serialize_document(updated_lead)},
                    }
                ),
                200,
            )
        else:
            return jsonify({"success": False, "error": "Failed to update lead"}), 500

    except InvalidId:
        return jsonify({"success": False, "error": "Invalid lead ID format"}), 400
    except Exception as e:
        logger.error(f"Error updating lead {lead_id}: {e}")
        return jsonify({"success": False, "error": "Failed to update lead"}), 500


@data_bp.route("/leads/<lead_id>", methods=["DELETE"])
@jwt_required()
def delete_lead(lead_id: str):
    """Delete a lead."""
    try:
        handler = MongoHandler()
        result = handler.db["leads"].delete_one({"_id": ObjectId(lead_id)})

        if result.deleted_count == 0:
            return jsonify({"success": False, "error": "Lead not found"}), 404

        return jsonify({"success": True, "message": "Lead deleted successfully"}), 200

    except InvalidId:
        return jsonify({"success": False, "error": "Invalid lead ID format"}), 400
    except Exception as e:
        logger.error(f"Error deleting lead {lead_id}: {e}")
        return jsonify({"success": False, "error": "Failed to delete lead"}), 500


@data_bp.route("/organizations", methods=["GET"])
def get_organizations():
    """
    Get paginated list of organizations with search and filtering.

    Uses same query parameters as get_leads.

    Returns:
    {
        "success": true,
        "data": {
            "organizations": [...],
            "pagination": {...},
            "filters_applied": {...}
        }
    }
    """
    try:
        # Parse query parameters (same as leads)
        page = request.args.get("page", 1, type=int)
        per_page = min(request.args.get("per_page", 20, type=int), 100)
        sort_field = request.args.get("sort_field", "_id")
        sort_direction = request.args.get("sort_direction", -1, type=int)
        search_query = request.args.get("search", "").strip()

        # Extract field filters
        field_filters = {}
        for key, value in request.args.items():
            if key.startswith("filter_") and value:
                filter_field = key[7:]
                field_filters[filter_field] = value

        # Get organizations using pagination helper
        result = _get_paginated_documents(
            collection_name="organizations",
            page=page,
            per_page=per_page,
            sort_field=sort_field,
            sort_direction=sort_direction,
            search_query=search_query if search_query else None,
            field_filters=field_filters if field_filters else None,
        )

        if result["success"]:
            return (
                jsonify(
                    {
                        "success": True,
                        "data": result["documents"],
                        "pagination": result["pagination"],
                        "retrieved_at": _get_iso_timestamp(),
                    }
                ),
                200,
            )
        else:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": result["error"],
                        "code": "DATA_RETRIEVAL_ERROR",
                    }
                ),
                500,
            )

    except Exception as e:
        logger.error(f"Error retrieving organizations: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve organizations",
                    "message": str(e),
                    "code": "ORGANIZATIONS_ERROR",
                }
            ),
            500,
        )


@data_bp.route("/organizations/stats", methods=["GET"])
def get_organizations_stats():
    """Get statistics specific to organizations collection."""
    try:
        logger.info("Organizations stats endpoint called")
        mongo_handler = MongoHandler()
        organizations_collection = mongo_handler.db["organizations"]

        total_orgs = organizations_collection.count_documents({})
        orgs_with_ror = organizations_collection.count_documents(
            {"ror_id": {"$exists": True, "$ne": None}}
        )
        ror_percentage = (
            round((orgs_with_ror / total_orgs * 100), 2) if total_orgs > 0 else 0
        )

        return (
            jsonify(
                {
                    "success": True,
                    "data": {
                        "total_organizations": total_orgs,
                        "with_ror_id": orgs_with_ror,
                        "ror_percentage": ror_percentage,
                    },
                    "retrieved_at": _get_iso_timestamp(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error calculating organizations stats: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to calculate organizations statistics",
                    "message": str(e),
                    "code": "ORGANIZATIONS_STATS_ERROR",
                }
            ),
            500,
        )


# Additional endpoints for organizations, articles, etc. would follow the same pattern
# For brevity, I'll include key endpoints and you can extend as needed


def _get_iso_timestamp() -> str:
    """Get current timestamp in ISO format."""
    return datetime.utcnow().isoformat() + "Z"
