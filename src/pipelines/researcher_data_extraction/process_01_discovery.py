# from exa_py import Exa # Optional
import logging
import time
from typing import Any, Dict, List, Optional

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError as GoogleHttpError
from tenacity import (  # For retries
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.shared import llm_service, logging_setup, mongo_handler, pydantic_models
from src.shared.config import config, get_environment_config, get_scrapers_config

logger = logging.getLogger(__name__)

# Get configuration
scrapers_config = get_scrapers_config()
env_config = get_environment_config()
app_config = config.app  # Access the app config from the global config instance

# Decorator for retrying Google CSE API calls
google_search_retry_decorator = retry(
    stop=stop_after_attempt(scrapers_config.shared.retry_max_attempts),
    wait=wait_exponential(
        multiplier=1,
        min=scrapers_config.shared.retry_wait_initial_seconds,
        max=scrapers_config.shared.retry_wait_max_seconds,
    ),
    retry=retry_if_exception_type(
        GoogleHttpError
    ),  # Retry on specific Google API errors
    reraise=True,
)


@google_search_retry_decorator
def search_google_cse(query: str, num_results: int = 5) -> List[Dict[str, str]]:
    if not env_config.google_api_key or not env_config.google_cse_id:
        logger.error("Google API Key or CSE ID not configured.")
        return []

    service = build(
        "customsearch",
        "v1",
        developerKey=env_config.google_api_key,
        cache_discovery=False,
    )  # Added cache_discovery=False
    res = (
        service.cse()
        .list(q=query, cx=env_config.google_cse_id, num=num_results)
        .execute()
    )
    results_list = [
        {
            "link": item.get("link"),
            "title": item.get("title"),
            "snippet": item.get("snippet"),
        }
        for item in res.get("items", [])
        if item.get("link")
    ]  # Ensure link exists
    logger.debug(
        f"Google CSE returned {len(results_list)} results for query '{query}'."
    )
    return results_list


def main(
    force_all: bool = False,
    batch_size: int = 0,
    researcher_ids: Optional[List[str]] = None,
    status_filter: Optional[str] = None,
):
    """
    Main discovery process with enhanced researcher selection capabilities.

    Args:
        force_all: If True, process all researchers regardless of status
        batch_size: Number of researchers to process per batch (0 for all unprocessed leads)
        researcher_ids: List of specific researcher ObjectIds to process
        status_filter: Custom status to filter researchers by
    """
    logging_setup.setup_logging(
        log_file="logs/process_01_discovery.log", level=logging.DEBUG
    )  # Example: DEBUG level to file
    logger.info("Starting Process 01: Discovery (v4) with enhanced selection...")

    try:
        mongo_handler.get_db()
    except Exception as e:
        logger.critical(f"MongoDB connection failed. Aborting Process 01. Error: {e}")
        return

    # Get pipeline statuses from config
    pipeline_statuses = app_config.pipeline_statuses.researcher

    # Build query filter based on parameters
    query_filter = {}

    if researcher_ids:
        # Process specific researchers by ID
        logger.info(
            f"Processing specific researchers: {len(researcher_ids)} IDs provided"
        )
        try:
            from bson import ObjectId

            object_ids = []
            for rid in researcher_ids:
                try:
                    object_ids.append(ObjectId(rid))
                except Exception as e:
                    logger.error(f"Invalid ObjectId format: {rid}. Error: {e}")
                    continue

            if not object_ids:
                logger.error("No valid ObjectIds provided. Exiting.")
                return

            query_filter = {"_id": {"$in": object_ids}}
            logger.info(f"Processing {len(object_ids)} researchers by ID")

        except ImportError:
            logger.error(
                "Failed to import ObjectId from bson. Cannot process researcher IDs."
            )
            return

    elif force_all:
        # Process all researchers regardless of status
        logger.info("Force-all mode: Processing all researchers regardless of status")
        query_filter = {}  # No filter = all researchers

    elif status_filter:
        # Process researchers with custom status filter
        logger.info(
            f"Processing researchers with custom status filter: {status_filter}"
        )
        query_filter = {"pipeline_status": status_filter}

    else:
        # Default behavior: process new or previously errored, excluding completed discoveries
        logger.info(
            "Using default status filtering - excluding already processed leads"
        )
        query_filter = {
            "pipeline_status": {
                "$in": [
                    None,
                    pipeline_statuses.pending_discovery,
                    pipeline_statuses.discovery_error,
                ]
            }
        }
        # Explicitly exclude researchers who have already completed discovery
        query_filter["pipeline_status"]["$nin"] = [
            pipeline_statuses.discovery_completed,
            pipeline_statuses.discovery_lab_url_found,
            pipeline_statuses.discovery_no_lab_url_confirmed,
            pipeline_statuses.discovery_no_search_results,
        ]

    researchers_batch = mongo_handler.get_researchers_to_process(
        query_filter=query_filter,
        limit=batch_size,
    )

    if not researchers_batch:
        logger.info("No researchers found matching the selection criteria. Exiting.")
        return

    total_count = len(researchers_batch)
    logger.info(
        f"Found {total_count} researchers to process (batch_size: {'all' if batch_size == 0 else batch_size})"
    )

    # Add progress logging for large batches
    if total_count > 100:
        logger.info(
            f"Processing large batch of {total_count} researchers. This may take significant time."
        )
        logger.info("Progress will be logged every 50 researchers processed.")

    candidate_urls_to_store: List[Dict[str, Any]] = []
    processed_count = 0
    successful_discoveries = 0
    failed_discoveries = 0

    for researcher_doc in researchers_batch:
        processed_count += 1
        researcher_id = researcher_doc.get("_id")
        name = researcher_doc.get("name")
        affiliation = researcher_doc.get("affiliation", "")

        # Initialize status - will be updated in finally block
        current_researcher_status = (
            pipeline_statuses.discovery_error
        )  # Default to error if something goes wrong

        try:
            if not name:
                logger.warning(f"Researcher ID {researcher_id} has no name. Skipping.")
                current_researcher_status = pipeline_statuses.discovery_failed_no_name
                continue

            logger.info(f"Processing researcher ID: {researcher_id}, Name: {name}")

            query = f'"{name}" {affiliation} research lab OR "research group" OR professor OR PI official website -site:linkedin.com -site:researchgate.net -site:scholar.google.com -site:facebook.com -site:twitter.com -jobs -careers'

            search_results = search_google_cse(query, num_results=3)

            if not search_results:
                logger.info(f"No search results for {name} ({affiliation}).")
                current_researcher_status = (
                    pipeline_statuses.discovery_no_search_results
                )
                continue

            found_confirmed_lab_url = False
            for result in search_results:
                url, title, snippet = (
                    result.get("link"),
                    result.get("title"),
                    result.get("snippet"),
                )
                if not url:
                    continue

                logger.debug(f"Verifying URL with Gemini: {url} for {name}")
                identification_result = llm_service.identify_lab_website(
                    url, title or "", snippet or ""
                )
                time.sleep(app_config.llm.gemini_api_call_delay_seconds)

                if identification_result and identification_result.is_lab_website:
                    logger.info(f"CONFIRMED lab website for {name}: {url}")
                    candidate_urls_to_store.append(
                        {
                            "original_researcher_doc_id": researcher_id,
                            "original_researcher_name": name,
                            "original_researcher_affiliation": affiliation,
                            "url": url,
                            "page_title": title,
                            "search_snippet": snippet,
                            "status": app_config.pipeline_statuses.candidate.pending_extraction,
                            "discovery_method": "google_cse_gemini_v4",
                            "discovered_at": time.time(),
                        }
                    )
                    found_confirmed_lab_url = True
                    current_researcher_status = (
                        pipeline_statuses.discovery_lab_url_found
                    )
                    break
                elif identification_result:
                    logger.debug(
                        f"Not a lab website ({name}): {url} (Reason: {identification_result.reasoning})"
                    )
                # If LLM call failed, it's logged in llm_service, loop continues

            if (
                not found_confirmed_lab_url
                and current_researcher_status
                != pipeline_statuses.discovery_lab_url_found
            ):  # Ensure status wasn't already set
                current_researcher_status = (
                    pipeline_statuses.discovery_no_lab_url_confirmed
                )

        except Exception as e:
            logger.error(
                f"Error during discovery for researcher {researcher_id} ({name}): {e}",
                exc_info=True,
            )
            current_researcher_status = pipeline_statuses.discovery_error
        finally:
            mongo_handler.update_researcher_status(
                researcher_id, current_researcher_status
            )

            # Track success/failure for progress reporting
            if current_researcher_status == pipeline_statuses.discovery_lab_url_found:
                successful_discoveries += 1
            else:
                failed_discoveries += 1

            # Progress logging for large batches
            if total_count > 100 and processed_count % 50 == 0:
                logger.info(
                    f"Progress: {processed_count}/{total_count} researchers processed "
                    f"({successful_discoveries} successful discoveries, {failed_discoveries} failed)"
                )

    if candidate_urls_to_store:
        mongo_handler.store_candidate_urls(candidate_urls_to_store)
        logger.info(
            f"Stored {len(candidate_urls_to_store)} new candidate URLs from this batch."
        )
    else:
        logger.info("No new candidate URLs identified to store in this run.")

    # Final summary logging
    logger.info(
        f"Process 01: Discovery finished. "
        f"Processed: {processed_count} researchers, "
        f"Successful discoveries: {successful_discoveries}, "
        f"Failed discoveries: {failed_discoveries}, "
        f"New candidate URLs: {len(candidate_urls_to_store)}"
    )


if __name__ == "__main__":
    import time  # For mongo_handler updates

    main()
