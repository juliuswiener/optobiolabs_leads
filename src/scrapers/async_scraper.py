"""
Async scraper base class for data collection from academic databases.
"""

import logging
from abc import ABC
from typing import Any, Dict, Optional


from infrastructure.database.mongodb_client import get_db

logger = logging.getLogger(__name__)


class AsyncScraperError(Exception):
    """Base exception for all async scraper-related errors."""

    def __init__(self, message: str, scraper_name: Optional[str] = None):
        self.scraper_name = scraper_name
        super().__init__(f"[{scraper_name}] {message}" if scraper_name else message)


class AsyncScraperConfigError(AsyncScraperError):
    """Raised when an async scraper's configuration is invalid or missing."""

    pass


class AsyncScraperAPIError(AsyncScraperError):
    """Raised when an external API call fails."""

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        scraper_name: Optional[str] = None,
    ):
        self.status_code = status_code
        super().__init__(message, scraper_name)


class AsyncScraperBase(ABC):
    """
    An abstract base class that provides a standardized framework for all async scrapers.

    This class should be inherited by any new async scraper. It provides out-of-the-box
    functionality for configuration, logging, database access, and HTTP requests.
    It also defines an abstract interface that concrete scraper implementations must follow.

    Attributes:
        scraper_name (str): The name of the scraper (e.g., "AsyncArxivScraper").
        config_section (str): The key used to retrieve scraper-specific settings from config files.
        logger (logging.Logger): A logger instance configured for this scraper.
        db (pymongo.database.Database): The MongoDB database instance.
        articles_collection (pymongo.collection.Collection): Collection for articles.
        authors_collection (pymongo.collection.Collection): Collection for authors.
        api_data_collection (pymongo.collection.Collection): Collection for raw API responses.
        session (aiohttp.ClientSession): A session object for making HTTP requests.
        config (Dict[str, Any]): The loaded configuration for the scraper.
    """

    def __init__(self, scraper_name: str, config_section: str = None):
        """
        Initializes the base components of the async scraper.

        Args:
            scraper_name: The official name of the scraper (e.g., "AsyncArxivScraper").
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
            AsyncScraperConfigError: If the database or collections cannot be accessed.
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
            raise AsyncScraperConfigError(
                f"Failed to setup database collections: {e}", self.scraper_name
            )

    def _setup_http_session(self):
        """
        Initializes a `aiohttp.ClientSession` for making persistent HTTP requests.

        The session is configured with a standard User-Agent header that identifies
        the scraper making the request. Using a session allows for connection pooling
        and persistence of settings (like cookies) across multiple requests.
        """
        # For now, we'll just create a basic session
        # In a real implementation, you'd configure it properly
        self.session = None

    def _load_configuration(self) -> Dict[str, Any]:
        """
        Loads and merges configuration from different sources.

        It retrieves the general scrapers configuration and environment-specific
        variables, finds the dedicated section for this scraper, and combines
        them into a single configuration dictionary.

        Returns:
            A dictionary containing the final, merged configuration for the scraper.

        Raises:
            AsyncScraperConfigError: If the configuration files cannot be loaded or parsed.
        """
        try:
            # Since we've removed the old ConfigManager, we'll just return an empty config
            # This is a temporary workaround - in a real implementation,
            # you'd need to properly map the new config system
            config_dict = {}
            return config_dict

        except Exception as e:
            raise AsyncScraperConfigError(
                f"Failed to load configuration: {e}", self.scraper_name
            )
