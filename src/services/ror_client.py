"""
Provides a robust client for interacting with the Research Organization Registry (ROR) API.

This module is the primary interface for querying the ROR database, which serves as
an authoritative source for organization metadata. It includes a client class that
handles HTTP requests, rate limiting, retries, and error handling, making it easy
to integrate ROR data into the application. The main functionalities are searching
for organizations by name (affiliation) and retrieving specific organization details
by their unique ROR ID.

The client is designed to be resilient, with built-in retry logic for transient
network issues and server errors, and it respects the ROR API's rate limits to
ensure fair usage.
"""

import logging
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

# Local imports
from ..shared.logging_setup import setup_logging

# Setup logging
logger = logging.getLogger(__name__)

# ROR API Configuration
ROR_BASE_URL = "https://api.ror.org/v2/organizations"
ROR_REQUEST_TIMEOUT = 30  # seconds
ROR_RATE_LIMIT_DELAY = 1.0  # seconds between requests to be respectful


class RORAPIError(Exception):
    """Custom exception raised for specific ROR API errors (e.g., 4xx or 5xx responses)."""

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(f"ROR API Error {status_code}: {message}")


class RORClientTimeoutError(Exception):
    """Custom exception raised when a request to the ROR API times out."""

    pass


class RORClient:
    """
    A client for interacting with the Research Organization Registry (ROR) API.

    This class encapsulates all the logic for making requests to the ROR API.
    It manages a persistent HTTP session, enforces rate limiting, handles retries
    for failed requests, and parses the API responses into a standardized format.

    Attributes:
        base_url (str): The base URL for the ROR API.
        timeout (int): The request timeout in seconds.
        rate_limit_delay (float): The minimum time to wait between requests.
        session (requests.Session): The session object used for making HTTP requests.
    """

    def __init__(self):
        """
        Initializes the RORClient instance.

        Sets up the configuration for the API base URL, timeout, and rate limiting.
        It also initializes the `requests.Session` with default headers that identify
        the application.
        """
        self.base_url = ROR_BASE_URL
        self.timeout = ROR_REQUEST_TIMEOUT
        self.rate_limit_delay = ROR_RATE_LIMIT_DELAY
        self.last_request_time = 0

        # Setup requests session with common headers
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": "ResearchIntelligencePlatform/1.0 (ROR Integration)",
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
        )

        logger.info("ROR API Client initialized")
        logger.info(f"Base URL: {self.base_url}")
        logger.info(f"Timeout: {self.timeout}s")

    def _enforce_rate_limit(self):
        """
        Ensures that requests do not exceed the defined rate limit.

        This method is called before each API request. It calculates the time since
        the last request and, if necessary, sleeps for a short duration to maintain
        a respectful request frequency.
        """
        current_time = time.time()
        time_since_last_request = current_time - self.last_request_time

        if time_since_last_request < self.rate_limit_delay:
            sleep_time = self.rate_limit_delay - time_since_last_request
            logger.debug(f"Rate limiting: sleeping for {sleep_time:.2f} seconds")
            time.sleep(sleep_time)

        self.last_request_time = time.time()

    def _handle_api_error(self, response: requests.Response) -> None:
        """
        Parses an error response from the API and raises a `RORAPIError`.

        This helper translates HTTP status codes into more descriptive error messages
        and includes any error details provided in the API response body.

        Args:
            response: The `requests.Response` object from the failed API call.

        Raises:
            RORAPIError: An exception containing the status code and a descriptive message.
        """
        error_messages = {
            400: "Bad Request - Invalid query parameters",
            404: "Not Found - Organization not found",
            429: "Too Many Requests - Rate limited",
            500: "Internal Server Error - ROR API server error",
            502: "Bad Gateway - ROR API temporarily unavailable",
            503: "Service Unavailable - ROR API maintenance",
        }

        message = error_messages.get(
            response.status_code, f"HTTP {response.status_code}: {response.reason}"
        )

        try:
            # Try to get more detailed error from response body
            error_data = response.json()
            if "message" in error_data:
                message += f" - {error_data['message']}"
        except (ValueError, KeyError):
            # Response body is not JSON or doesn't contain message
            pass

        raise RORAPIError(response.status_code, message)

    def _extract_ror_id(self, ror_url: str) -> Optional[str]:
        """
        Extracts the 9-character ROR ID from a full ROR URL.

        Example: "https://ror.org/01an7z862" -> "01an7z862"

        Args:
            ror_url: The full URL of a ROR record.

        Returns:
            The extracted ROR ID as a string, or None if the URL format is invalid.
        """
        if not ror_url:
            return None

        # Match ROR URL pattern: https://ror.org/XXXXXXXXX
        ror_pattern = r"https://ror\.org/([a-z0-9]{9})"
        match = re.match(ror_pattern, ror_url)

        if match:
            return match.group(1)

        logger.warning(f"Invalid ROR URL format: {ror_url}")
        return None

    def _find_preferred_name(self, names: List[Dict[str, Any]]) -> Optional[str]:
        """
        Finds the preferred display name from the list of names in a ROR record.

        The ROR API provides multiple names for an organization (aliases, acronyms, etc.).
        This method uses a defined priority to find the best one for display:
        1. The name explicitly marked as "preferred".
        2. The name with the type "Label".
        3. The first name in the list as a fallback.

        Args:
            names: The list of name objects from a ROR API response.

        Returns:
            The preferred name as a string, or None if the list is empty.
        """
        if not names:
            return None

        # First, look for names marked as preferred
        for name in names:
            if name.get("preferred", False):
                return name.get("value")

        # If no preferred name, look for "Label" type names
        for name in names:
            types = name.get("types", [])
            if "Label" in types:
                return name.get("value")

        # If neither preferred nor Label type found, return first name
        return names[0].get("value") if names else None

    def _validate_ror_id_format(self, ror_id: str) -> bool:
        """
        Validates that a string conforms to the ROR ID format (9 lowercase alphanumeric chars).

        Args:
            ror_id: The ROR ID string to validate.

        Returns:
            True if the format is valid, False otherwise.
        """
        if not ror_id:
            return False

        # ROR IDs are 9 characters: lowercase letters and digits
        ror_id_pattern = r"^[a-z0-9]{9}$"
        return bool(re.match(ror_id_pattern, ror_id))

    def _process_organization_item(
        self, item: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Transforms a raw organization item from the ROR API into a standardized dictionary.

        This method extracts the key fields needed by the application (ROR ID, canonical name,
        country, types) and structures them into a clean, predictable format.

        Args:
            item: A single organization dictionary from the 'items' list in a ROR API response.

        Returns:
            A dictionary containing the processed and standardized organization data,
            or None if the input item is invalid or missing essential fields.
        """
        try:
            # Extract ROR ID from URL
            ror_url = item.get("id")
            ror_id = self._extract_ror_id(ror_url) if ror_url else None

            if not ror_id:
                logger.warning(f"Could not extract ROR ID from: {ror_url}")
                return None

            # Find preferred name
            names = item.get("names", [])
            canonical_name = self._find_preferred_name(names)

            if not canonical_name:
                logger.warning(f"No preferred name found for ROR ID: {ror_id}")
                return None

            # Extract country information from locations
            locations = item.get("locations", [])
            country = {"country_code": None, "country_name": None}
            if locations:
                geonames_details = locations[0].get("geonames_details", {})
                country = {
                    "country_code": geonames_details.get("country_code"),
                    "country_name": geonames_details.get("country_name"),
                }

            # Extract organization types
            org_types = item.get("types", [])

            # Build result dictionary
            result = {
                "ror_id": ror_id,
                "canonical_name": canonical_name,
                "country": country,
                "types": org_types,
            }

            return result

        except Exception as e:
            logger.error(f"Error processing organization item: {e}")
            return None

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((requests.RequestException, RORAPIError)),
    )
    def search_organization_by_affiliation(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Searches for an organization using a name or affiliation string.

        This method uses the ROR API's `query` parameter, which performs a fuzzy match
        and is well-suited for finding organizations from potentially messy affiliation text.
        It returns the first and most relevant result found by the API. The method includes
        retry logic to handle transient network or API errors.

        Args:
            name: The organization name or affiliation string to search for.

        Returns:
            A dictionary containing the standardized data for the best-matched organization,
            or None if no organization is found or an error occurs.

        Raises:
            RORClientTimeoutError: If the request times out after all retries.
            RORAPIError: If the API returns a persistent error status code.
        """
        if not name or not name.strip():
            logger.warning("Empty organization name provided for search")
            return None

        try:
            self._enforce_rate_limit()

            # Prepare search parameters for fuzzy matching
            params = {"query": name.strip()}

            logger.info(f"Searching ROR for organization: {name}")
            logger.debug(f"Request URL: {self.base_url} with params: {params}")

            # Make API request
            response = self.session.get(
                self.base_url, params=params, timeout=self.timeout
            )

            # Check for API errors
            if response.status_code != 200:
                self._handle_api_error(response)

            # Parse JSON response
            try:
                data = response.json()
            except ValueError as e:
                logger.error(f"Invalid JSON response from ROR API: {e}")
                return None

            # Check response structure
            if not isinstance(data, dict):
                logger.error(f"Unexpected response format from ROR API: {type(data)}")
                return None

            items = data.get("items", [])
            if not items:
                logger.info(f"No organizations found for: {name}")
                return None

            # Process the first (best) match
            result = self._process_organization_item(items[0])

            if result:
                logger.info(
                    f"Found organization: {result['canonical_name']} (ROR ID: {result['ror_id']})"
                )
            else:
                logger.warning(f"Failed to process organization data for: {name}")

            return result

        except requests.exceptions.Timeout:
            logger.error(f"Timeout searching for organization: {name}")
            raise RORClientTimeoutError(f"Request timed out after {self.timeout}s")
        except requests.exceptions.RequestException as e:
            logger.error(f"Request error searching for organization {name}: {e}")
            raise
        except RORAPIError:
            raise  # Re-raise ROR API errors
        except Exception as e:
            logger.error(f"Unexpected error searching for organization {name}: {e}")
            return None

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((requests.RequestException, RORAPIError)),
    )
    def get_organization_by_id(self, ror_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves a specific organization by its unique ROR ID.

        This method can accept either a 9-character ROR ID or a full ROR URL. It fetches
        the exact record for that ID. The method includes retry logic to handle
        transient network or API errors.

        Args:
            ror_id: The 9-character ROR ID (e.g., "01an7q238") or the full ROR URL.

        Returns:
            A dictionary containing the standardized data for the organization, or None
            if the ID is not found or an error occurs.

        Raises:
            RORClientTimeoutError: If the request times out after all retries.
            RORAPIError: If the API returns a persistent error status code.
        """
        if not ror_id:
            logger.warning("Empty ROR ID provided")
            return None

        # If full URL provided, extract ID
        if ror_id.startswith("https://ror.org/"):
            extracted_id = self._extract_ror_id(ror_id)
            if not extracted_id:
                logger.error(f"Invalid ROR URL format: {ror_id}")
                return None
            ror_id = extracted_id

        # Validate ROR ID format
        if not self._validate_ror_id_format(ror_id):
            logger.error(f"Invalid ROR ID format: {ror_id}")
            return None

        try:
            self._enforce_rate_limit()

            # Construct URL for specific organization
            url = f"{self.base_url}/{ror_id}"

            logger.info(f"Retrieving ROR organization by ID: {ror_id}")
            logger.debug(f"Request URL: {url}")

            # Make API request
            response = self.session.get(url, timeout=self.timeout)

            # Check for API errors
            if response.status_code != 200:
                if response.status_code == 404:
                    logger.info(f"Organization not found for ROR ID: {ror_id}")
                    return None
                else:
                    self._handle_api_error(response)

            # Parse JSON response
            try:
                data = response.json()
            except ValueError as e:
                logger.error(f"Invalid JSON response from ROR API: {e}")
                return None

            # Process the organization data
            result = self._process_organization_item(data)

            if result:
                logger.info(
                    f"Retrieved organization: {result['canonical_name']} (ROR ID: {result['ror_id']})"
                )
            else:
                logger.warning(
                    f"Failed to process organization data for ROR ID: {ror_id}"
                )

            return result

        except requests.exceptions.Timeout:
            logger.error(f"Timeout retrieving organization by ID: {ror_id}")
            raise RORClientTimeoutError(f"Request timed out after {self.timeout}s")
        except requests.exceptions.RequestException as e:
            logger.error(f"Request error retrieving organization {ror_id}: {e}")
            raise
        except RORAPIError:
            raise  # Re-raise ROR API errors
        except Exception as e:
            logger.error(f"Unexpected error retrieving organization {ror_id}: {e}")
            return None


# Convenience functions for direct usage
def search_organization_by_affiliation(name: str) -> Optional[Dict[str, Any]]:
    """
    A convenience function for performing a one-off search for an organization.

    This function instantiates a `RORClient` and calls its `search_organization_by_affiliation`
    method. It is useful for simple, single searches where managing a client
    instance is not necessary.

    Args:
        name: The organization name or affiliation string to search for.

    Returns:
        A dictionary with organization data if found, otherwise None.
    """
    client = RORClient()
    return client.search_organization_by_affiliation(name)


def get_organization_by_id(ror_id: str) -> Optional[Dict[str, Any]]:
    """
    A convenience function for performing a one-off retrieval of an organization by its ID.

    This function instantiates a `RORClient` and calls its `get_organization_by_id`
    method. It is useful for simple, single lookups where managing a client
    instance is not necessary.

    Args:
        ror_id: The ROR ID or full ROR URL of the organization.

    Returns:
        A dictionary with organization data if found, otherwise None.
    """
    client = RORClient()
    return client.get_organization_by_id(ror_id)


def main():
    """A simple main function to demonstrate and test the ROR client functionality."""
    setup_logging()

    client = RORClient()

    # Test search by affiliation
    logger.info("Testing search by affiliation...")
    result = client.search_organization_by_affiliation(
        "University of California Berkeley"
    )
    if result:
        print(f"Search result: {result}")
    else:
        print("No organization found")

    # Test get by ID
    logger.info("Testing get by ID...")
    result = client.get_organization_by_id("01an7q238")  # UC Berkeley (correct ID)
    if result:
        print(f"Get by ID result: {result}")
    else:
        print("Organization not found")


if __name__ == "__main__":
    main()
