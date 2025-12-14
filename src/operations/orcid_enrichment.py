"""
ORCID enrichment for researchers.

Uses ORCID API to fetch researcher profile data including:
- Bio and research interests
- Employment history
- Education
- Works (publications)
- Funding
- Peer reviews
- External identifiers

Two modes supported:
1. Public API (no authentication) - reads public data only
2. Member API (with client credentials) - reads more complete data if member credentials provided
"""

import logging
import time
import requests
from typing import Dict, List, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class ORCIDEnricher:
    """Enrich researchers with ORCID data."""

    # API endpoints
    PUBLIC_API_BASE = "https://pub.orcid.org/v3.0"
    MEMBER_API_BASE = "https://api.orcid.org/v3.0"
    SANDBOX_API_BASE = "https://sandbox.orcid.org/v3.0"

    # OAuth endpoints
    TOKEN_URL = "https://orcid.org/oauth/token"
    SANDBOX_TOKEN_URL = "https://sandbox.orcid.org/oauth/token"

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        use_sandbox: bool = False,
        use_member_api: bool = False,
        rate_limit: float = 0.5,
    ):
        """
        Initialize ORCID enricher.

        Args:
            client_id: ORCID client ID (for Member API)
            client_secret: ORCID client secret (for Member API)
            use_sandbox: Use sandbox environment for testing
            use_member_api: Force use of Member API with client credentials (requires Member credentials)
            rate_limit: Seconds to wait between requests (default: 0.5)
        """
        self.client_id = client_id
        self.client_secret = client_secret
        self.use_sandbox = use_sandbox
        self.use_member_api = use_member_api
        self.rate_limit = rate_limit
        self.session = requests.Session()
        self.access_token = None

        # Set base URL
        if use_sandbox:
            self.api_base = self.SANDBOX_API_BASE
            self.token_url = self.SANDBOX_TOKEN_URL
        elif use_member_api and client_id and client_secret:
            # Use Member API with client credentials
            # NOTE: This requires actual Member API credentials (not APP- credentials)
            # Public API credentials (starting with APP-) will get 403 errors
            self.api_base = self.MEMBER_API_BASE
            self.token_url = self.TOKEN_URL
            logger.info("Using ORCID Member API with client credentials")

            # Validate credentials are likely Member credentials
            if client_id.startswith("APP-"):
                logger.warning(
                    f"Client ID '{client_id}' appears to be Public API credentials (starts with APP-). "
                    "Member API requires institutional membership credentials. "
                    "Falling back to Public API."
                )
                self.api_base = self.PUBLIC_API_BASE
                self.token_url = None
        else:
            # Use Public API (no auth needed, works with any credentials)
            self.api_base = self.PUBLIC_API_BASE
            self.token_url = None
            if client_id and client_secret and not use_member_api:
                logger.info(
                    "ORCID credentials provided but using Public API. "
                    "Set use_member_api=True to use Member API (requires Member credentials)."
                )

        # Set default headers
        self.session.headers.update({
            "Accept": "application/json",
            "User-Agent": "OptoLeads/1.0 (mailto:contact@example.com)"
        })

    def _get_access_token(self) -> Optional[str]:
        """
        Get access token for Member API using client credentials.

        This is NOT the 3-legged OAuth flow - it's a 2-legged flow for
        server-to-server authentication.

        Returns:
            Access token or None if failed
        """
        if not self.client_id or not self.client_secret:
            return None

        if self.access_token:
            return self.access_token

        try:
            response = self.session.post(
                self.token_url,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "client_credentials",
                    "scope": "/read-public"
                },
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/x-www-form-urlencoded"
                }
            )
            response.raise_for_status()

            token_data = response.json()
            self.access_token = token_data.get("access_token")
            logger.info(f"Obtained ORCID access token (expires in {token_data.get('expires_in')} seconds)")

            return self.access_token

        except Exception as e:
            logger.error(f"Failed to get ORCID access token: {e}")
            return None

    def _make_request(self, endpoint: str) -> Optional[Dict[str, Any]]:
        """
        Make request to ORCID API with rate limiting.

        Args:
            endpoint: API endpoint path (e.g., "0000-0001-2345-6789/record")

        Returns:
            Response data or None
        """
        # Rate limiting
        time.sleep(self.rate_limit)

        url = f"{self.api_base}/{endpoint}"

        # Add authorization header if using Member/Sandbox API
        # Public API doesn't need authentication
        headers = {}
        if self.token_url:  # Only if we have a token URL (Member/Sandbox API)
            token = self._get_access_token()
            if token:
                headers["Authorization"] = f"Bearer {token}"

        try:
            response = self.session.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            return response.json()

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                logger.debug(f"ORCID record not found: {endpoint}")
            else:
                logger.error(f"HTTP error fetching ORCID data: {e}")
            return None

        except Exception as e:
            logger.error(f"Error fetching ORCID data from {url}: {e}")
            return None

    def normalize_orcid(self, orcid: str) -> str:
        """
        Normalize ORCID ID to standard format (XXXX-XXXX-XXXX-XXXX).

        Args:
            orcid: ORCID ID in any format

        Returns:
            Normalized ORCID ID
        """
        # Remove common prefixes
        orcid = orcid.replace("https://orcid.org/", "")
        orcid = orcid.replace("http://orcid.org/", "")
        orcid = orcid.replace("orcid.org/", "")

        # Remove spaces and hyphens
        orcid = orcid.replace(" ", "").replace("-", "")

        # Add hyphens in standard positions
        if len(orcid) == 16:
            return f"{orcid[0:4]}-{orcid[4:8]}-{orcid[8:12]}-{orcid[12:16]}"

        return orcid

    def get_record(self, orcid: str) -> Optional[Dict[str, Any]]:
        """
        Fetch complete ORCID record.

        Args:
            orcid: ORCID identifier

        Returns:
            Complete ORCID record or None
        """
        orcid = self.normalize_orcid(orcid)
        return self._make_request(f"{orcid}/record")

    def get_person(self, orcid: str) -> Optional[Dict[str, Any]]:
        """
        Fetch person section (bio, name, emails, etc.).

        Args:
            orcid: ORCID identifier

        Returns:
            Person data or None
        """
        orcid = self.normalize_orcid(orcid)
        return self._make_request(f"{orcid}/person")

    def get_works(self, orcid: str) -> Optional[Dict[str, Any]]:
        """
        Fetch works (publications) section.

        Args:
            orcid: ORCID identifier

        Returns:
            Works data or None
        """
        orcid = self.normalize_orcid(orcid)
        return self._make_request(f"{orcid}/works")

    def get_employments(self, orcid: str) -> Optional[Dict[str, Any]]:
        """
        Fetch employment history.

        Args:
            orcid: ORCID identifier

        Returns:
            Employment data or None
        """
        orcid = self.normalize_orcid(orcid)
        return self._make_request(f"{orcid}/employments")

    def get_educations(self, orcid: str) -> Optional[Dict[str, Any]]:
        """
        Fetch education history.

        Args:
            orcid: ORCID identifier

        Returns:
            Education data or None
        """
        orcid = self.normalize_orcid(orcid)
        return self._make_request(f"{orcid}/educations")

    def enrich_researcher(self, researcher: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enrich researcher with ORCID data.

        Args:
            researcher: Researcher dict (must have 'orcid' field)

        Returns:
            Enriched researcher dict
        """
        orcid = researcher.get("orcid")
        if not orcid:
            logger.debug("No ORCID ID provided for researcher enrichment")
            return researcher

        orcid = self.normalize_orcid(orcid)

        try:
            # Fetch person data (bio, name, etc.)
            person_data = self.get_person(orcid)

            # Fetch works (publications)
            works_data = self.get_works(orcid)

            # Fetch employment
            employment_data = self.get_employments(orcid)

            # Fetch education
            education_data = self.get_educations(orcid)

            if not any([person_data, works_data, employment_data, education_data]):
                logger.debug(f"No ORCID data found for {orcid}")
                return researcher

            # Store complete ORCID data
            enriched = researcher.copy()
            enriched["orcid_data"] = {
                "orcid": orcid,
                "fetched_at": datetime.utcnow().isoformat(),
            }

            if person_data:
                enriched["orcid_data"]["person"] = person_data

            if works_data:
                enriched["orcid_data"]["works"] = works_data
                # Extract work count
                if "group" in works_data:
                    enriched["orcid_works_count"] = len(works_data["group"])

            if employment_data:
                enriched["orcid_data"]["employments"] = employment_data
                # Extract current employment
                if "affiliation-group" in employment_data:
                    groups = employment_data["affiliation-group"]
                    if groups:
                        # Get most recent employment
                        latest = groups[0]
                        if "summaries" in latest and latest["summaries"]:
                            summary = latest["summaries"][0]
                            if "employment-summary" in summary:
                                emp = summary["employment-summary"]
                                if "organization" in emp:
                                    org = emp["organization"]
                                    enriched["orcid_current_employer"] = org.get("name")

            if education_data:
                enriched["orcid_data"]["educations"] = education_data

            # Mark as enriched
            if "enrichment_sources" not in enriched:
                enriched["enrichment_sources"] = []
            if "orcid" not in enriched["enrichment_sources"]:
                enriched["enrichment_sources"].append("orcid")

            logger.debug(f"ORCID enriched: {orcid}")
            return enriched

        except Exception as e:
            logger.error(f"Error enriching researcher with ORCID {orcid}: {e}")
            return researcher


def enrich_researchers_with_orcid(
    researchers: List[Dict[str, Any]],
    client_id: Optional[str] = None,
    client_secret: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Enrich multiple researchers with ORCID data.

    Args:
        researchers: List of researcher dicts (each should have 'orcid' field)
        client_id: Optional ORCID client ID for Member API
        client_secret: Optional ORCID client secret for Member API

    Returns:
        List of enriched researchers
    """
    enricher = ORCIDEnricher(client_id=client_id, client_secret=client_secret)

    enriched_researchers = []
    enriched_count = 0

    for researcher in researchers:
        if researcher.get("orcid"):
            enriched = enricher.enrich_researcher(researcher)
            if "orcid_data" in enriched:
                enriched_count += 1
            enriched_researchers.append(enriched)
        else:
            enriched_researchers.append(researcher)

    logger.info(f"ORCID enrichment complete: {enriched_count}/{len(researchers)} researchers enriched")

    return enriched_researchers
