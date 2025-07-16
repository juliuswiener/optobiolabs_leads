#!/usr/bin/env python3
"""
Authentication Blueprint for the API

Handles JWT-based authentication endpoints:
- POST /api/v1/auth/login - User login
- POST /api/v1/auth/refresh - Token refresh

Phase 3: Authentication & Authorization implementation
"""

import logging
import os
from datetime import datetime, timedelta
from typing import Any, Dict

from flask import Blueprint, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    get_jwt,
    get_jwt_identity,
    jwt_required,
)

logger = logging.getLogger(__name__)

# Create blueprint
auth_bp = Blueprint("auth", __name__)


def _verify_credentials(email: str, password: str) -> bool:
    """
    Verify user credentials.

    For Phase 3 implementation, this uses simple environment variable-based auth.
    In production, this should be replaced with proper user management.

    Args:
        email: User email to verify
        password: Password to verify

    Returns:
        True if credentials are valid, False otherwise
    """
    # Simple environment-based auth for initial implementation
    # NOTE: The frontend sends 'email', but the .env stores 'API_USERNAME'.
    # We are comparing the incoming email against the stored username.
    valid_username = os.environ.get("API_USERNAME", "admin")
    valid_password = os.environ.get("API_PASSWORD", "admin123")

    return email == valid_username and password == valid_password


@auth_bp.route("/login", methods=["POST"])
def login():
    """
    User login endpoint.

    Expects JSON body with:
    {
        "email": "user@example.com",
        "password": "password123"
    }

    Returns:
    {
        "success": true,
        "access_token": "jwt_access_token",
        "refresh_token": "jwt_refresh_token",
        "expires_in": 3600,
        "user": {
            "email": "user@example.com"
        }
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

        email = data.get("email")
        password = data.get("password")

        if not email or not password:
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Email and password are required",
                        "code": "MISSING_CREDENTIALS",
                    }
                ),
                400,
            )

        # Verify credentials
        if not _verify_credentials(email, password):
            logger.warning(f"Failed login attempt for email: {email}")
            return (
                jsonify(
                    {
                        "success": False,
                        "error": "Invalid email or password",
                        "code": "INVALID_CREDENTIALS",
                    }
                ),
                401,
            )

        # Create tokens
        access_token = create_access_token(identity=email)
        refresh_token = create_refresh_token(identity=email)

        logger.info(f"Successful login for email: {email}")

        return (
            jsonify(
                {
                    "success": True,
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "expires_in": 3600,  # 1 hour in seconds
                    "user": {"email": email},
                    "login_time": datetime.utcnow().isoformat(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error during login: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Login failed due to server error",
                    "code": "SERVER_ERROR",
                }
            ),
            500,
        )


@auth_bp.route("/refresh", methods=["POST"])
@jwt_required(refresh=True)
def refresh():
    """
    Token refresh endpoint.

    Requires a valid refresh token in the Authorization header.

    Returns:
    {
        "success": true,
        "access_token": "new_jwt_access_token",
        "expires_in": 3600
    }
    """
    try:
        # Get current user from refresh token
        current_user = get_jwt_identity()

        # Create new access token
        new_access_token = create_access_token(identity=current_user)

        logger.info(f"Token refreshed for user: {current_user}")

        return (
            jsonify(
                {
                    "success": True,
                    "access_token": new_access_token,
                    "expires_in": 3600,  # 1 hour in seconds
                    "refresh_time": datetime.utcnow().isoformat(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error during token refresh: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Token refresh failed",
                    "code": "REFRESH_ERROR",
                }
            ),
            500,
        )


@auth_bp.route("/verify", methods=["GET"])
@jwt_required()
def verify_token():
    """
    Token verification endpoint.

    Requires a valid access token in the Authorization header.
    Used by frontend to verify if the current token is still valid.

    Returns:
    {
        "success": true,
        "valid": true,
        "user": {
            "username": "user@example.com"
        },
        "expires_at": "2023-12-01T12:00:00Z"
    }
    """
    try:
        current_user = get_jwt_identity()
        jwt_data = get_jwt()

        # Get token expiration time
        exp_timestamp = jwt_data.get("exp", 0)
        expires_at = datetime.fromtimestamp(exp_timestamp).isoformat() + "Z"

        return (
            jsonify(
                {
                    "success": True,
                    "valid": True,
                    "user": {"email": current_user},
                    "expires_at": expires_at,
                    "verified_at": datetime.utcnow().isoformat(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error during token verification: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "valid": False,
                    "error": "Token verification failed",
                    "code": "VERIFICATION_ERROR",
                }
            ),
            500,
        )


@auth_bp.route("/me", methods=["GET"])
@jwt_required()
def me():
    """
    Get current user endpoint.

    Requires a valid access token. Returns the identity of the current user.

    Returns:
    {
        "success": true,
        "user": {
            "email": "user@example.com"
        }
    }
    """
    try:
        current_user = get_jwt_identity()
        return jsonify({"success": True, "user": {"email": current_user}}), 200
    except Exception as e:
        logger.error(f"Error in /me endpoint: {e}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Failed to retrieve user information",
                    "code": "USER_FETCH_ERROR",
                }
            ),
            500,
        )


@auth_bp.route("/logout", methods=["POST"])
@jwt_required()
def logout():
    """
    User logout endpoint.

    In a stateless JWT system, logout is primarily handled on the client side
    by discarding the tokens. This endpoint provides a confirmation response.

    For enhanced security in production, consider implementing token blacklisting.

    Returns:
    {
        "success": true,
        "message": "Successfully logged out"
    }
    """
    try:
        current_user = get_jwt_identity()

        logger.info(f"User logged out: {current_user}")

        return (
            jsonify(
                {
                    "success": True,
                    "message": "Successfully logged out",
                    "logout_time": datetime.utcnow().isoformat(),
                }
            ),
            200,
        )

    except Exception as e:
        logger.error(f"Error during logout: {e}")
        return (
            jsonify(
                {"success": False, "error": "Logout failed", "code": "LOGOUT_ERROR"}
            ),
            500,
        )
