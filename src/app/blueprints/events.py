#!/usr/bin/env python3
"""
Events Blueprint for the API

Handles real-time Server-Sent Events (SSE).

Phase 5: Real-time Updates implementation
"""

import logging
import time

from flask import Blueprint, Response, stream_with_context
from flask_jwt_extended import jwt_required

logger = logging.getLogger(__name__)

# Create blueprint
events_bp = Blueprint("events", __name__)


@events_bp.route("/stream")
def stream():
    """
    Server-Sent Events (SSE) stream.

    This endpoint streams real-time updates to the client.
    For the initial implementation, it sends a simple heartbeat
    to keep the connection alive and unblock the frontend.

    Authentication removed to match pattern of other GET endpoints.
    """
    logger.info(
        "SSE stream endpoint called - no authentication required (consistent with other GET endpoints)"
    )

    @stream_with_context
    def event_stream():
        try:
            logger.info("Client connected to SSE stream.")
            while True:
                # Send a heartbeat comment to keep the connection open
                yield ": heartbeat\n\n"
                time.sleep(15)
        except GeneratorExit:
            logger.info("Client disconnected from SSE stream.")
        except Exception as e:
            logger.error(f"Error in SSE stream: {e}")

    return Response(event_stream(), mimetype="text/event-stream")
