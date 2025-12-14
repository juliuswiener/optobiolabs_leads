"""
NamSor API client for name parsing and splitting.

This module provides a client for the NamSor API to split full names into
first and last names, with optional geographic context for improved accuracy.
"""

from __future__ import annotations

import os
import logging
import requests
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class SplitNameResult:
    """Result from NamSor name splitting."""
    first_name: str
    last_name: str
    score: float
    script: Optional[str] = None
    name_parser_type: Optional[str] = None
    name_parser_type_alt: Optional[str] = None


class NamSorClient:
    """
    Client for NamSor name parsing API.

    Provides methods to split full names into first and last names,
    with optional geographic context for improved accuracy.
    """

    BASE_URL = "https://v2.namsor.com/NamSorAPIv2/api2/json"

    def __init__(self, api_key: Optional[str] = None, skip_api_key_check: bool = False):
        """
        Initialize NamSor client.

        Args:
            api_key: NamSor API key (if not provided, reads from NAMSOR_API_KEY env var)
            skip_api_key_check: If True, allows initialization without API key (for testing)
        """
        self.api_key = api_key or os.getenv("NAMSOR_API_KEY")

        if not self.api_key and not skip_api_key_check:
            logger.warning(
                "NamSor API key not found. Name splitting will be skipped. "
                "Set NAMSOR_API_KEY environment variable to enable this feature."
            )
            self.api_key = None

        self.headers = {
            "X-API-KEY": self.api_key if self.api_key else "",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

    def split_name(
        self,
        full_name: str,
        country_code: Optional[str] = None
    ) -> Optional[SplitNameResult]:
        """
        Split a full name into first and last names.

        Args:
            full_name: Full name to split
            country_code: Optional ISO 3166-1 alpha-2 country code for better accuracy

        Returns:
            SplitNameResult if successful, None otherwise

        Example:
            >>> client = NamSorClient()
            >>> result = client.split_name("Karl Deisseroth", "US")
            >>> print(f"{result.first_name} {result.last_name}")
            Karl Deisseroth
        """
        if not full_name or not full_name.strip():
            logger.warning("Empty name provided to split_name")
            return None

        # Use batch endpoint with single name (NamSor deprecated the single-name GET endpoints)
        name_dict = {"name": full_name}
        if country_code:
            name_dict["countryIso2"] = country_code

        results = self.split_names_batch(
            names=[name_dict],
            use_geo=bool(country_code)
        )

        # Return first result or None
        return results[0] if results and results[0] else None

    def split_names_batch(
        self,
        names: List[Dict[str, str]],
        use_geo: bool = False
    ) -> List[Optional[SplitNameResult]]:
        """
        Split multiple names in a batch request.

        Args:
            names: List of name dicts with 'name' and optionally 'countryIso2' keys
                   Example: [{"name": "John Doe", "countryIso2": "US"}, ...]
            use_geo: Whether to use geographic context (requires countryIso2 in each dict)

        Returns:
            List of SplitNameResult objects (or None for failures)

        Example:
            >>> client = NamSorClient()
            >>> names = [
            ...     {"name": "Karl Deisseroth", "countryIso2": "US"},
            ...     {"name": "Ed Boyden", "countryIso2": "US"}
            ... ]
            >>> results = client.split_names_batch(names, use_geo=True)
        """
        if not names:
            return []

        # Filter out empty or invalid names
        valid_names = []
        name_index_map = []  # Maps valid_names index to original names index

        for i, name_dict in enumerate(names):
            name = name_dict.get("name", "")
            if name and isinstance(name, str) and name.strip():
                valid_names.append(name_dict)
                name_index_map.append(i)
            else:
                logger.warning(f"Skipping invalid name at index {i}: {name_dict}")

        if not valid_names:
            logger.warning("No valid names to process after filtering")
            return [None] * len(names)

        # Check if API key is available
        if not self.api_key:
            logger.debug("NamSor API key not available, skipping name splitting")
            return [None] * len(names)

        try:
            # Check if all names have country codes (for geo endpoint)
            all_have_country = all(name_dict.get("countryIso2") for name_dict in valid_names)

            # Prepare request payload based on endpoint
            if all_have_country:
                # Use geo endpoint for better precision (5/5 stars)
                url = f"{self.BASE_URL}/parseNameGeoBatch"
                payload = {
                    "personalNames": [
                        {
                            "id": str(i),
                            "name": name_dict.get("name", "").strip(),
                            "countryIso2": name_dict.get("countryIso2")  # Required for geo endpoint
                        }
                        for i, name_dict in enumerate(valid_names)
                    ]
                }
                logger.debug("Using parseNameGeoBatch endpoint (higher precision)")
            else:
                # Use basic endpoint without country codes
                url = f"{self.BASE_URL}/parseNameBatch"
                payload = {
                    "personalNames": [
                        {
                            "id": str(i),
                            "name": name_dict.get("name", "").strip()
                            # No countryIso2 for basic endpoint
                        }
                        for i, name_dict in enumerate(valid_names)
                    ]
                }
                logger.debug("Using parseNameBatch endpoint (basic precision)")

            logger.debug(f"Calling NamSor batch API: {url} with {len(valid_names)} valid names")
            logger.debug(f"Sample payload: {payload['personalNames'][:2] if payload['personalNames'] else 'empty'}")

            response = requests.post(url, headers=self.headers, json=payload, timeout=30)
            response.raise_for_status()

            logger.debug(f"NamSor API response status: {response.status_code}")

            # Parse JSON response with error handling
            try:
                data = response.json()
                logger.debug(f"NamSor API returned {len(data.get('personalNames', []))} results")
            except Exception as e:
                logger.error(f"NamSor API response.json() failed: {e}")
                logger.error(f"  Response text: {response.text[:500]}")
                return [None] * len(names)

            # Check if response is valid
            if not data or not isinstance(data, dict):
                logger.error(f"NamSor API returned invalid response: {data}")
                return [None] * len(names)

            # Log a sample response for debugging
            if data.get("personalNames") and len(data["personalNames"]) > 0:
                logger.debug(f"Sample response item: {data['personalNames'][0]}")

            # Parse results for valid names
            valid_results = []

            for item in data.get("personalNames", []):
                try:
                    if "firstLastName" in item and item["firstLastName"] is not None:
                        first_last = item["firstLastName"]
                        # Check if first_last is a dict before calling .get()
                        if isinstance(first_last, dict):
                            valid_results.append(SplitNameResult(
                                first_name=first_last.get("firstName", ""),
                                last_name=first_last.get("lastName", ""),
                                score=item.get("score", 0.0),
                                script=item.get("script"),
                                name_parser_type=item.get("nameParserType"),
                                name_parser_type_alt=item.get("nameParserTypeAlt")
                            ))
                        else:
                            logger.warning(f"firstLastName is not a dict: {type(first_last)}")
                            valid_results.append(None)
                    elif item.get("firstName") or item.get("lastName"):
                        # Fallback to top-level fields if available
                        valid_results.append(SplitNameResult(
                            first_name=item.get("firstName", ""),
                            last_name=item.get("lastName", ""),
                            score=item.get("score", 0.0),
                            script=item.get("script"),
                            name_parser_type=item.get("nameParserType"),
                            name_parser_type_alt=item.get("nameParserTypeAlt")
                        ))
                    else:
                        # No usable data in this item
                        logger.debug(f"No usable name data in item: {item.get('name', 'unknown')}")
                        valid_results.append(None)
                except Exception as e:
                    logger.error(f"Error parsing NamSor result item: {e}")
                    logger.debug(f"  Problematic item: {item}")
                    valid_results.append(None)

            # Map results back to original indices
            # (for names that were filtered out, insert None)
            final_results = [None] * len(names)
            for valid_idx, original_idx in enumerate(name_index_map):
                if valid_idx < len(valid_results):
                    final_results[original_idx] = valid_results[valid_idx]

            return final_results

        except requests.exceptions.HTTPError as e:
            logger.error(f"NamSor batch API HTTP error: {e}")
            # Log response details for debugging
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_body = e.response.text
                    logger.error(f"  Response status: {e.response.status_code}")
                    logger.error(f"  Response body: {error_body[:500]}")  # First 500 chars
                except Exception:
                    pass
            return [None] * len(names)
        except Exception as e:
            logger.error(f"Error calling NamSor batch API: {e}")
            logger.debug(f"  Payload was: {payload}")
            return [None] * len(names)


if __name__ == "__main__":
    # Test the client
    logging.basicConfig(level=logging.INFO)

    client = NamSorClient()

    # Test single name split
    print("Testing single name split:")
    result = client.split_name("Karl Deisseroth")
    if result:
        print(f"  First name: {result.first_name}")
        print(f"  Last name: {result.last_name}")
        print(f"  Score: {result.score}")

    # Test with geographic context
    print("\nTesting with geographic context:")
    result = client.split_name("Karl Deisseroth", "US")
    if result:
        print(f"  First name: {result.first_name}")
        print(f"  Last name: {result.last_name}")
        print(f"  Score: {result.score}")

    # Test batch
    print("\nTesting batch split:")
    names = [
        {"name": "Karl Deisseroth", "countryIso2": "US"},
        {"name": "Ed Boyden", "countryIso2": "US"},
        {"name": "Viviana Gradinaru", "countryIso2": "US"}
    ]
    results = client.split_names_batch(names, use_geo=True)
    for i, result in enumerate(results):
        if result:
            print(f"  {names[i]['name']}: {result.first_name} {result.last_name} (score: {result.score})")
