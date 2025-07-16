#!/usr/bin/env python3
"""
Configuration Blueprint for the API

Handles configuration management endpoints:
- GET /api/v1/config - Get all configuration settings
- PUT /api/v1/config - Update configuration settings

Simplified implementation for API-only architecture.
"""

import logging
import os
import sys
from datetime import datetime
from typing import Any, Dict, List

from flask import Blueprint, jsonify, request

# Add project root to path for imports
project_root = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
sys.path.append(project_root)

from src.shared.config import config

logger = logging.getLogger(__name__)

# Create blueprint
config_bp = Blueprint("config", __name__)


@config_bp.route("", methods=["GET"])
def get_config():
    """
    Get all configuration settings.

    Returns:
    {
        "success": true,
        "config": {
            "environment_variables": {...},
            "application_config": {...}
        },
        "retrieved_at": "2023-12-01T12:00:00Z"
    }
    """
    try:
        # Load configuration data using consolidated config
        config_data = {
            "environment_variables": {
                "database": {
                    "MONGO_URI": {
                        "display_value": "[CONFIGURED]",
                        "data_type": "string",
                        "is_sensitive": True,
                    }
                },
                "api_keys": {
                    "GOOGLE_API_KEY": {
                        "display_value": "[CONFIGURED]"
                        if config.env.google_api_key
                        else "[NOT SET]",
                        "data_type": "string",
                        "is_sensitive": True,
                    },
                    "PROXYCURL_API_KEY": {
                        "display_value": "[CONFIGURED]"
                        if config.env.proxycurl_api_key
                        else "[NOT SET]",
                        "data_type": "string",
                        "is_sensitive": True,
                    },
                },
            },
            "application_config": {
                "database": config.app.database.model_dump(),
                "scrapers": config.app.scrapers.model_dump(),
                "api": config.app.api.model_dump(),
                "feature_flags": config.app.feature_flags.model_dump(),
                "scoring": config.app.scoring.model_dump(),
            },
        }

        # Return configuration in API format
        return (
            jsonify(
                {
                    "success": True,
                    "config": config_data,
                    "retrieved_at": _get_iso_timestamp(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error retrieving configuration: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve configuration",
                    "message": str(e),
                    "code": "CONFIG_RETRIEVAL_ERROR",
                }
            ),
            500,
        )


@config_bp.route("", methods=["PUT"])
def update_config():
    """
    Update configuration settings.

    Note: In this simplified API-only version, configuration updates
    are read-only. This endpoint validates the request but doesn't
    persist changes.

    Returns:
    {
        "success": true,
        "message": "Configuration validated (read-only mode)",
        "updated_at": "2023-12-01T12:00:00Z"
    }
    """
    try:
        # Get request data
        data = request.get_json()

        if not data:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Request body must be JSON",
                        "code": "INVALID_REQUEST",
                    }
                ),
                400,
            )

        # Validate configuration data structure
        validation_result = _validate_config_update(data)
        if not validation_result["valid"]:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Invalid configuration data",
                        "validation_errors": validation_result["errors"],
                        "code": "VALIDATION_ERROR",
                    }
                ),
                400,
            )

        logger.info("Configuration update validated (read-only mode)")
        return (
            jsonify(
                {
                    "success": True,
                    "message": "Configuration validated (read-only mode)",
                    "note": "Changes not persisted in API-only architecture",
                    "updated_at": _get_iso_timestamp(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error validating configuration: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to validate configuration",
                    "message": str(e),
                    "code": "CONFIG_UPDATE_ERROR",
                }
            ),
            500,
        )


@config_bp.route("/configuration", methods=["GET"])
def get_configuration():
    """
    Get comprehensive application configuration for frontend.

    Returns all relevant configuration parameters from environment variables,
    configuration files, and system settings. Sensitive information is filtered out.

    Returns:
    {
        "version": "1.0.0",
        "apiEndpoints": {...},
        "featureFlags": {...},
        "environment_variables": {...},
        "application_config": {...},
        "system_info": {...}
    }
    """
    try:
        # Get base URL from request
        base_url = request.host_url.rstrip("/")
        api_base = f"{base_url}/api/v1"

        # Create comprehensive configuration response
        comprehensive_config = {
            "version": "1.0.0",
            "apiEndpoints": {
                "leads": f"{api_base}/leads",
                "organizations": f"{api_base}/organizations",
                "articles": f"{api_base}/articles",
                "analytics": f"{api_base}/analysis",
                "config": f"{api_base}/configuration",
                "stats": f"{api_base}/stats",
                "health": f"{api_base}/health",
                "pipelines": f"{api_base}/pipelines",
                "tasks": f"{api_base}/tasks",
                "events": f"{api_base}/events",
                "data": f"{api_base}/data",
            },
            "featureFlags": _get_feature_flags(),
            "environment_variables": {
                "database_configured": bool(config.env.mongo_uri),
                "api_keys_configured": {
                    "google": bool(config.env.google_api_key),
                    "proxycurl": bool(config.env.proxycurl_api_key),
                },
            },
            "application_config": {
                "database": {
                    "name": config.app.database.name,
                    "collections": list(config.app.database.collections.keys()),
                },
                "scrapers": {
                    "user_agent": config.app.scrapers.shared.user_agent,
                    "requests_timeout_seconds": config.app.scrapers.shared.requests_timeout_seconds,
                    "retry_max_attempts": config.app.scrapers.shared.retry_max_attempts,
                },
                "api": config.app.api.model_dump(),
                "feature_flags": config.app.feature_flags.model_dump(),
            },
            "system_info": {
                "mongodb_collections": _get_mongodb_collection_info(),
                "api_endpoints_count": len(_get_all_api_endpoints()),
                "configuration_last_updated": _get_iso_timestamp(),
            },
        }

        logger.info("Comprehensive configuration retrieved successfully")
        return jsonify(comprehensive_config), 200

    except Exception as e:
        logger.error(f"Error retrieving comprehensive configuration: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve comprehensive configuration",
                    "message": str(e),
                    "code": "COMPREHENSIVE_CONFIG_ERROR",
                }
            ),
            500,
        )


def _validate_config_update(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate configuration update data.

    Args:
        data: Configuration data to validate

    Returns:
        Dictionary with validation results
    """
    validation_result = {"valid": True, "errors": [], "details": {}}

    try:
        # Validate structure
        allowed_sections = ["environment_variables", "application_config"]

        for section_name, section_data in data.items():
            if section_name not in allowed_sections:
                validation_result["errors"].append(
                    f"Unknown configuration section: {section_name}"
                )
                validation_result["valid"] = False
                continue

            if not isinstance(section_data, dict):
                validation_result["errors"].append(
                    f"Section '{section_name}' must be an object"
                )
                validation_result["valid"] = False
                continue

            # Section-specific validation would go here
            validation_result["details"][section_name] = {"valid": True, "errors": []}

    except Exception as e:
        validation_result["valid"] = False
        validation_result["errors"].append(f"Validation error: {str(e)}")

    return validation_result


def _get_feature_flags() -> Dict[str, bool]:
    """
    Get current feature flags from configuration.

    Returns:
        Dictionary of feature flags
    """
    try:
        return config.app.feature_flags.model_dump()
    except Exception as e:
        logger.warning(f"Error loading feature flags, using defaults: {e}")
        # Return safe defaults
        return {
            "profile_discovery": True,
            "connection_detection": True,
            "proxycurl_enrichment": True,
            "organization_linking": True,
        }


def _get_mongodb_collection_info() -> Dict[str, Any]:
    """
    Get MongoDB collection information.

    Returns:
        Dictionary with collection information
    """
    try:
        collections_info = {
            "active_collections": dict(config.app.database.collections),
            "database_name": config.app.database.name,
        }

        return collections_info

    except Exception as e:
        logger.warning(f"Error getting MongoDB collection info: {e}")
        return {
            "active_collections": {},
            "database_name": "unknown",
            "error": "Could not retrieve collection information",
        }


def _get_all_api_endpoints() -> List[str]:
    """
    Get list of all available API endpoints.

    Returns:
        List of API endpoint paths
    """
    try:
        # Return list of known API endpoints
        endpoints = [
            "/api/v1/auth",
            "/api/v1/config",
            "/api/v1/configuration",
            "/api/v1/leads",
            "/api/v1/organizations",
            "/api/v1/articles",
            "/api/v1/analysis",
            "/api/v1/stats",
            "/api/v1/health",
            "/api/v1/pipelines",
            "/api/v1/tasks",
            "/api/v1/events",
            "/api/v1/data",
        ]

        return endpoints

    except Exception as e:
        logger.warning(f"Error getting API endpoints: {e}")
        return []


def _get_iso_timestamp() -> str:
    """Get current timestamp in ISO format."""
    return datetime.utcnow().isoformat() + "Z"
