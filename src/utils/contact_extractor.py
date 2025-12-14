"""
LLM-based contact extraction utility for researcher web pages.

This module uses a Markdown conversion and LLM-based approach to extract
comprehensive contact and personnel information from researcher lab websites.
It also discovers and creates new leads for personnel found on these pages.
"""

import json
import logging
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, Optional

import markdownify
from pymongo.operations import UpdateOne

from shared import llm_service
from infrastructure.database.mongodb_client import get_db
from utils.web_utils import fetch_page_content_requests

logger = logging.getLogger(__name__)


def _run_playwright_html_subprocess(url: str) -> Optional[str]:
    """
    Executes a separate Python script to run Playwright and fetch HTML.
    This isolates the Playwright event loop from the main process.
    """
    script_path = (
        Path(__file__).parent.parent.parent / "scripts" / "run_playwright_html.py"
    )
    try:
        result = subprocess.run(
            ["python", str(script_path), "--url", url],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        return result.stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        logger.error(f"Playwright HTML subprocess failed for URL {url}.")
        stderr = e.stderr.strip()
        if stderr:
            logger.error(f"Stderr: {stderr.splitlines()[-1]}")
        return None
    except FileNotFoundError:
        logger.error(f"Could not find the playwright HTML script at {script_path}")
        return None


def extract_contacts_from_researcher_pages(
    max_researchers: int = 0,
    rerun: bool = False,
) -> Dict[str, Any]:
    """
    Extracts contacts using an LLM. Updates the primary researcher and discovers
    new leads for other personnel found on the page.
    """
    start_time = time.time()

    leads_collection = get_db()["researchers"]

    # Build a precise query to get the correct researchers to process
    if rerun:
        # If rerun is enabled, process those ready for extraction AND those already completed/failed.
        statuses_to_process = [
            "discovery_lab_url_found",
            "extraction_complete",
            "extraction_failed",
        ]
        query = {
            "status": {"$in": statuses_to_process},
            "lab_url": {"$exists": True},
        }
    else:
        # By default, only process those that are ready for extraction.
        query = {"status": "discovery_lab_url_found"}

    researchers = list(leads_collection.find(query).limit(max_researchers))
    total_researchers = len(researchers)
    logger.info(
        f"Found {total_researchers} researchers for LLM-based contact extraction."
    )

    success_count = 0
    failed_count = 0
    total_personnel_extracted = 0
    new_leads_created = 0

    for researcher in researchers:
        researcher_id = researcher["_id"]
        researcher_name = researcher.get("name", "Unknown")
        lab_url = researcher.get("lab_url")

        if not lab_url:
            logger.warning(
                f"Skipping researcher {researcher_id} due to missing lab_url."
            )
            failed_count += 1
            continue

        logger.info(f"Processing '{researcher_name}' - URL: {lab_url}")

        try:
            html = fetch_page_content_requests(url=lab_url)
            if not html:
                logger.warning("Requests fetch failed, falling back to Playwright.")
                html = _run_playwright_html_subprocess(url=lab_url)

            if not html:
                logger.error(f"Failed to fetch HTML for {lab_url} with any method.")
                leads_collection.update_one(
                    {"_id": researcher_id},
                    {"$set": {"status": "extraction_failed"}},
                )
                failed_count += 1
                continue

            markdown = markdownify.markdownify(html)
            extraction_result = llm_service.extract_personnel_from_webpage(
                markdown_content=markdown,
                primary_researcher_name=researcher_name,
                task_name="personnel_extraction",
            )

            if not extraction_result or not extraction_result.personnel:
                logger.warning(
                    f"LLM extraction yielded no personnel for {researcher_name}."
                )
                leads_collection.update_one(
                    {"_id": researcher_id},
                    {"$set": {"status": "extraction_failed"}},
                )
                failed_count += 1
                continue

            primary_details = None
            new_personnel = []
            for person in extraction_result.personnel:
                if person.is_primary_researcher:
                    primary_details = person
                else:
                    new_personnel.append(person)

            if primary_details:
                leads_collection.update_one(
                    {"_id": researcher_id},
                    {
                        "$set": {
                            "status": "extraction_complete",
                            "extracted_profile": json.loads(primary_details.json()),
                            "last_extraction_date": time.time(),
                        }
                    },
                )
                total_personnel_extracted += 1
                logger.info(
                    f"Successfully updated primary researcher {researcher_name}."
                )

            if new_personnel:
                bulk_ops = []
                for person in new_personnel:
                    person_dict = json.loads(person.json())
                    op = UpdateOne(
                        {"name": person.name},
                        {
                            "$set": {"extracted_profile": person_dict},
                            "$setOnInsert": {
                                "name": person.name,
                                "status": "extraction_complete",
                                "source_of_discovery": "lab_website_extraction",
                                "discovered_from_url": lab_url,
                                "created_at": time.time(),
                            },
                        },
                        upsert=True,
                    )
                    bulk_ops.append(op)

                if bulk_ops:
                    result = leads_collection.bulk_write(bulk_ops)
                    upserted_count = result.upserted_count
                    new_leads_created += upserted_count
                    total_personnel_extracted += len(new_personnel)
                    logger.info(
                        f"Upserted {len(new_personnel)} other personnel, creating {upserted_count} new leads."
                    )

            success_count += 1

        except Exception as e:
            logger.error(
                f"An error occurred during extraction for {researcher_name}: {e}",
                exc_info=True,
            )
            leads_collection.update_one(
                {"_id": researcher_id},
                {"$set": {"status": "extraction_failed"}},
            )
            failed_count += 1

    duration_ms = int((time.time() - start_time) * 1000)

    summary = {
        "researchers_processed": total_researchers,
        "extraction_successes": success_count,
        "extraction_failures": failed_count,
        "total_personnel_extracted": total_personnel_extracted,
        "new_leads_created": new_leads_created,
        "duration_ms": duration_ms,
    }

    logger.info(f"Extraction completed: {summary}")
    return summary
