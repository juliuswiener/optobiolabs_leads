#!/usr/bin/env python3
"""
Health Blueprint for the API

Provides a health check endpoint for monitoring.
"""

import logging
from datetime import datetime

from flask import Blueprint, jsonify

from src.shared.config import config

logger = logging.getLogger(__name__)

# Create blueprint
health_bp = Blueprint("health", __name__)


@health_bp.route("/health")
def health_check():
    """API health check endpoint."""
    return jsonify(
        {
            "success": True,
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "database": config.app.database.name,
        }
    )
