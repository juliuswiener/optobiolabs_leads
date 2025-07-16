import logging
import time
from typing import Any, Dict, List, Optional

from src.services.organization_linking import OrganizationLinkingService

# Import scoring functions and configuration
from src.services.scoring.completeness_scorer import calculate_completeness_score
from src.services.scoring.fit_scorer import calculate_fit_score
from src.shared import (
    config,
    llm_service,
    logging_setup,
    mongo_handler,
    pydantic_models,
)
from src.shared.config import config
from src.utils import web_utils

logger = logging.getLogger(__name__)


def main():
    logging_setup.setup_logging(
        log_file="logs/process_02_extraction.log", level=logging.DEBUG
    )
    logger.info(
        "Starting Process 02: Extraction and Storage with ROR Integration (v5)..."
    )

    # Initialize ROR-enhanced organization linking service
    organization_service = OrganizationLinkingService()

    try:
        mongo_handler.get_db()
    except Exception as e:
        logger.critical(f"MongoDB connection failed. Aborting Process 02. Error: {e}")
        return

    candidate_docs_batch: List[
        Dict[str, Any]
    ] = mongo_handler.get_candidate_urls_to_extract(limit=5)
    if not candidate_docs_batch:
        logger.info("No candidate URLs pending extraction. Exiting.")
        return

    for candidate_doc in candidate_docs_batch:
        candidate_id = candidate_doc.get("_id")
        url_to_extract = candidate_doc.get("url")
        primary_researcher_name = candidate_doc.get("original_researcher_name")
        current_candidate_status = (
            config.app.pipeline_statuses.candidate.extraction_error
        )  # Default to error
        status_details = {}

        if not url_to_extract:
            logger.warning(f"Candidate ID {candidate_id} missing URL. Skipping.")
            mongo_handler.update_candidate_status(
                candidate_id,
                config.app.pipeline_statuses.candidate.extraction_failed_missing_url,
            )
            continue

        logger.info(f"Processing candidate ID: {candidate_id}, URL: {url_to_extract}")

        try:
            html_content: Optional[str] = None
            raw_emails_list: List[str] = []
            fetch_method_used = "none"

            logger.debug(f"Attempting 'requests' fetch for {url_to_extract}")
            try:
                html_content = web_utils.fetch_page_content_requests(url_to_extract)
                fetch_method_used = "requests"
            except Exception as req_e:  # Catch errors after retries from web_utils
                logger.warning(
                    f"'requests' fetch ultimately failed for {url_to_extract} after retries: {req_e}"
                )

            if html_content:
                raw_emails_list = web_utils.extract_emails_from_html(html_content)
                logger.debug(
                    f"'requests' fetch: {len(raw_emails_list)} emails for {url_to_extract}."
                )

            if not html_content or (html_content and not raw_emails_list):
                log_msg = (
                    "Falling back to 'Playwright': 'requests' failed."
                    if not html_content
                    else "Falling back to 'Playwright': 'requests' found no emails (JS-heavy page?)."
                )
                logger.info(f"{log_msg} URL: {url_to_extract}")
                try:
                    playwright_html_content = web_utils.fetch_page_content_playwright(
                        url_to_extract
                    )
                    if playwright_html_content:
                        html_content = playwright_html_content
                        raw_emails_list = web_utils.extract_emails_from_html(
                            html_content
                        )  # Re-extract from new content
                        fetch_method_used = (
                            "playwright_fallback"
                            if fetch_method_used == "requests"
                            else "playwright_direct"
                        )
                        logger.debug(
                            f"'Playwright' ({fetch_method_used}): {len(raw_emails_list)} emails for {url_to_extract}."
                        )
                    else:
                        logger.warning(
                            f"'Playwright' also failed or returned no content for {url_to_extract}."
                        )
                except Exception as pw_e:  # Catch errors after retries from web_utils
                    logger.error(
                        f"'Playwright' fetch ultimately failed for {url_to_extract} after retries: {pw_e}"
                    )

            status_details["fetch_method_final"] = fetch_method_used

            if not html_content:
                logger.error(
                    f"Failed to fetch any HTML for {url_to_extract} using all methods."
                )
                current_candidate_status = (
                    config.app.pipeline_statuses.candidate.extraction_failed_no_html
                )
                mongo_handler.update_candidate_status(
                    candidate_id, current_candidate_status, status_details
                )
                continue

            if not raw_emails_list:
                logger.info(
                    f"No emails found on {url_to_extract} ({fetch_method_used}). Skipping LLM."
                )
                current_candidate_status = (
                    config.app.pipeline_statuses.candidate.extraction_skipped_no_emails
                )
                mongo_handler.update_candidate_status(
                    candidate_id, current_candidate_status, status_details
                )
                continue

            logger.info(
                f"Found {len(raw_emails_list)} emails on {url_to_extract} ({fetch_method_used}). Proceeding to LLM."
            )
            markdown_for_llm = web_utils.clean_html_and_convert_to_markdown(
                html_content
            )

            if not markdown_for_llm.strip():
                logger.warning(
                    f"Markdown content for {url_to_extract} is empty. Skipping LLM."
                )
                current_candidate_status = (
                    config.app.pipeline_statuses.candidate.extraction_failed_empty_markdown
                )
                mongo_handler.update_candidate_status(
                    candidate_id, current_candidate_status, status_details
                )
                continue

            logger.debug(
                f"Markdown (len: {len(markdown_for_llm)}) for {url_to_extract}. Snippet: {markdown_for_llm[:200]}..."
            )

            extraction_result = llm_service.extract_personnel_from_webpage(
                markdown_for_llm, raw_emails_list, primary_researcher_name
            )
            time.sleep(config.app.llm.gemini_api_call_delay_seconds)

            if extraction_result and extraction_result.personnel:
                personnel_count = len(extraction_result.personnel)
                logger.info(
                    f"Gemini extracted {personnel_count} personnel from {url_to_extract}."
                )

                # --- Scoring Integration ---
                try:
                    data_completeness_weights = (
                        config.app.scoring.data_completeness_weights.dict()
                    )
                    fit_score_questions = config.app.scoring.fit_score_questions
                    logger.info(f"Applying scoring to {personnel_count} personnel.")

                    for person in extraction_result.personnel:
                        # Calculate Completeness Score
                        completeness_score = calculate_completeness_score(
                            person.model_dump(), data_completeness_weights
                        )
                        person.data_completeness_score = completeness_score
                        logger.debug(
                            f"Calculated completeness score for {person.name}: {completeness_score}"
                        )

                        # Calculate Fit Score
                        # Need to pass the LLM service instance to the fit scorer
                        fit_score_result = calculate_fit_score(
                            person.model_dump(), fit_score_questions, llm_service
                        )
                        person.fit_score = fit_score_result.score
                        person.fit_score_reasoning = fit_score_result.reasoning
                        logger.debug(
                            f"Calculated fit score for {person.name}: {person.fit_score}"
                        )

                except Exception as scoring_error:
                    logger.error(
                        f"Error during scoring for {url_to_extract}: {scoring_error}",
                        exc_info=True,
                    )
                    # Continue processing, but log the error. Scores might be missing for this batch.
                    status_details["scoring_error"] = str(scoring_error)
                # --- End Scoring Integration ---

                mongo_handler.store_extracted_personnel_data(
                    candidate_id, url_to_extract, extraction_result
                )
                status_details["personnel_extracted_count"] = personnel_count
                current_candidate_status = (
                    config.app.pipeline_statuses.candidate.extraction_successful
                )

                # ROR-Enhanced Organization Processing Integration
                logger.info(
                    f"Processing organization affiliations with ROR for {personnel_count} personnel from {url_to_extract}"
                )
                organization_stats = {
                    "processed": 0,
                    "organizations_linked": 0,
                    "ror_enriched": 0,
                    "errors": 0,
                }

                for person in extraction_result.personnel:
                    try:
                        organization_stats["processed"] += 1

                        # Construct full affiliation text from available person data
                        # This provides richer context for ROR matching than just organization names
                        affiliation_parts = []
                        if person.role:
                            affiliation_parts.append(person.role)
                        if person.research_fields:
                            affiliation_parts.extend(person.research_fields)

                        # Add source URL context for affiliation extraction
                        affiliation_text = f"Person: {person.name}, Role: {person.role or 'Unknown'}, Research: {', '.join(person.research_fields or [])}, Source: {url_to_extract}"

                        # Get the person's stored ID from the database for linking
                        # Query for the person document that was just stored
                        person_docs = (
                            mongo_handler.get_db()[
                                config.app.database.collections["extracted_personnel"]
                            ]
                            .find(
                                {
                                    "name": person.name,
                                    "source_lab_url": url_to_extract,
                                    "source_candidate_id": candidate_id,
                                }
                            )
                            .limit(1)
                        )

                        person_doc = list(person_docs)
                        if person_doc:
                            person_id = str(person_doc[0]["_id"])

                            # Process affiliation with ROR-enhanced organization linking
                            # This method handles: organization extraction → ROR lookup → deduplication → person linking
                            org_id = (
                                organization_service.process_new_affiliation_with_ror(
                                    person_id=person_id,
                                    affiliation_text=affiliation_text,
                                )
                            )

                            if org_id:
                                organization_stats["organizations_linked"] += 1

                                # Check if the organization was ROR-enriched
                                org_doc = mongo_handler.get_organizations_by_filter(
                                    {"_id": mongo_handler._safe_object_id(org_id)},
                                    limit=1,
                                )
                                if org_doc and org_doc[0].get("ror_id"):
                                    organization_stats["ror_enriched"] += 1

                                logger.debug(
                                    f"Successfully linked person {person.name} to organization {org_id}"
                                )
                            else:
                                logger.debug(
                                    f"No organization link created for person {person.name}"
                                )
                        else:
                            logger.warning(
                                f"Could not find stored person document for {person.name} from {url_to_extract}"
                            )
                            organization_stats["errors"] += 1

                    except Exception as org_error:
                        logger.error(
                            f"Error processing organization affiliation for person {person.name}: {org_error}"
                        )
                        organization_stats["errors"] += 1
                        # Continue processing other people - don't let one failure stop the entire pipeline

                logger.info(
                    f"Organization processing completed for {url_to_extract}: {organization_stats}"
                )
                status_details["organization_processing"] = organization_stats

            # Profile Link Discovery Integration - Run on any successful HTML fetch
            if config.app.feature_flags.profile_discovery_enabled and html_content:
                try:
                    logger.info(f"Discovering profile links from {url_to_extract}")

                    # Extract potential profile links
                    profile_links = web_utils.extract_academic_profile_links(
                        html_content, url_to_extract
                    )
                    logger.debug(f"Found {len(profile_links)} potential profile links")

                    # Verify and store promising links
                    verified_count = 0
                    for link in profile_links[
                        : config.app.services.profile_discovery.max_links_per_page
                    ]:  # Limit to configured max links per page
                        try:
                            verification = llm_service.verify_academic_profile_link(
                                link["url"], link["text"], link["context"]
                            )
                            time.sleep(config.app.llm.gemini_api_call_delay_seconds)

                            if (
                                verification
                                and verification.is_academic_profile
                                and verification.confidence_score
                                >= config.app.services.profile_discovery.min_confidence
                            ):
                                mongo_handler.store_discovered_profile_candidates(
                                    [link], str(candidate_id)
                                )
                                verified_count += 1
                                logger.debug(
                                    f"Verified and stored profile link: {link['url']} (confidence: {verification.confidence_score})"
                                )
                            else:
                                logger.debug(
                                    f"Profile link verification failed or low confidence: {link['url']}"
                                )
                        except Exception as link_e:
                            logger.warning(
                                f"Failed to verify profile link {link.get('url', 'unknown')}: {link_e}"
                            )
                            continue

                    logger.info(
                        f"Added {verified_count} verified profile candidates from {url_to_extract}"
                    )

                except Exception as profile_e:
                    logger.error(
                        f"Profile link discovery failed for {url_to_extract}: {profile_e}"
                    )
                    # Continue processing - don't let profile discovery failure affect main pipeline

            # Continue with personnel extraction logic
            elif extraction_result:
                logger.info(
                    f"LLM successful, but no personnel identified by Gemini on {url_to_extract}."
                )
                current_candidate_status = (
                    config.app.pipeline_statuses.candidate.extraction_llm_no_personnel
                )
            else:
                logger.error(
                    f"Gemini LLM call failed or returned no data for {url_to_extract}."
                )
                current_candidate_status = (
                    config.app.pipeline_statuses.candidate.extraction_failed_llm
                )

        except Exception as e:
            logger.error(
                f"Unhandled error during extraction for candidate {candidate_id} ({url_to_extract}): {e}",
                exc_info=True,
            )
            current_candidate_status = (
                config.app.pipeline_statuses.candidate.extraction_error
            )  # Generic error
            status_details["error_message"] = str(e)
        finally:
            mongo_handler.update_candidate_status(
                candidate_id, current_candidate_status, status_details
            )

    logger.info(
        "Process 02: Extraction and Storage with ROR Integration (v5) finished."
    )


if __name__ == "__main__":
    import time  # For mongo_handler and llm_service imports at module level

    main()
