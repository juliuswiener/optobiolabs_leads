"""
ProxyCurl Enrichment Service

This module provides functionality to enrich person and organization leads
with detailed LinkedIn profile data using the ProxyCurl API.
"""

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

# ProxyCurl SDK imports
try:
    from proxycurl.asyncio import Proxycurl as AsyncProxycurl

    # Try to import sync version, fallback to async if not available
    try:
        from proxycurl import Proxycurl
    except ImportError:
        # Use async version as fallback for sync operations
        Proxycurl = AsyncProxycurl
        logger = logging.getLogger(__name__)
        logger.warning("Sync Proxycurl not available, using AsyncProxycurl as fallback")
except ImportError:
    raise ImportError(
        "proxycurl-py package is required. Install with: pip install 'proxycurl-py[asyncio]'"
    )

# Local imports
from ..shared.config import (
    PROXYCURL_API_KEY,
    PROXYCURL_ENABLE_COMPANY_ENRICHMENT,
    PROXYCURL_ENABLE_PERSON_ENRICHMENT,
    PROXYCURL_RATE_LIMIT_REQUESTS_PER_MINUTE,
    PROXYCURL_TIMEOUT_SECONDS,
)
from ..shared.logging_setup import log_with_context, set_correlation_id, setup_logging
from ..shared.mongo_handler import (
    get_leads_needing_enrichment,
    get_organizations_needing_enrichment,
    update_lead_with_proxycurl_data,
    update_organization_with_proxycurl_data,
)
from ..shared.pydantic_models import ProxyCurlCompanyData, ProxyCurlPersonData

# Setup logging
logger = logging.getLogger(__name__)


class ProxyCurlAPIError(Exception):
    """Custom exception for ProxyCurl API errors"""

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(f"ProxyCurl API Error {status_code}: {message}")


class RateLimitError(Exception):
    """Exception for rate limit exceeded"""

    pass


class ProxyCurlEnrichmentService:
    """
    Service for enriching leads and organizations with ProxyCurl LinkedIn data.

    Handles rate limiting, error handling, and batch processing of enrichment requests.
    """

    def __init__(self, runtime_params: Optional[Dict[str, Any]] = None):
        """Initialize the ProxyCurl enrichment service."""
        self.api_key = PROXYCURL_API_KEY
        self.rate_limit = PROXYCURL_RATE_LIMIT_REQUESTS_PER_MINUTE
        self.timeout = PROXYCURL_TIMEOUT_SECONDS

        # Apply runtime parameters if provided
        if runtime_params:
            self.person_enrichment_enabled = runtime_params.get(
                "enablePersons", PROXYCURL_ENABLE_PERSON_ENRICHMENT
            )
            self.company_enrichment_enabled = runtime_params.get(
                "enableCompanies", PROXYCURL_ENABLE_COMPANY_ENRICHMENT
            )
        else:
            self.person_enrichment_enabled = PROXYCURL_ENABLE_PERSON_ENRICHMENT
            self.company_enrichment_enabled = PROXYCURL_ENABLE_COMPANY_ENRICHMENT

        # Rate limiting tracking
        self.requests_per_minute = []
        self.last_request_time = 0

        # Task cancellation support
        self.cancelled = False

        # Initialize ProxyCurl client
        self.proxycurl = Proxycurl(api_key=self.api_key)

        logger.info(f"ProxyCurl Enrichment Service initialized")
        logger.info(
            f"Person enrichment: {'enabled' if self.person_enrichment_enabled else 'disabled'}"
        )
        logger.info(
            f"Company enrichment: {'enabled' if self.company_enrichment_enabled else 'disabled'}"
        )
        logger.info(f"Rate limit: {self.rate_limit} requests/minute")

    def _enforce_rate_limit(self):
        """Enforce rate limiting to stay within ProxyCurl limits."""
        current_time = time.time()

        # Remove requests older than 1 minute
        self.requests_per_minute = [
            req_time
            for req_time in self.requests_per_minute
            if current_time - req_time < 60
        ]

        # Check if we're at the rate limit
        if len(self.requests_per_minute) >= self.rate_limit:
            # Calculate wait time until oldest request is >1 minute old
            oldest_request = min(self.requests_per_minute)
            wait_time = 60 - (current_time - oldest_request) + 1  # +1 for safety margin

            if wait_time > 0:
                logger.warning(
                    f"Rate limit reached. Waiting {wait_time:.1f} seconds..."
                )
                time.sleep(wait_time)

        # Add current request to tracking
        self.requests_per_minute.append(current_time)
        self.last_request_time = current_time

    def _handle_api_error(self, status_code: int, response: Dict[str, Any]) -> None:
        """Handle ProxyCurl API errors with appropriate exceptions."""
        error_messages = {
            400: "Bad Request - Invalid parameters provided",
            401: "Unauthorized - Invalid API Key",
            403: "Forbidden - Insufficient credits",
            404: "Not Found - The requested resource could not be found",
            410: "Gone - API endpoint is deprecated",
            429: "Too Many Requests - Rate limited or capacity issue",
            500: "Internal Server Error - Error on the Proxycurl API side",
            503: "Service Unavailable - Enrichment failed, retry the request",
        }

        message = error_messages.get(status_code, f"Unknown error: {response}")

        if status_code == 429:
            raise RateLimitError(message)
        else:
            raise ProxyCurlAPIError(status_code, message)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((RateLimitError, ProxyCurlAPIError)),
    )
    def enrich_person_profile(self, linkedin_url: str) -> Optional[ProxyCurlPersonData]:
        """
        Enrich a person's profile using ProxyCurl Person Profile endpoint.

        Args:
            linkedin_url: LinkedIn profile URL to enrich

        Returns:
            ProxyCurlPersonData object if successful, None if failed
        """
        if not self.person_enrichment_enabled:
            logger.debug("Person enrichment is disabled")
            return None

        if not linkedin_url or not linkedin_url.strip():
            logger.warning("Empty LinkedIn URL provided for person enrichment")
            return None

        try:
            self._enforce_rate_limit()

            logger.info(f"Enriching person profile: {linkedin_url}")

            # Call ProxyCurl Person Profile endpoint with priority parameters
            response = self.proxycurl.linkedin.person.get(
                linkedin_profile_url=linkedin_url,
                extra="include",  # Includes gender, birth date, industry, interests (1 extra credit)
                personal_contact_number="include",  # Includes personal phone numbers (1 extra credit per number)
                personal_email="include",  # Includes personal email addresses (1 extra credit per email)
                skills="include",  # Includes skills data (1 extra credit)
                use_cache="if-present",  # Use cache if available
                fallback_to_cache="on-error",  # Use cache if fresh fetch fails
            )

            # Check for API errors
            if hasattr(response, "status_code") and response.status_code != 200:
                self._handle_api_error(response.status_code, response.__dict__)

            # Parse and validate response
            if response and hasattr(response, "__dict__"):
                person_data = ProxyCurlPersonData(**response.__dict__)
                logger.info(
                    f"Successfully enriched person profile: {person_data.full_name or 'Unknown'}"
                )
                return person_data
            else:
                logger.warning(
                    f"Empty response from ProxyCurl for person: {linkedin_url}"
                )
                return None

        except ProxyCurlAPIError as e:
            if e.status_code == 404:
                logger.info(f"Person profile not found: {linkedin_url}")
                return None  # 404 is not an error for our purposes
            else:
                logger.error(
                    f"ProxyCurl API error enriching person {linkedin_url}: {e}"
                )
                raise
        except RateLimitError as e:
            logger.warning(f"Rate limit error enriching person {linkedin_url}: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error enriching person {linkedin_url}: {e}")
            return None

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((RateLimitError, ProxyCurlAPIError)),
    )
    def enrich_company_profile(
        self, linkedin_url: str
    ) -> Optional[ProxyCurlCompanyData]:
        """
        Enrich a company's profile using ProxyCurl Company Profile endpoint.

        Args:
            linkedin_url: LinkedIn company profile URL to enrich

        Returns:
            ProxyCurlCompanyData object if successful, None if failed
        """
        if not self.company_enrichment_enabled:
            logger.debug("Company enrichment is disabled")
            return None

        if not linkedin_url or not linkedin_url.strip():
            logger.warning("Empty LinkedIn URL provided for company enrichment")
            return None

        try:
            self._enforce_rate_limit()

            logger.info(f"Enriching company profile: {linkedin_url}")

            # Call ProxyCurl Company Profile endpoint with priority parameters
            response = self.proxycurl.linkedin.company.get(
                url=linkedin_url,
                categories="include",  # Includes Crunchbase categories (1 extra credit)
                funding_data="include",  # Includes funding rounds (1 extra credit)
                exit_data="include",  # Includes investment portfolio exits (1 extra credit)
                acquisitions="include",  # Includes acquisition data (1 extra credit)
                extra="include",  # Includes additional data (1 extra credit)
                use_cache="if-recent",  # Attempts fresh profile
                fallback_to_cache="on-error",  # Use cache if fresh fetch fails
            )

            # Check for API errors
            if hasattr(response, "status_code") and response.status_code != 200:
                self._handle_api_error(response.status_code, response.__dict__)

            # Parse and validate response
            if response and hasattr(response, "__dict__"):
                company_data = ProxyCurlCompanyData(**response.__dict__)
                logger.info(
                    f"Successfully enriched company profile: {company_data.name or 'Unknown'}"
                )
                return company_data
            else:
                logger.warning(
                    f"Empty response from ProxyCurl for company: {linkedin_url}"
                )
                return None

        except ProxyCurlAPIError as e:
            if e.status_code == 404:
                logger.info(f"Company profile not found: {linkedin_url}")
                return None  # 404 is not an error for our purposes
            else:
                logger.error(
                    f"ProxyCurl API error enriching company {linkedin_url}: {e}"
                )
                raise
        except RateLimitError as e:
            logger.warning(f"Rate limit error enriching company {linkedin_url}: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error enriching company {linkedin_url}: {e}")
            return None

    def enrich_leads_batch(self, limit: int = 50) -> Dict[str, int]:
        """
        Enrich a batch of leads with ProxyCurl person data.

        Args:
            limit: Maximum number of leads to process in this batch

        Returns:
            Dictionary with enrichment statistics
        """
        stats = {"processed": 0, "enriched": 0, "failed": 0, "skipped": 0}

        if not self.person_enrichment_enabled:
            logger.info("Person enrichment is disabled, skipping lead enrichment")
            return stats

        if self.cancelled:
            logger.info("Enrichment service cancelled, skipping lead enrichment")
            return stats

        try:
            # Get leads that need enrichment
            leads = get_leads_needing_enrichment(limit=limit)

            if not leads:
                logger.info("No leads found that need enrichment")
                return stats

            logger.info(f"Starting enrichment for {len(leads)} leads")

            for lead in leads:
                # Check for cancellation before processing each lead
                if self.cancelled:
                    logger.info(
                        f"Enrichment cancelled, stopping after {stats['processed']} leads processed"
                    )
                    break

                stats["processed"] += 1
                lead_id = str(lead["_id"])
                linkedin_url = lead.get("linkedin_url")

                if not linkedin_url:
                    logger.warning(f"Lead {lead_id} has no LinkedIn URL, skipping")
                    stats["skipped"] += 1
                    continue

                try:
                    # Enrich the person profile
                    person_data = self.enrich_person_profile(linkedin_url)

                    if person_data:
                        # Update the lead with ProxyCurl data
                        update_lead_with_proxycurl_data(
                            lead_id=lead_id, proxycurl_data=person_data.model_dump()
                        )
                        stats["enriched"] += 1
                        logger.info(f"Successfully enriched lead {lead_id}")
                    else:
                        stats["failed"] += 1
                        logger.warning(f"Failed to enrich lead {lead_id}")

                except Exception as e:
                    stats["failed"] += 1
                    logger.error(f"Error enriching lead {lead_id}: {e}")
                    continue

            logger.info(f"Batch enrichment completed. Stats: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Error in batch lead enrichment: {e}")
            return stats

    def enrich_organizations_batch(self, limit: int = 50) -> Dict[str, int]:
        """
        Enrich a batch of organizations with ProxyCurl company data.

        Args:
            limit: Maximum number of organizations to process in this batch

        Returns:
            Dictionary with enrichment statistics
        """
        stats = {"processed": 0, "enriched": 0, "failed": 0, "skipped": 0}

        if not self.company_enrichment_enabled:
            logger.info(
                "Company enrichment is disabled, skipping organization enrichment"
            )
            return stats

        if self.cancelled:
            logger.info(
                "Enrichment service cancelled, skipping organization enrichment"
            )
            return stats

        try:
            # Get organizations that need enrichment
            organizations = get_organizations_needing_enrichment(limit=limit)

            if not organizations:
                logger.info("No organizations found that need enrichment")
                return stats

            logger.info(f"Starting enrichment for {len(organizations)} organizations")

            for org in organizations:
                # Check for cancellation before processing each organization
                if self.cancelled:
                    logger.info(
                        f"Enrichment cancelled, stopping after {stats['processed']} organizations processed"
                    )
                    break

                stats["processed"] += 1
                org_id = str(org["_id"])
                linkedin_url = org.get("linkedin_url")

                if not linkedin_url:
                    logger.warning(
                        f"Organization {org_id} has no LinkedIn URL, skipping"
                    )
                    stats["skipped"] += 1
                    continue

                try:
                    # Enrich the company profile
                    company_data = self.enrich_company_profile(linkedin_url)

                    if company_data:
                        # Update the organization with ProxyCurl data
                        update_organization_with_proxycurl_data(
                            org_id=org_id, proxycurl_data=company_data.model_dump()
                        )
                        stats["enriched"] += 1
                        logger.info(f"Successfully enriched organization {org_id}")
                    else:
                        stats["failed"] += 1
                        logger.warning(f"Failed to enrich organization {org_id}")

                except Exception as e:
                    stats["failed"] += 1
                    logger.error(f"Error enriching organization {org_id}: {e}")
                    continue

            logger.info(f"Batch enrichment completed. Stats: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Error in batch organization enrichment: {e}")
            return stats

    def run_full_enrichment(
        self,
        batch_size: int = 50,
        max_batches: int = None,
        max_leads: int = None,
        progress_callback: Optional[Callable] = None,
        task_id: Optional[str] = None,
    ) -> Dict[str, Dict[str, int]]:
        """
        Run full enrichment for both leads and organizations with progress tracking.

        Args:
            batch_size: Number of records to process per batch
            max_batches: Maximum number of batches to process (None for unlimited)
            max_leads: Maximum number of leads to process (alternative limit)
            progress_callback: Optional callback function for progress updates
            task_id: Task ID for cancellation support

        Returns:
            Dictionary with enrichment statistics for both leads and organizations
        """
        results = {
            "leads": {"processed": 0, "enriched": 0, "failed": 0, "skipped": 0},
            "organizations": {"processed": 0, "enriched": 0, "failed": 0, "skipped": 0},
        }

        if task_id:
            set_correlation_id(task_id)

        log_with_context(
            logger,
            logging.INFO,
            "Starting full ProxyCurl enrichment process",
            operation="run_full_enrichment",
            task_id=task_id,
        )

        start_time = datetime.now(timezone.utc)

        try:
            # Calculate estimated total work for progress tracking
            total_leads_available = (
                len(get_leads_needing_enrichment(limit=10000))
                if self.person_enrichment_enabled
                else 0
            )
            total_orgs_available = (
                len(get_organizations_needing_enrichment(limit=10000))
                if self.company_enrichment_enabled
                else 0
            )

            # Apply limits
            if max_leads:
                total_leads_available = min(total_leads_available, max_leads)
            if max_batches:
                max_leads_from_batches = max_batches * batch_size
                total_leads_available = min(
                    total_leads_available, max_leads_from_batches
                )
                total_orgs_available = min(total_orgs_available, max_leads_from_batches)

            total_estimated_work = total_leads_available + total_orgs_available

            log_with_context(
                logger,
                logging.INFO,
                f"Estimated work: {total_leads_available} leads, {total_orgs_available} organizations",
                operation="run_full_enrichment",
                task_id=task_id,
                count=total_estimated_work,
            )

            # Enrich leads
            if self.person_enrichment_enabled and not self.cancelled:
                batch_count = 0
                leads_processed = 0

                if progress_callback:
                    progress_callback(
                        "Starting lead enrichment",
                        processed_leads=0,
                        total_leads=total_leads_available,
                    )

                while (
                    max_batches is None or batch_count < max_batches
                ) and not self.cancelled:
                    # Check max_leads limit
                    if max_leads and leads_processed >= max_leads:
                        log_with_context(
                            logger,
                            logging.INFO,
                            f"Reached max_leads limit ({max_leads}), stopping lead enrichment",
                            operation="run_full_enrichment",
                            task_id=task_id,
                            count=leads_processed,
                        )
                        break

                    # Calculate remaining batch size if approaching max_leads
                    current_batch_size = batch_size
                    if max_leads and (leads_processed + batch_size) > max_leads:
                        current_batch_size = max_leads - leads_processed

                    batch_stats = self.enrich_leads_batch(limit=current_batch_size)

                    # Accumulate stats
                    for key in results["leads"]:
                        results["leads"][key] += batch_stats[key]

                    leads_processed += batch_stats["processed"]
                    batch_count += 1

                    # Update progress
                    if progress_callback:
                        progress_callback(
                            f"Processed leads batch {batch_count}",
                            processed_leads=leads_processed,
                            total_leads=total_leads_available,
                        )

                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Completed leads batch {batch_count}",
                        operation="run_full_enrichment",
                        task_id=task_id,
                        count=batch_stats["processed"],
                    )

                    # Break if no more leads to process
                    if batch_stats["processed"] == 0:
                        break

            # Enrich organizations
            if self.company_enrichment_enabled and not self.cancelled:
                batch_count = 0
                orgs_processed = 0

                if progress_callback:
                    progress_callback(
                        "Starting organization enrichment",
                        processed_leads=results["leads"]["processed"],
                        processed_orgs=0,
                        total_leads=total_leads_available,
                        total_orgs=total_orgs_available,
                    )

                while (
                    max_batches is None or batch_count < max_batches
                ) and not self.cancelled:
                    batch_stats = self.enrich_organizations_batch(limit=batch_size)

                    # Accumulate stats
                    for key in results["organizations"]:
                        results["organizations"][key] += batch_stats[key]

                    orgs_processed += batch_stats["processed"]
                    batch_count += 1

                    # Update progress
                    if progress_callback:
                        progress_callback(
                            f"Processed organizations batch {batch_count}",
                            processed_leads=results["leads"]["processed"],
                            processed_orgs=orgs_processed,
                            total_leads=total_leads_available,
                            total_orgs=total_orgs_available,
                        )

                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Completed organizations batch {batch_count}",
                        operation="run_full_enrichment",
                        task_id=task_id,
                        count=batch_stats["processed"],
                    )

                    # Break if no more organizations to process
                    if batch_stats["processed"] == 0:
                        break

            end_time = datetime.now(timezone.utc)
            duration = (end_time - start_time).total_seconds()

            if self.cancelled:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"ProxyCurl enrichment cancelled after {duration:.1f} seconds",
                    operation="run_full_enrichment",
                    task_id=task_id,
                )
            else:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Full enrichment completed in {duration:.1f} seconds",
                    operation="run_full_enrichment",
                    task_id=task_id,
                    duration=int(duration * 1000),
                )

            log_with_context(
                logger,
                logging.INFO,
                f"Final enrichment results",
                operation="run_full_enrichment",
                task_id=task_id,
                leads_processed=results["leads"]["processed"],
                leads_enriched=results["leads"]["enriched"],
                orgs_processed=results["organizations"]["processed"],
                orgs_enriched=results["organizations"]["enriched"],
            )

            return results

        except Exception as e:
            log_with_context(
                logger,
                logging.ERROR,
                f"Error in full enrichment process",
                operation="run_full_enrichment",
                task_id=task_id,
                error_context=str(e),
            )
            return results

    def cancel(self):
        """Cancel the enrichment process."""
        self.cancelled = True
        logger.info("ProxyCurl enrichment service cancelled")


def main():
    """Main function for testing the enrichment service."""
    setup_logging()

    service = ProxyCurlEnrichmentService()

    # Run a small test batch
    logger.info("Running test enrichment...")
    results = service.run_full_enrichment(batch_size=5, max_batches=1)

    print("Enrichment Results:")
    print(f"Leads: {results['leads']}")
    print(f"Organizations: {results['organizations']}")


if __name__ == "__main__":
    main()
