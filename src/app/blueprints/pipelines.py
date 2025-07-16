#!/usr/bin/env python3
"""
Pipelines Blueprint for the API

Provides simplified pipeline management endpoints for API-only architecture:
- GET /api/v1/pipelines - Get available pipelines/scripts
- POST /api/v1/pipelines/run - Start pipeline execution (simplified)
- GET /api/v1/pipelines/status - Get execution status
- GET /api/v1/pipelines/status/<task_id> - Get specific execution status
- POST /api/v1/pipelines/stop/<task_id> - Stop execution

Simplified implementation for API-only architecture.
"""

import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, request

logger = logging.getLogger(__name__)

# Create blueprint
pipelines_bp = Blueprint("pipelines", __name__)

# In-memory storage for demo purposes (would be replaced with persistent storage)
_active_executions: Dict[str, Dict[str, Any]] = {}
_execution_history: List[Dict[str, Any]] = []


@pipelines_bp.route("", methods=["GET"])
def get_available_pipelines():
    """
    Get list of available pipelines and scripts.

    Returns:
    {
        "success": true,
        "data": {
            "components": {
                "scrapers": [...],
                "pipelines": [...],
                "analysis": [...]
            },
            "standalone": {
                "data_processing": [...]
            }
        }
    }
    """
    try:
        # Return available pipeline configurations
        available_pipelines = {
            "components": {
                "scrapers": [
                    {
                        "id": "pubmed",
                        "name": "PubMed Scraper",
                        "description": "Scrape research articles from PubMed",
                        "estimated_time": "10-30 minutes",
                        "status": "available",
                    },
                    {
                        "id": "arxiv",
                        "name": "ArXiv Scraper",
                        "description": "Scrape research articles from ArXiv",
                        "estimated_time": "5-15 minutes",
                        "status": "available",
                    },
                ],
                "pipelines": [
                    {
                        "id": "lead_generation",
                        "name": "Lead Generation Pipeline",
                        "description": "Complete lead generation pipeline",
                        "estimated_time": "30-60 minutes",
                        "status": "available",
                    },
                    {
                        "id": "data_enrichment",
                        "name": "Data Enrichment Pipeline",
                        "description": "Enrich existing leads with additional data",
                        "estimated_time": "15-30 minutes",
                        "status": "available",
                    },
                ],
                "analysis": [
                    {
                        "id": "profile_analysis",
                        "name": "Profile Analysis",
                        "description": "Analyze researcher profiles",
                        "estimated_time": "5-10 minutes",
                        "status": "available",
                    }
                ],
            },
            "standalone": {
                "data_processing": [
                    {
                        "id": "data_cleanup",
                        "name": "Data Cleanup",
                        "description": "Clean and normalize database records",
                        "estimated_time": "10-20 minutes",
                        "status": "available",
                    }
                ]
            },
        }

        return (
            jsonify(
                {
                    "success": True,
                    "data": available_pipelines,
                    "retrieved_at": _get_iso_timestamp(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error retrieving available pipelines: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve available pipelines",
                    "message": str(e),
                    "code": "PIPELINES_RETRIEVAL_ERROR",
                }
            ),
            500,
        )


@pipelines_bp.route("/run", methods=["POST"])
def run_pipeline():
    """
    Start pipeline execution (simplified for API-only architecture).

    Expects JSON body:
    {
        "script_type": "component" | "standalone",
        "script_id": "arxiv" | "pubmed" | "data_cleanup" | etc,
        "mode": "optional_mode_for_standalone_scripts",
        "parameters": {
            "max_results": 50,
            "max_age_months": 6,
            "query": "machine learning"
        }
    }

    Returns:
    {
        "success": true,
        "execution_id": "component_arxiv_1234567890",
        "script_name": "Arxiv Scraper",
        "estimated_time": "5-15 minutes",
        "status": "running",
        "started_at": "2023-12-01T12:00:00Z"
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

        script_type = data.get("script_type")
        script_id = data.get("script_id")
        mode = data.get("mode")
        parameters = data.get("parameters", {})

        # Validate required fields
        if not script_type or not script_id:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "script_type and script_id are required",
                        "code": "MISSING_PARAMETERS",
                    }
                ),
                400,
            )

        if script_type not in ["component", "standalone"]:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": 'script_type must be "component" or "standalone"',
                        "code": "INVALID_SCRIPT_TYPE",
                    }
                ),
                400,
            )

        # Generate execution ID and create execution record
        execution_id = f"{script_type}_{script_id}_{int(datetime.utcnow().timestamp())}"
        start_time = _get_iso_timestamp()

        # Get script configuration
        script_config = _get_script_config(script_type, script_id)
        if not script_config:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": f"Unknown script: {script_type}/{script_id}",
                        "code": "INVALID_SCRIPT",
                    }
                ),
                400,
            )

        # Create execution record
        execution_record = {
            "execution_id": execution_id,
            "script_type": script_type,
            "script_id": script_id,
            "script_name": script_config["name"],
            "mode": mode,
            "parameters": parameters,
            "status": "running",
            "start_time": start_time,
            "estimated_time": script_config["estimated_time"],
            "progress": 0,
            "is_active": True,
        }

        # Store in active executions (simplified - would use persistent storage in production)
        _active_executions[execution_id] = execution_record

        logger.info(f"Pipeline execution started: {execution_id}")
        if parameters:
            logger.info(f"With parameters: {parameters}")
        return (
            jsonify(
                {
                    "success": True,
                    "execution_id": execution_id,
                    "script_name": script_config["name"],
                    "estimated_time": script_config["estimated_time"],
                    "status": "running",
                    "started_at": start_time,
                    "parameters": parameters,
                    "message": "Pipeline execution started (API-only mode - no actual processing)",
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error starting pipeline execution: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to start pipeline execution",
                    "message": str(e),
                    "code": "PIPELINE_START_ERROR",
                }
            ),
            500,
        )


@pipelines_bp.route("/status", methods=["GET"])
def get_execution_status():
    """
    Get status of all running and recent pipeline executions.

    Returns:
    {
        "success": true,
        "data": {
            "active_executions": [...],
            "recent_history": [...],
            "total_active": 2,
            "total_history": 10
        }
    }
    """
    try:
        # Return current execution status
        status_data = {
            "active_executions": list(_active_executions.values()),
            "recent_history": _execution_history[-10:],  # Last 10 executions
            "total_active": len(_active_executions),
            "total_history": len(_execution_history),
        }

        return (
            jsonify(
                {
                    "success": True,
                    "data": status_data,
                    "retrieved_at": _get_iso_timestamp(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error retrieving execution status: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve execution status",
                    "message": str(e),
                    "code": "STATUS_ERROR",
                }
            ),
            500,
        )


@pipelines_bp.route("/status/<execution_id>", methods=["GET"])
def get_specific_execution_status(execution_id: str):
    """
    Get status of a specific pipeline execution.

    Returns:
    {
        "success": true,
        "data": {
            "execution_id": "component_arxiv_1234567890",
            "script_name": "Arxiv Scraper",
            "status": "running" | "completed" | "failed" | "stopped",
            "start_time": "2023-12-01T12:00:00Z",
            "end_time": "2023-12-01T12:15:00Z",
            "duration": 900.5,
            "progress": 75,
            "is_active": false
        }
    }
    """
    try:
        # Check active executions first
        if execution_id in _active_executions:
            execution_data = _active_executions[execution_id].copy()
            return (
                jsonify(
                    {
                        "success": True,
                        "data": execution_data,
                        "retrieved_at": _get_iso_timestamp(),
                    }
                ),
                200,
            )

        # Check execution history
        for execution in _execution_history:
            if execution["execution_id"] == execution_id:
                return (
                    jsonify(
                        {
                            "success": True,
                            "data": execution,
                            "retrieved_at": _get_iso_timestamp(),
                        }
                    ),
                    200,
                )

        # Execution not found
        return (
            jsonify(
                {
                    "success": False,
                    "error": f"Execution {execution_id} not found",
                    "code": "NOT_FOUND",
                }
            ),
            404,
        )

    except Exception as e:
        logger.error(f"Error retrieving execution status for {execution_id}: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve execution status",
                    "message": str(e),
                    "code": "EXECUTION_STATUS_ERROR",
                }
            ),
            500,
        )


@pipelines_bp.route("/stop/<execution_id>", methods=["POST"])
def stop_execution(execution_id: str):
    """
    Stop a running pipeline execution.

    Returns:
    {
        "success": true,
        "message": "Execution stopped successfully",
        "execution_id": "component_arxiv_1234567890",
        "stopped_at": "2023-12-01T12:05:00Z"
    }
    """
    try:
        if execution_id not in _active_executions:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": f"Execution {execution_id} not found or not running",
                        "execution_id": execution_id,
                        "code": "NOT_FOUND",
                    }
                ),
                404,
            )

        # Move execution to history with stopped status
        execution = _active_executions.pop(execution_id)
        execution.update(
            {"status": "stopped", "end_time": _get_iso_timestamp(), "is_active": False}
        )
        _execution_history.append(execution)

        logger.info(f"Pipeline execution stopped: {execution_id}")
        return (
            jsonify(
                {
                    "success": True,
                    "message": "Execution stopped successfully",
                    "execution_id": execution_id,
                    "stopped_at": _get_iso_timestamp(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error stopping execution {execution_id}: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to stop execution",
                    "message": str(e),
                    "execution_id": execution_id,
                    "code": "EXECUTION_STOP_ERROR",
                }
            ),
            500,
        )


@pipelines_bp.route("/validate", methods=["POST"])
def validate_pipeline_request():
    """
    Validate a pipeline execution request without actually running it.

    Expects same JSON body as /run endpoint:
    {
        "script_type": "component" | "standalone",
        "script_id": "arxiv" | "pubmed" | etc,
        "parameters": {
            "max_results": 50,
            "max_age_months": 6
        }
    }

    Returns:
    {
        "success": true,
        "valid": true,
        "script_config": {
            "name": "Arxiv Scraper",
            "description": "...",
            "estimated_time": "5-15 minutes"
        },
        "parameters_accepted": {...}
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

        script_type = data.get("script_type")
        script_id = data.get("script_id")
        parameters = data.get("parameters", {})

        # Validate script exists
        script_config = _get_script_config(script_type, script_id)

        if script_config:
            return (
                jsonify(
                    {
                        "success": True,
                        "valid": True,
                        "script_config": script_config,
                        "parameters_accepted": parameters,
                        "validated_at": _get_iso_timestamp(),
                    }
                ),
                200,
            )
        else:
            return (
                jsonify(
                    {
                        "success": True,
                        "valid": False,
                        "error": f"Unknown script: {script_type}/{script_id}",
                        "validated_at": _get_iso_timestamp(),
                    }
                ),
                200,
            )

    except Exception as e:
        logger.error(f"Error validating pipeline request: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to validate pipeline request",
                    "message": str(e),
                    "code": "VALIDATION_ERROR",
                }
            ),
            500,
        )


def _get_script_config(script_type: str, script_id: str) -> Optional[Dict[str, Any]]:
    """
    Get configuration for a specific script.

    Args:
        script_type: Type of script ("component" or "standalone")
        script_id: ID of the script

    Returns:
        Script configuration dictionary or None if not found
    """
    # Script configurations (would be loaded from config in production)
    script_configs = {
        "component": {
            "pubmed": {
                "id": "pubmed",
                "name": "PubMed Scraper",
                "description": "Scrape research articles from PubMed",
                "estimated_time": "10-30 minutes",
            },
            "arxiv": {
                "id": "arxiv",
                "name": "ArXiv Scraper",
                "description": "Scrape research articles from ArXiv",
                "estimated_time": "5-15 minutes",
            },
            "lead_generation": {
                "id": "lead_generation",
                "name": "Lead Generation Pipeline",
                "description": "Complete lead generation pipeline",
                "estimated_time": "30-60 minutes",
            },
            "data_enrichment": {
                "id": "data_enrichment",
                "name": "Data Enrichment Pipeline",
                "description": "Enrich existing leads with additional data",
                "estimated_time": "15-30 minutes",
            },
            "profile_analysis": {
                "id": "profile_analysis",
                "name": "Profile Analysis",
                "description": "Analyze researcher profiles",
                "estimated_time": "5-10 minutes",
            },
        },
        "standalone": {
            "data_cleanup": {
                "id": "data_cleanup",
                "name": "Data Cleanup",
                "description": "Clean and normalize database records",
                "estimated_time": "10-20 minutes",
            }
        },
    }

    return script_configs.get(script_type, {}).get(script_id)


def _get_iso_timestamp() -> str:
    """Get current timestamp in ISO format."""
    return datetime.utcnow().isoformat() + "Z"
