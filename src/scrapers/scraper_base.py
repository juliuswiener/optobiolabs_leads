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

import datetime
import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Union

import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.shared import logging_setup, mongo_handler
from src.shared.config import get_environment_config, get_scrapers_config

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
            self.db = mongo_handler.get_db()
            from src.shared import config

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
            scrapers_config = get_scrapers_config()
            env_config = get_environment_config()

            # Get scraper-specific config section
            scraper_config = getattr(scrapers_config, self.config_section, None)
            if not scraper_config:
                self.logger.warning(
                    f"No configuration found for section: {self.config_section}"
                )
                return {}

            # Convert Pydantic model to dict for easier manipulation
            config_dict = (
                scraper_config.dict() if hasattr(scraper_config, "dict") else {}
            )

            # Add common environment variables
            config_dict["env"] = {
                "pubmed_api_key": env_config.pubmed_api_key,
                # Add other common env vars as needed
            }

            return config_dict

        except Exception as e:
            raise ScraperConfigError(
                f"Failed to load configuration: {e}", self.scraper_name
            )

    def validate_and_apply_runtime_params(
        self, runtime_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Validates and applies runtime parameters, overriding the default configuration.

        This method allows for dynamic configuration of a scraper at runtime. It takes
        a dictionary of parameters, validates them using a scraper-specific method,
        and merges them into the scraper's configuration.

        Args:
            runtime_params: A dictionary of parameters provided at runtime.

        Returns:
            The updated configuration dictionary with runtime parameters applied.

        Raises:
            ScraperConfigError: If any of the runtime parameters are invalid.
        """
        if not runtime_params:
            return self.config.copy()

        # Create a copy of config to modify
        updated_config = self.config.copy()
        validation_results = []

        # Let subclasses define their own validation rules
        validation_results = self._validate_runtime_parameters(
            runtime_params, updated_config
        )

        # Log validation results
        self.logger.info(f"Runtime parameter validation completed")
        for result in validation_results:
            if result.startswith("✓"):
                self.logger.info(result)
            else:
                self.logger.warning(result)

        return updated_config

    def _validate_runtime_parameters(
        self, runtime_params: Dict[str, Any], config: Dict[str, Any]
    ) -> List[str]:
        """
        A hook for subclasses to implement specific runtime parameter validation.

        This method should be overridden by concrete scraper implementations to define
        their own rules for validating and applying runtime parameters.

        Args:
            runtime_params: The dictionary of runtime parameters to validate.
            config: The configuration dictionary that can be updated by this method.

        Returns:
            A list of strings describing the validation results (e.g., for logging).
        """
        # Default implementation - subclasses should override
        return [f"✓ No specific validation implemented for {self.scraper_name}"]

    def has_been_scraped(self, record_id: str, only_successful: bool = False) -> bool:
        """
        Checks if a specific record has already been processed by this scraper.

        This is used to prevent redundant processing. It queries the `_updates` array
        of a document in the `articles_collection` to see if an entry from this
        scraper already exists.

        Args:
            record_id: The `_id` of the document (typically an article) to check.
            only_successful: If True, it will only return True if the previous
                scraping attempt was marked as "success".

        Returns:
            True if the record has been processed by this scraper, False otherwise.
        """
        try:
            entry = self.articles_collection.find_one(
                {"_id": record_id}, {"_updates": 1}
            )

            if not entry or "_updates" not in entry:
                return False

            updates = entry["_updates"]

            if isinstance(updates, list):
                if only_successful:
                    return any(
                        update.get("process") == self.scraper_name
                        and update.get("status") == "success"
                        for update in updates
                    )
                return any(
                    update.get("process") == self.scraper_name for update in updates
                )

            # Handle legacy dict format
            if isinstance(updates, dict):
                if only_successful:
                    return (
                        updates.get("process") == self.scraper_name
                        and updates.get("status") == "success"
                    )
                return updates.get("process") == self.scraper_name

            return False

        except Exception as e:
            self.logger.error(f"Error checking if record {record_id} was scraped: {e}")
            return False

    def update_record(
        self, record_id: str, status: str, description: Optional[str] = None
    ):
        """
        Logs the result of a scraping operation in a record's `_updates` field.

        This creates a standardized log entry within the MongoDB document itself,
        providing a clear audit trail of the processing steps applied to it.

        Args:
            record_id: The `_id` of the document to update.
            status: The outcome of the operation (e.g., "success", "failed", "skipped").
            description: An optional human-readable description of the operation.

        Raises:
            ScraperError: If the database update fails.
        """
        update_entry = {
            "description": description or f"Performed {self.scraper_name}",
            "process": self.scraper_name,
            "status": status,
            "time": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }

        try:
            self.articles_collection.update_one(
                {"_id": record_id}, {"$push": {"_updates": update_entry}}
            )
            self.logger.debug(f"Updated record {record_id} with status '{status}'")

        except Exception as e:
            self.logger.error(f"Failed to update record {record_id}: {e}")
            raise ScraperError(f"Failed to update record: {e}", self.scraper_name)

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

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((requests.RequestException, requests.Timeout)),
    )
    def make_api_request(
        self,
        url: str,
        method: str = "GET",
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        timeout: int = 30,
    ) -> Optional[Dict[str, Any]]:
        """
        A robust method for making external HTTP API requests.

        This wrapper around `requests.Session.request` provides built-in retry logic
        for transient errors (like timeouts or server-side issues) and standardized
        error handling that raises a `ScraperAPIError` on failure.

        Args:
            url: The URL of the API endpoint.
            method: The HTTP method to use (e.g., 'GET', 'POST').
            headers: Any additional headers to include in the request.
            params: A dictionary of query string parameters.
            data: A dictionary for the request body (will be sent as JSON).
            timeout: The request timeout in seconds.

        Returns:
            The JSON response from the API as a dictionary, or None if the response
            is not valid JSON.

        Raises:
            ScraperAPIError: If the request fails after all retry attempts.
        """
        try:
            # Merge any additional headers
            request_headers = dict(self.session.headers)
            if headers:
                request_headers.update(headers)

            response = self.session.request(
                method=method,
                url=url,
                headers=request_headers,
                params=params,
                json=data,
                timeout=timeout,
            )
            response.raise_for_status()

            return response.json()

        except requests.exceptions.Timeout:
            error_msg = f"Request timed out after {timeout}s for {url}"
            self.logger.error(error_msg)
            raise ScraperAPIError(error_msg, scraper_name=self.scraper_name)

        except requests.exceptions.HTTPError as e:
            error_msg = f"HTTP error {e.response.status_code} for {url}: {e}"
            self.logger.error(error_msg)
            raise ScraperAPIError(error_msg, e.response.status_code, self.scraper_name)

        except requests.exceptions.RequestException as e:
            error_msg = f"Request failed for {url}: {e}"
            self.logger.error(error_msg)
            raise ScraperAPIError(error_msg, scraper_name=self.scraper_name)

        except ValueError as e:
            error_msg = f"Failed to decode JSON response from {url}: {e}"
            self.logger.error(error_msg)
            raise ScraperAPIError(error_msg, scraper_name=self.scraper_name)

    # Abstract methods that subclasses must implement

    @abstractmethod
    def fetch_articles_by_query(
        self, query: str, max_results: int
    ) -> List[Dict[str, Any]]:
        """
        Fetches and parses articles based on a search query.

        This is an abstract method that must be implemented by each concrete scraper.
        The implementation should handle the specifics of querying the target API
        and parsing the results into a standardized article format.

        Args:
            query: The search term or query string.
            max_results: The maximum number of articles to retrieve.

        Returns:
            A list of dictionaries, where each dictionary represents a parsed article.
        """
        pass

    @abstractmethod
    def fetch_and_store_publications(self) -> Dict[str, Any]:
        """
        The main entry point for a scraper to perform its primary task.

        This is an abstract method that must be implemented by each concrete scraper.
        It should orchestrate the entire scraping process, from fetching data to
        storing it in the database, and return a summary of the results.

        Returns:
            A dictionary containing statistics about the scraping run (e.g., number
            of articles fetched, created, updated, failed).
        """
        pass

    # Optional methods that subclasses can override

    def scrape_entry(self, entry: Dict[str, Any]) -> bool:
        """
        Processes a single document or entry.

        This is an optional method that subclasses can override to implement logic
        for processing individual items, for example, when iterating through a list
        of existing documents to update them.

        Args:
            entry: A dictionary representing a single document to be processed.

        Returns:
            True if processing was successful, False otherwise.
        """
        self.logger.debug(
            f"scrape_entry called for {entry.get('_id')} but not implemented"
        )
        return False

    def run_scraping(self):
        """
        A generic method to run the scraper over existing documents in the database.

        This provides a basic loop that fetches all documents from the articles
        collection and calls `scrape_entry` for each one. Subclasses can override
        this to implement more specific iteration logic (e.g., filtering for
        documents that need updates).
        """
        self.logger.info(f"Starting generic run_scraping for {self.scraper_name}")

        try:
            for entry in self.articles_collection.find():
                try:
                    self.scrape_entry(entry)
                except Exception as e:
                    self.logger.error(f"Error processing entry {entry.get('_id')}: {e}")

        except Exception as e:
            self.logger.error(f"Error in run_scraping: {e}")
            raise ScraperError(f"run_scraping failed: {e}", self.scraper_name)

        self.logger.info(f"Finished generic run_scraping for {self.scraper_name}")


# Utility functions for parameter logging (backward compatibility)


def log_parameter_startup(
    scraper_name: str,
    default_config: Dict[str, Any],
    runtime_params: Dict[str, Any] = None,
    final_config: Dict[str, Any] = None,
):
    """
    Utility function for comprehensive parameter logging during scraper startup.

    Args:
        scraper_name: Name of the scraper
        default_config: Dictionary of default configuration values
        runtime_params: Dictionary of runtime parameters (optional)
        final_config: Dictionary of final configuration values (optional)
    """
    logger.info(f"=== {scraper_name.upper()} PARAMETER LOGGING ===")

    # Log default configuration
    logger.info("=== DEFAULT CONFIGURATION ===")
    for key, value in default_config.items():
        # Mask sensitive values
        if any(
            sensitive in key.lower()
            for sensitive in ["key", "token", "secret", "password"]
        ):
            display_value = "***CONFIGURED***" if value else "NOT SET"
        else:
            display_value = f"'{value}'" if isinstance(value, str) else value
        logger.info(f"  {key}: {display_value}")

    # Log runtime parameters if provided
    if runtime_params:
        logger.info("=== RUNTIME PARAMETERS ===")
        for key, value in runtime_params.items():
            logger.info(f"  {key}: {value} (type: {type(value).__name__})")
    else:
        logger.info("=== RUNTIME PARAMETERS ===")
        logger.info("No runtime parameters provided")

    # Log final configuration if provided
    if final_config:
        logger.info("=== FINAL CONFIGURATION ===")
        for key, value in final_config.items():
            # Mask sensitive values
            if any(
                sensitive in key.lower()
                for sensitive in ["key", "token", "secret", "password"]
            ):
                display_value = "***CONFIGURED***" if value else "NOT SET"
            else:
                display_value = f"'{value}'" if isinstance(value, str) else value
            logger.info(f"  {key}: {display_value}")

    logger.info(f"=== {scraper_name.upper()} READY ===")


def log_parameter_summary(scraper_name: str, **kwargs):
    """
    Log a user-friendly parameter summary.

    Args:
        scraper_name: Name of the scraper
        **kwargs: Key-value pairs of parameters to log
    """
    param_parts = []
    for key, value in kwargs.items():
        if isinstance(value, str):
            param_parts.append(f"{key}='{value}'")
        else:
            param_parts.append(f"{key}={value}")

    param_string = ", ".join(param_parts)
    logger.info(f"Starting {scraper_name} with parameters: {param_string}")
