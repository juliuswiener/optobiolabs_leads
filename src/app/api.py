#!/usr/bin/env python3
"""
Flask REST API Application for Optobiolabs Leads Backend

This is the main API entry point that serves a Next.js frontend with RESTful endpoints.
Implements the backend API transformation plan for the research pipeline system.

This module represents the consolidated backend API, a result of refactoring
disparate API components into a single, cohesive Flask application. It follows
modern application factory patterns to create a configurable and scalable server.

Key Architectural Decisions:
- Flask Application Factory (`create_app`): Encapsulates app creation, making it
  easier to create instances with different configurations (e.g., for development,
  testing, production). This is a standard best practice for scalable Flask apps.
- Blueprints: Organizes the API into logical, reusable components. Each blueprint
  corresponds to a major feature area (e.g., `auth`, `data`, `pipelines`),
  clarifying the project structure.
- Centralized Configuration: All configuration is loaded from the unified
  `src.shared.config` module, ensuring consistency across the entire application stack.
- JWT for Authentication: Uses JSON Web Tokens for securing API endpoints, providing
  a stateless and scalable authentication mechanism.
"""

import logging
import os
import sys
from datetime import datetime, timedelta
from typing import Any, Dict

from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from pydantic import ValidationError

# Add project root to Python path to ensure all modules within 'src' are discoverable.
# This is crucial for the consolidated application structure.
project_root = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
sys.path.append(project_root)

from src.app.blueprints.analysis import analysis_bp

# Import API blueprints. Each blueprint represents a logical section of the API.
from src.app.blueprints.auth import auth_bp
from src.app.blueprints.config import config_bp
from src.app.blueprints.data import data_bp
from src.app.blueprints.events import events_bp
from src.app.blueprints.health import health_bp
from src.app.blueprints.pipelines import pipelines_bp
from src.app.blueprints.stats import stats_bp
from src.app.blueprints.tasks import tasks_bp
from src.shared.config import (
    get_api_config,
    get_database_config,
    get_environment_config,
)

# Import shared modules for logging and other utilities.
from src.shared.logging_setup import setup_logging

# Initialize logging for the Flask API application.
logger = logging.getLogger(__name__)


def create_app(config_name: str = "development") -> Flask:
    """
    Flask application factory function.

    This function encapsulates the creation and configuration of the Flask application,
    promoting a clean and testable application setup. It loads environment-specific
    configurations and initializes necessary extensions and routes.

    Args:
        config_name: The name of the configuration environment to use
                     ('development', 'production', 'testing').

    Returns:
        Configured Flask application instance.
    """
    # Create Flask app instance.
    app = Flask(__name__)

    # Load application configuration based on the specified environment.
    app.config.update(_get_app_config(config_name))

    # Initialize Flask extensions like CORS and JWTManager.
    _init_extensions(app)

    # Register all API blueprints to structure the application.
    _register_blueprints(app)

    # Register global error handlers for consistent JSON error responses.
    _register_error_handlers(app)

    # Set up application-wide logging.
    setup_logging()

    logger.info(f"API application created with config: '{config_name}'.")
    logger.info(f"Connected to MongoDB Database: {get_database_config().name}.")

    return app


def _get_app_config(config_name: str) -> Dict[str, Any]:
    """
    Retrieves and constructs the configuration dictionary for the Flask app.

    This function centralizes configuration loading, drawing values from the
    consolidated configuration system (`src.shared.config`) and applying
    environment-specific overrides.

    Args:
        config_name: The name of the configuration environment.

    Returns:
        A dictionary containing Flask and application-specific configuration settings.
    """
    # Retrieve configuration from the new, consolidated system.
    env_config = get_environment_config()
    db_config = get_database_config()
    api_config = get_api_config()

    base_config = {
        # Flask core settings
        "SECRET_KEY": env_config.flask_secret_key
        or "dev-secret-key-change-in-production",  # Secret key for session management
        "DEBUG": config_name == "development"
        and api_config.debug_mode,  # Enable/disable debug mode
        "TESTING": config_name == "testing",  # Enable/disable testing mode
        # JWT (JSON Web Token) settings for authentication
        "JWT_SECRET_KEY": env_config.jwt_secret_key
        or "jwt-secret-change-in-production",
        "JWT_ACCESS_TOKEN_EXPIRES": timedelta(hours=1),
        "JWT_REFRESH_TOKEN_EXPIRES": timedelta(days=30),
        "JWT_ALGORITHM": "HS256",
        # CORS (Cross-Origin Resource Sharing) settings
        "CORS_ORIGINS": _get_cors_origins(),  # Allowed origins for CORS requests
        # API metadata
        "API_VERSION": "v1",
        "API_TITLE": "Optobiolabs Leads API",
        "API_DESCRIPTION": "Backend API for the research pipeline management system",
        # Database connection settings, sourced from the new configuration system
        "MONGO_URI": env_config.mongo_uri,
        "MONGO_DATABASE_NAME": db_config.name,
    }

    # Apply environment-specific overrides to the base configuration.
    if config_name == "production":
        base_config.update(
            {
                "DEBUG": False,
                "TESTING": False,
            }
        )
    elif config_name == "testing":
        base_config.update(
            {
                "TESTING": True,
                "WTF_CSRF_ENABLED": False,  # Disable CSRF for testing environments
            }
        )

    return base_config


def _get_cors_origins() -> list:
    """
    Parses allowed CORS origins from the `CORS_ORIGINS` environment variable.

    This function provides flexibility for deployment, allowing the frontend
    origin to be configured externally. Defaults to common local development
    origins if not specified.

    Returns:
        A list of strings, where each string is an allowed CORS origin URL.
    """
    cors_origins = os.environ.get(
        "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    )
    if cors_origins:
        return [origin.strip() for origin in cors_origins.split(",")]
    return ["http://localhost:3000"]  # Default fallback


def _init_extensions(app: Flask) -> None:
    """
    Initializes Flask extensions.

    This function centralizes the setup of extensions like Flask-CORS and
    Flask-JWT-Extended, ensuring consistent configuration across the application.

    Args:
        app: The Flask application instance to which extensions will be initialized.
    """
    # Initialize Flask-CORS to handle cross-origin requests from the frontend.
    CORS(
        app,
        origins=app.config["CORS_ORIGINS"],
        supports_credentials=True,  # Allow cookies and authentication headers
        methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],  # Allowed HTTP methods
        allow_headers=["Content-Type", "Authorization"],  # Allowed request headers
    )

    # Initialize Flask-JWT-Extended for handling JSON Web Tokens.
    jwt = JWTManager(app)

    # Define custom error handlers for JWT-related issues to ensure consistent
    # JSON responses for authentication errors.
    @jwt.expired_token_loader
    def expired_token_callback(jwt_header, jwt_payload):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Token has expired",
                    "code": "TOKEN_EXPIRED",
                }
            ),
            401,
        )

    @jwt.invalid_token_loader
    def invalid_token_callback(error):
        return (
            jsonify(
                {"success": False, "error": "Invalid token", "code": "INVALID_TOKEN"}
            ),
            401,
        )

    @jwt.unauthorized_loader
    def missing_token_callback(error):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Authorization token required",
                    "code": "TOKEN_REQUIRED",
                }
            ),
            401,
        )


def _register_blueprints(app: Flask) -> None:
    """
    Registers all API blueprints with the Flask application.

    Blueprints are used to organize the API into logical, feature-based modules,
    improving code structure and maintainability. Each blueprint is registered
    with a common URL prefix.

    Args:
        app: The Flask application instance to which blueprints will be registered.
    """
    api_prefix = f"/api/{app.config['API_VERSION']}"

    # Register each blueprint with the application and a URL prefix.
    app.register_blueprint(auth_bp, url_prefix=f"{api_prefix}/auth")
    app.register_blueprint(config_bp, url_prefix=f"{api_prefix}/config")
    app.register_blueprint(data_bp, url_prefix=f"{api_prefix}")
    app.register_blueprint(pipelines_bp, url_prefix=f"{api_prefix}/pipelines")
    app.register_blueprint(stats_bp, url_prefix=f"{api_prefix}/stats")
    app.register_blueprint(events_bp, url_prefix=f"{api_prefix}/events")
    app.register_blueprint(health_bp, url_prefix=f"{api_prefix}")
    app.register_blueprint(tasks_bp, url_prefix=f"{api_prefix}/tasks")
    app.register_blueprint(analysis_bp, url_prefix=f"{api_prefix}/analysis")

    logger.info(f"Registered API blueprints with prefix: {api_prefix}")


def _register_error_handlers(app: Flask) -> None:
    """
    Registers global error handlers for the Flask application.

    This ensures consistent and informative JSON error responses for common
    HTTP status codes and validation errors.

    Args:
        app: The Flask application instance to which error handlers will be registered.
    """

    @app.errorhandler(400)
    def bad_request(error):
        """Handles HTTP 400 Bad Request errors."""
        logger.warning(
            f"Bad Request: {error.description if hasattr(error, 'description') else 'Invalid request data'}"
        )
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Bad request",
                    "message": (
                        str(error.description)
                        if hasattr(error, "description")
                        else "Invalid request data"
                    ),
                }
            ),
            400,
        )

    @app.errorhandler(ValidationError)
    def handle_validation_error(error):
        """Handles Pydantic validation errors, returning a structured error response."""
        logger.warning(f"Pydantic validation error: {error.errors()}")
        response = {
            "success": False,
            "message": "Validation failed",
            "errors": {err["loc"][0]: [err["msg"]] for err in error.errors()},
        }
        return jsonify(response), 422

    @app.errorhandler(401)
    def unauthorized(error):
        """Handles HTTP 401 Unauthorized errors."""
        logger.warning(f"Unauthorized access attempt: {error}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Unauthorized",
                    "message": "Authentication required",
                }
            ),
            401,
        )

    @app.errorhandler(403)
    def forbidden(error):
        """Handles HTTP 403 Forbidden errors."""
        logger.warning(f"Forbidden access attempt: {error}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Forbidden",
                    "message": "Insufficient permissions",
                }
            ),
            403,
        )

    @app.errorhandler(404)
    def not_found(error):
        """Handles HTTP 404 Not Found errors."""
        logger.warning(f"Not Found: {request.path}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Not found",
                    "message": "The requested resource was not found",
                }
            ),
            404,
        )

    @app.errorhandler(405)
    def method_not_allowed(error):
        """Handles HTTP 405 Method Not Allowed errors."""
        logger.warning(f"Method Not Allowed: {request.method} for {request.path}")
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Method not allowed",
                    "message": f"Method {request.method} not allowed for this endpoint",
                }
            ),
            405,
        )

    @app.errorhandler(500)
    def internal_error(error):
        """Handles HTTP 500 Internal Server Error errors."""
        logger.critical(f"Internal server error: {error}", exc_info=True)
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Internal server error",
                    "message": "An unexpected error occurred on the server.",
                }
            ),
            500,
        )


def _register_root_routes(app: Flask) -> None:
    """
    Registers root-level routes for the API, such as an information endpoint.

    Args:
        app: The Flask application instance.
    """

    @app.route("/api")
    def api_info():
        """
        Provides a root API endpoint with information about the API,
        including its title, version, and a list of available endpoint categories.
        """
        return jsonify(
            {
                "name": app.config["API_TITLE"],
                "description": app.config["API_DESCRIPTION"],
                "version": app.config["API_VERSION"],
                "endpoints": {
                    "auth": f"/api/{app.config['API_VERSION']}/auth",
                    "config": f"/api/{app.config['API_VERSION']}/config",
                    "leads": f"/api/{app.config['API_VERSION']}/leads",
                    "organizations": f"/api/{app.config['API_VERSION']}/organizations",
                    "articles": f"/api/{app.config['API_VERSION']}/articles",
                    "pipelines": f"/api/{app.config['API_VERSION']}/pipelines",
                    "stats": f"/api/{app.config['API_VERSION']}/stats",
                    "health": f"/api/{app.config['API_VERSION']}/health",
                    "tasks": f"/api/{app.config['API_VERSION']}/tasks",
                    "analysis": f"/api/{app.config['API_VERSION']}/analysis",
                },
            }
        )


# Create the Flask application instance using the factory pattern.
# The configuration environment is determined by the FLASK_ENV environment variable,
# defaulting to 'development' if not set.
app = create_app(os.environ.get("FLASK_ENV", "development"))

# Register root-level routes after the app has been created.
_register_root_routes(app)

# Register specific configuration routes for frontend compatibility.
# This ensures that legacy frontend requests to `/api/v1/configuration` are handled.
from src.app.blueprints.config import get_configuration, update_config


@app.route("/api/v1/configuration", methods=["GET"])
def configuration_get():
    """Direct route for frontend AppConfig compatibility."""
    return get_configuration()


@app.route("/api/v1/configuration", methods=["PUT"])
def configuration_put():
    """Direct route for frontend AppConfig compatibility."""
    return update_config()


if __name__ == "__main__":
    # This block allows the Flask development server to be run directly for testing.
    # In a production environment, a WSGI server (e.g., Gunicorn, uWSGI) would be used.
    port = int(os.environ.get("API_PORT", 5001))
    host = os.environ.get("API_HOST", "0.0.0.0")

    logger.info(f"Starting API development server on {host}:{port}...")

    app.run(host=host, port=port, debug=app.config["DEBUG"], threaded=True)
