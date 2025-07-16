#!/usr/bin/env python3
"""
Stats Blueprint for the API

Provides simplified statistics endpoints for API-only architecture:
- GET /api/v1/stats - Get comprehensive pipeline statistics
- GET /api/v1/stats/summary - Get summary statistics
- GET /api/v1/stats/collections - Get collection-specific stats
- GET /api/v1/stats/trends - Get trending statistics

Simplified implementation for API-only architecture.
"""

import logging
import os
import sys
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from flask import Blueprint, jsonify

# Add project root to path for imports
project_root = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
sys.path.append(project_root)

from src.shared.config import config
from src.shared.mongo_handler import MongoHandler

logger = logging.getLogger(__name__)

# Create blueprint
stats_bp = Blueprint("stats", __name__)

# Initialize MongoDB handler
mongo_handler = None


def _get_mongo_handler() -> Optional[MongoHandler]:
    """Get MongoDB handler instance."""
    global mongo_handler
    if mongo_handler is None:
        try:
            mongo_handler = MongoHandler()
        except Exception as e:
            logger.error(f"Failed to initialize MongoDB handler: {e}")
            return None
    return mongo_handler


@stats_bp.route("", methods=["GET"])
def get_comprehensive_stats():
    """
    Get comprehensive pipeline statistics.

    Returns:
    {
        "success": true,
        "data": {
            "database_status": "connected",
            "calculated_at": "2023-12-01T12:00:00Z",
            "stats": {
                "total_researchers": 1234,
                "total_organizations": 456,
                "total_articles": 7890,
                "leads_with_email": 890,
                "missing_email_count": 344,
                "missing_email_percentage": 27.85,
                "data_completeness": {...},
                "pipeline_status": {...}
            }
        }
    }
    """
    try:
        mongo = _get_mongo_handler()
        if not mongo:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Database connection failed",
                        "code": "DATABASE_CONNECTION_ERROR",
                    }
                ),
                500,
            )

        stats = _calculate_pipeline_stats(mongo)

        return (
            jsonify(
                {"success": True, "data": stats, "retrieved_at": _get_iso_timestamp()}
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error calculating comprehensive stats: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to calculate statistics",
                    "message": str(e),
                    "code": "STATS_CALCULATION_ERROR",
                }
            ),
            500,
        )


@stats_bp.route("/summary", methods=["GET"])
def get_summary_stats():
    """
    Get summary statistics for quick dashboard overview.

    Returns:
    {
        "success": true,
        "data": {
            "total_researchers": 1234,
            "total_organizations": 456,
            "total_articles": 7890,
            "data_completeness_percentage": 72.5,
            "recent_activity": 45,
            "pipeline_health": "healthy"
        }
    }
    """
    try:
        mongo = _get_mongo_handler()
        if not mongo:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Database connection failed",
                        "code": "DATABASE_CONNECTION_ERROR",
                    }
                ),
                500,
            )

        summary_stats = _calculate_summary_stats(mongo)

        return (
            jsonify(
                {
                    "success": True,
                    "data": summary_stats,
                    "retrieved_at": _get_iso_timestamp(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error calculating summary stats: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to calculate summary statistics",
                    "message": str(e),
                    "code": "SUMMARY_STATS_ERROR",
                }
            ),
            500,
        )


@stats_bp.route("/collections", methods=["GET"])
def get_collection_stats():
    """
    Get statistics for each collection.

    Returns:
    {
        "success": true,
        "data": {
            "collections": {
                "leads": {
                    "total_documents": 1234,
                    "with_email": 890,
                    "with_linkedin": 567,
                    "last_updated": "2023-12-01T10:30:00Z"
                },
                "organizations": {
                    "total_documents": 456,
                    "with_ror_id": 234
                },
                "research_articles": {
                    "total_documents": 7890,
                    "recent_count": 45
                }
            }
        }
    }
    """
    try:
        mongo = _get_mongo_handler()
        if not mongo:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Database connection failed",
                        "code": "DATABASE_CONNECTION_ERROR",
                    }
                ),
                500,
            )

        collection_stats = _calculate_collection_stats(mongo)

        return (
            jsonify(
                {
                    "success": True,
                    "data": {"collections": collection_stats},
                    "retrieved_at": _get_iso_timestamp(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error calculating collection stats: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to calculate collection statistics",
                    "message": str(e),
                    "code": "COLLECTION_STATS_ERROR",
                }
            ),
            500,
        )


@stats_bp.route("/trends", methods=["GET"])
def get_trend_stats():
    """
    Get trending statistics over time.

    Returns:
    {
        "success": true,
        "data": {
            "trends": {
                "new_leads_last_7_days": 23,
                "new_organizations_last_7_days": 5,
                "articles_processed_last_7_days": 145,
                "enrichment_rate_last_30_days": 15.2
            },
            "period": "last_30_days"
        }
    }
    """
    try:
        mongo = _get_mongo_handler()
        if not mongo:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Database connection failed",
                        "code": "DATABASE_CONNECTION_ERROR",
                    }
                ),
                500,
            )

        trend_stats = _calculate_trend_stats(mongo)

        return (
            jsonify(
                {
                    "success": True,
                    "data": trend_stats,
                    "retrieved_at": _get_iso_timestamp(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error calculating trend stats: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to calculate trend statistics",
                    "message": str(e),
                    "code": "TREND_STATS_ERROR",
                }
            ),
            500,
        )


def _calculate_pipeline_stats(mongo: MongoHandler) -> Dict[str, Any]:
    """
    Calculate comprehensive pipeline statistics.

    Args:
        mongo: MongoDB handler instance

    Returns:
        Dictionary containing comprehensive statistics
    """
    try:
        # Get collection names from config
        collections = config.app.database.collections

        # Get collection instances
        leads_collection = mongo.db[collections.get("leads", "leads")]
        organizations_collection = mongo.db[
            collections.get("organizations", "organizations")
        ]
        articles_collection = mongo.db[
            collections.get("research_articles", "research_articles")
        ]

        # Calculate basic counts
        total_leads = leads_collection.count_documents({})
        total_organizations = organizations_collection.count_documents({})
        total_articles = articles_collection.count_documents({})

        # Calculate missing email statistics
        leads_with_email = leads_collection.count_documents(
            {"email": {"$exists": True, "$ne": None, "$ne": ""}}
        )
        missing_email_count = total_leads - leads_with_email
        missing_email_percentage = (
            (missing_email_count / total_leads * 100) if total_leads > 0 else 0
        )

        # Calculate leads with LinkedIn profiles
        leads_with_linkedin = leads_collection.count_documents(
            {"linkedin_url": {"$exists": True, "$ne": None, "$ne": ""}}
        )

        # Calculate leads with organization links
        leads_with_org_links = leads_collection.count_documents(
            {"organization_links": {"$exists": True, "$not": {"$size": 0}}}
        )

        # Calculate enriched leads (with ProxyCurl data)
        enriched_leads = leads_collection.count_documents(
            {"proxycurl_person_data": {"$exists": True}}
        )

        # Calculate recent articles (last 30 days)
        thirty_days_ago = datetime.now() - timedelta(days=30)
        recent_articles = articles_collection.count_documents(
            {"retrieved_at": {"$gte": thirty_days_ago.isoformat()}}
        )

        # Calculate data completeness scores
        completeness_stats = _calculate_data_completeness_stats(
            leads_collection, total_leads
        )

        # Calculate pipeline status summary
        pipeline_status = _calculate_pipeline_status_summary(mongo)

        # Compile final statistics
        stats = {
            "database_status": "connected",
            "calculated_at": _get_iso_timestamp(),
            "stats": {
                # Core counts
                "total_researchers": total_leads,
                "total_organizations": total_organizations,
                "total_articles": total_articles,
                # Email statistics
                "leads_with_email": leads_with_email,
                "missing_email_count": missing_email_count,
                "missing_email_percentage": round(missing_email_percentage, 2),
                # Quality metrics
                "leads_with_linkedin": leads_with_linkedin,
                "leads_with_org_links": leads_with_org_links,
                "enriched_leads": enriched_leads,
                # Recent activity
                "recent_articles": recent_articles,
                # Completeness
                "data_completeness": completeness_stats,
                # Pipeline status
                "pipeline_status": pipeline_status,
            },
        }

        return stats

    except Exception as e:
        logger.error(f"Error in _calculate_pipeline_stats: {e}")
        return {
            "database_status": "error",
            "calculated_at": _get_iso_timestamp(),
            "error": str(e),
            "stats": {},
        }


def _calculate_summary_stats(mongo: MongoHandler) -> Dict[str, Any]:
    """Calculate basic summary statistics for quick overview."""
    try:
        collections = config.app.database.collections

        leads_collection = mongo.db[collections.get("leads", "leads")]
        organizations_collection = mongo.db[
            collections.get("organizations", "organizations")
        ]
        articles_collection = mongo.db[
            collections.get("research_articles", "research_articles")
        ]

        total_leads = leads_collection.count_documents({})
        total_organizations = organizations_collection.count_documents({})
        total_articles = articles_collection.count_documents({})

        # Calculate overall data completeness
        completeness_stats = _calculate_data_completeness_stats(
            leads_collection, total_leads
        )
        overall_completeness = completeness_stats.get("overall_completeness", 0)

        # Recent activity (last 7 days)
        seven_days_ago = datetime.now() - timedelta(days=7)
        recent_activity = articles_collection.count_documents(
            {"retrieved_at": {"$gte": seven_days_ago.isoformat()}}
        )

        # Pipeline health (simplified check)
        pipeline_health = "healthy" if _test_mongo_connection(mongo) else "warning"

        return {
            "total_researchers": total_leads,
            "total_organizations": total_organizations,
            "total_articles": total_articles,
            "data_completeness_percentage": overall_completeness,
            "recent_activity": recent_activity,
            "pipeline_health": pipeline_health,
        }

    except Exception as e:
        logger.error(f"Error calculating summary stats: {e}")
        return {
            "total_researchers": 0,
            "total_organizations": 0,
            "total_articles": 0,
            "data_completeness_percentage": 0,
            "recent_activity": 0,
            "pipeline_health": "error",
        }


def _calculate_collection_stats(mongo: MongoHandler) -> Dict[str, Any]:
    """Calculate statistics for each collection."""
    try:
        collections = config.app.database.collections
        stats = {}

        # Leads statistics
        leads_collection = mongo.db[collections.get("leads", "leads")]
        total_leads = leads_collection.count_documents({})
        leads_with_email = leads_collection.count_documents(
            {"email": {"$exists": True, "$ne": None, "$ne": ""}}
        )
        leads_with_linkedin = leads_collection.count_documents(
            {"linkedin_url": {"$exists": True, "$ne": None, "$ne": ""}}
        )

        stats["leads"] = {
            "total_documents": total_leads,
            "with_email": leads_with_email,
            "with_linkedin": leads_with_linkedin,
            "email_percentage": (
                round((leads_with_email / total_leads * 100), 2)
                if total_leads > 0
                else 0
            ),
        }

        # Organizations statistics
        organizations_collection = mongo.db[
            collections.get("organizations", "organizations")
        ]
        total_orgs = organizations_collection.count_documents({})
        orgs_with_ror = organizations_collection.count_documents(
            {"ror_id": {"$exists": True, "$ne": None}}
        )

        stats["organizations"] = {
            "total_documents": total_orgs,
            "with_ror_id": orgs_with_ror,
            "ror_percentage": (
                round((orgs_with_ror / total_orgs * 100), 2) if total_orgs > 0 else 0
            ),
        }

        # Articles statistics
        articles_collection = mongo.db[
            collections.get("research_articles", "research_articles")
        ]
        total_articles = articles_collection.count_documents({})

        # Recent articles (last 30 days)
        thirty_days_ago = datetime.now() - timedelta(days=30)
        recent_articles = articles_collection.count_documents(
            {"retrieved_at": {"$gte": thirty_days_ago.isoformat()}}
        )

        stats["research_articles"] = {
            "total_documents": total_articles,
            "recent_count": recent_articles,
        }

        return stats

    except Exception as e:
        logger.error(f"Error calculating collection stats: {e}")
        return {}


def _calculate_trend_stats(mongo: MongoHandler) -> Dict[str, Any]:
    """Calculate trending statistics over time."""
    try:
        # Simplified implementation - would require timestamp tracking for real trends
        return {
            "trends": {
                "new_leads_last_7_days": 0,  # Would require created_at tracking
                "new_organizations_last_7_days": 0,
                "articles_processed_last_7_days": 0,
                "enrichment_rate_last_30_days": 0.0,
            },
            "period": "last_30_days",
            "note": "Trend tracking requires creation date fields in collections",
        }

    except Exception as e:
        logger.error(f"Error calculating trend stats: {e}")
        return {}


def _calculate_data_completeness_stats(
    leads_collection, total_leads: int
) -> Dict[str, Any]:
    """Calculate data completeness statistics for leads."""
    try:
        if total_leads == 0:
            return {
                "total_leads": 0,
                "email_completeness": 0,
                "linkedin_completeness": 0,
                "organization_completeness": 0,
                "overall_completeness": 0,
            }

        # Calculate field completeness
        email_complete = leads_collection.count_documents(
            {"email": {"$exists": True, "$ne": None, "$ne": ""}}
        )

        linkedin_complete = leads_collection.count_documents(
            {"linkedin_url": {"$exists": True, "$ne": None, "$ne": ""}}
        )

        org_complete = leads_collection.count_documents(
            {"organization_links": {"$exists": True, "$not": {"$size": 0}}}
        )

        # Calculate percentages
        email_completeness = round((email_complete / total_leads) * 100, 2)
        linkedin_completeness = round((linkedin_complete / total_leads) * 100, 2)
        org_completeness = round((org_complete / total_leads) * 100, 2)

        # Calculate overall completeness (average of key fields)
        overall_completeness = round(
            (email_completeness + linkedin_completeness + org_completeness) / 3, 2
        )

        return {
            "total_leads": total_leads,
            "email_completeness": email_completeness,
            "linkedin_completeness": linkedin_completeness,
            "organization_completeness": org_completeness,
            "overall_completeness": overall_completeness,
        }

    except Exception as e:
        logger.error(f"Error calculating data completeness stats: {e}")
        return {
            "total_leads": 0,
            "email_completeness": 0,
            "linkedin_completeness": 0,
            "organization_completeness": 0,
            "overall_completeness": 0,
        }


def _calculate_pipeline_status_summary(mongo: MongoHandler) -> Dict[str, Any]:
    """Calculate pipeline status summary."""
    try:
        db_connected = _test_mongo_connection(mongo)
        collections_count = len(config.app.database.collections)

        status_summary = {
            "database_connected": db_connected,
            "collections_available": collections_count,
            "last_updated": _get_iso_timestamp(),
            "pipeline_health": "healthy" if db_connected else "warning",
        }

        return status_summary

    except Exception as e:
        logger.error(f"Error calculating pipeline status: {e}")
        return {
            "database_connected": False,
            "collections_available": 0,
            "last_updated": _get_iso_timestamp(),
            "pipeline_health": "error",
        }


def _test_mongo_connection(mongo: MongoHandler) -> bool:
    """Test MongoDB connection."""
    try:
        # Simple test - try to list collections
        mongo.db.list_collection_names()
        return True
    except Exception as e:
        logger.error(f"MongoDB connection test failed: {e}")
        return False


def _get_iso_timestamp() -> str:
    """Get current timestamp in ISO format."""
    return datetime.utcnow().isoformat() + "Z"
