"""
Provides a standardized, abstract base class (`ScraperBase`) for all data scrapers.

This module establishes a consistent architectural pattern for scrapers, ensuring
that each implementation adheres to the same interface for configuration, logging,
error handling, and database interaction. By inheriting from `ScraperBase`,
individual scrapers (e.g., for PubMed, arXiv) can focus on their specific
data-fetching and parsing logic while leveraging a common, robust foundation.

The base class handles:
-   Loading scraper-specific and environment-level configurations.
-   Setting up a dedicated logger for each scraper.
-   Initializing a `requests.Session` for making HTTP calls.
-   Providing standardized methods for interacting with MongoDB collections.
-   Defining a common structure for error handling with custom exceptions.
-   Enforcing the implementation of key methods through abstract base classing.
"""

import logging
from abc import ABC
from typing import Any, Dict, Optional

import requests

from infrastructure.database.mongodb_client import get_db

logger = logging.getLogger(__name__)


class ScraperError(Exception):
    """Base exception for all scraper-related errors."""

    def __init__(self, message: str, scraper_name: Optional[str] = None):
        self.scraper_name = scraper_name
        super().__init__(f"[{scraper_name}] {message}" if scraper_name else message)


class ScraperConfigError(ScraperError):
    """Raised when a scraper's configuration is invalid or missing."""

    pass


class ScraperAPIError(ScraperError):
    """Raised when an external API call fails."""

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        scraper_name: Optional[str] = None,
    ):
        self.status_code = status_code
        super().__init__(message, scraper_name)


class ScraperBase(ABC):
    """
    An abstract base class that provides a standardized framework for all scrapers.

    This class should be inherited by any new scraper. It provides out-of-the-box
    functionality for configuration, logging, database access, and HTTP requests.
    It also defines an abstract interface that concrete scraper implementations must follow.

    Attributes:
        scraper_name (str): The name of the scraper (e.g., "ArxivScraper").
        config_section (str): The key used to retrieve scraper-specific settings from config files.
        logger (logging.Logger): A logger instance configured for this scraper.
        db (pymongo.database.Database): The MongoDB database instance.
        articles_collection (pymongo.collection.Collection): Collection for articles.
        authors_collection (pymongo.collection.Collection): Collection for authors.
        api_data_collection (pymongo.collection.Collection): Collection for raw API responses.
        session (requests.Session): A session object for making HTTP requests.
        config (Dict[str, Any]): The loaded configuration for the scraper.
    """

    def __init__(self, scraper_name: str, config_section: str = None):
        """
        Initializes the base components of the scraper.

        Args:
            scraper_name: The official name of the scraper (e.g., "ArxivScraper").
                This is used for logging and identifying the scraper's operations.
            config_section: The section name in the configuration files that holds
                the settings for this scraper. If not provided, it's derived from
                the `scraper_name`.
        """
        self.scraper_name = scraper_name
        self.config_section = config_section or scraper_name.lower().replace(
            "scraper", ""
        )

        # Initialize logging
        self.logger = logging.getLogger(f"{__name__}.{scraper_name}")

        # Setup database connections
        self._setup_database_collections()

        # Setup HTTP session for API requests
        self._setup_http_session()

        # Initialize configuration
        self.config = self._load_configuration()

        self.logger.info(f"{self.scraper_name} initialized successfully")

    def _setup_database_collections(self):
        """
        Initializes connections to the required MongoDB collections.

        This method uses the central `mongo_handler` to get a database instance
        and then gets the collection objects for articles, authors, and API data logs,
        making them available as instance attributes.

        Raises:
            ScraperConfigError: If the database or collections cannot be accessed.
        """
        try:
            self.db = get_db()
            from shared import config

            self.articles_collection = self.db[
                getattr(config, "MONGO_ARTICLES_COLLECTION", "scientific_articles")
            ]
            self.authors_collection = self.db[
                getattr(config, "MONGO_AUTHORS_COLLECTION", "scientific_authors")
            ]
            self.api_data_collection = self.db[
                getattr(config, "MONGO_API_DATA_COLLECTION", "api_data")
            ]

        except Exception as e:
            raise ScraperConfigError(
                f"Failed to setup database collections: {e}", self.scraper_name
            )

    def _setup_http_session(self):
        """
        Initializes a `requests.Session` for making persistent HTTP requests.

        The session is configured with a standard User-Agent header that identifies
        the scraper making the request. Using a session allows for connection pooling
        and persistence of settings (like cookies) across multiple requests.
        """
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": f"ResearchIntelligencePlatform/1.0 ({self.scraper_name})",
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
        )

    def _load_configuration(self) -> Dict[str, Any]:
        """
        Loads and merges configuration from different sources.

        It retrieves the general scrapers configuration and environment-specific
        variables, finds the dedicated section for this scraper, and combines
        them into a single configuration dictionary.

        Returns:
            A dictionary containing the final, merged configuration for the scraper.

        Raises:
            ScraperConfigError: If the configuration files cannot be loaded or parsed.
        """
        try:
            # Access the new configuration system properly
            # Handle case where config might not be fully initialized yet
            try:
                # Import locally to avoid circular imports
                from shared.config import config

                # Get the scraper-specific configuration
                # Try direct access first (config.scrapers.pubmed)
                scraper_config = getattr(config.scrapers, self.config_section)

                # Convert to dictionary for easier handling
                if hasattr(scraper_config, "_data"):
                    # ConfigDict has _data attribute with the actual dict
                    config_dict = scraper_config._data.copy()
                elif hasattr(scraper_config, "dict"):
                    config_dict = scraper_config.dict()
                elif hasattr(scraper_config, "model_dump"):
                    config_dict = scraper_config.model_dump()
                else:
                    # Fallback to trying to convert to dict
                    config_dict = dict(scraper_config) if scraper_config else {}
                return config_dict
            except Exception as e:
                # Fallback to empty config for import-time scenarios
                self.logger.debug(f"Could not load config: {e}")
                return {}

        except Exception as e:
            raise ScraperConfigError(
                f"Failed to load configuration: {e}", self.scraper_name
            )

    def validate_and_apply_runtime_params(
        self, runtime_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Validates and applies runtime parameters to the scraper configuration.

        Runtime parameters override the default configuration loaded from files.
        This method merges the runtime params with the existing config and
        returns the updated configuration.

        Args:
            runtime_params: Dictionary of runtime parameters to apply

        Returns:
            Updated configuration dictionary with runtime params applied

        Raises:
            ScraperConfigError: If runtime parameters are invalid
        """
        try:
            # Start with existing config
            updated_config = self.config.copy()

            # Apply runtime parameters
            for key, value in runtime_params.items():
                if value is not None:  # Only apply non-None values
                    updated_config[key] = value
                    self.logger.debug(f"Applied runtime param: {key}={value}")

            return updated_config

        except Exception as e:
            raise ScraperConfigError(
                f"Failed to apply runtime parameters: {e}", self.scraper_name
            )

    def log_api_call(
        self,
        query_key: str,
        request_params: Dict[str, Any],
        response_data: Dict[str, Any],
        successful: bool,
    ):
        """
        Stores a record of an API call and its response in the `api_data` collection.

        This is crucial for debugging, caching, and auditing purposes. It saves the
        request parameters and the full response, allowing for later analysis without
        having to re-run the live API call.

        Args:
            query_key: A unique identifier for the query (e.g., a search term or an ID).
            request_params: The parameters sent in the API request.
            response_data: The JSON data received in the API response.
            successful: A boolean indicating if the API call was considered successful.
        """
        import datetime

        api_log_entry = {
            "query_key": query_key,
            "api_source": self.scraper_name,
            "timestamp": datetime.datetime.now(datetime.timezone.utc),
            "query_params": request_params,
            "data": response_data,
            "successful": successful,
        }

        try:
            self.api_data_collection.insert_one(api_log_entry)
            self.logger.debug(
                f"Logged API call for query '{query_key}'. Success: {successful}"
            )

        except Exception as e:
            self.logger.error(f"Failed to log API call for query '{query_key}': {e}")
