#!/usr/bin/env python3
"""
Tasks Blueprint for the API

Handles long-running task management with real scraper integration.
"""

import logging
import threading
import time
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from flask import Blueprint, jsonify, request

from src.scrapers.arxiv_scraper import ArxivScraper
from src.scrapers.author_publications_scraper import AuthorPublicationsScraper

# Import the real scrapers
from src.scrapers.pubmed_scraper import PubMedScraper
from src.services.connection_detection import ConnectionDetectionService
from src.services.organization_linking import OrganizationLinkingService
from src.services.proxycurl_enrichment import ProxyCurlEnrichmentService
from src.shared.logging_setup import log_with_context, set_correlation_id

logger = logging.getLogger(__name__)

tasks_bp = Blueprint("tasks", __name__)

# In-memory storage for active tasks
active_tasks: Dict[str, Dict[str, Any]] = {}

# Thread-safe lock for task operations
task_lock = threading.Lock()


class TaskProgressTracker:
    """Tracks progress for scraping tasks with paper-based percentage calculation"""

    def __init__(self, task_id: str):
        self.task_id = task_id
        self.current_step = ""
        self.total_papers = 0
        self.processed_papers = 0
        self.max_expected = 0  # maxResult parameter

    def update_progress(
        self,
        step: str,
        processed_papers: int = None,
        total_papers: int = None,
        max_expected: int = None,
    ):
        """
        Update task progress based on papers processed vs total expected

        :param step: Current step description
        :param processed_papers: Number of papers processed so far
        :param total_papers: Total papers found/to process
        :param max_expected: Maximum papers expected (maxResult parameter)
        """
        with task_lock:
            if self.task_id in active_tasks:
                task = active_tasks[self.task_id]
                if task["status"] == "running":
                    self.current_step = step
                    if processed_papers is not None:
                        self.processed_papers = processed_papers
                    if total_papers is not None:
                        self.total_papers = total_papers
                    if max_expected is not None:
                        self.max_expected = max_expected

                    # Calculate percentage based on papers processed vs max expected
                    # Use the smaller of total_papers found or max_expected as denominator
                    if self.max_expected > 0:
                        denominator = (
                            min(self.total_papers, self.max_expected)
                            if self.total_papers > 0
                            else self.max_expected
                        )
                        progress = min(100, (self.processed_papers / denominator) * 100)
                    else:
                        progress = 0

                    task["progress"] = int(progress)
                    task["current_step"] = step
                    task["last_updated"] = datetime.utcnow().isoformat()

                    # Log paper-based progress
                    if self.processed_papers > 0 and self.max_expected > 0:
                        logger.info(
                            f"Processing paper {self.processed_papers} of {min(self.total_papers, self.max_expected) if self.total_papers > 0 else self.max_expected} ({int(progress)}%)"
                        )


class AuthorProgressTracker:
    """Tracks progress for author-based scraping tasks with author-based percentage calculation"""

    def __init__(self, task_id: str):
        self.task_id = task_id
        self.current_step = ""
        self.total_authors = 0
        self.processed_authors = 0

    def update_progress(
        self, step: str, processed_authors: int = None, total_authors: int = None
    ):
        """
        Update task progress based on authors processed vs total authors

        :param step: Current step description
        :param processed_authors: Number of authors processed so far
        :param total_authors: Total authors to process
        """
        with task_lock:
            if self.task_id in active_tasks:
                task = active_tasks[self.task_id]
                if task["status"] == "running":
                    self.current_step = step
                    if processed_authors is not None:
                        self.processed_authors = processed_authors
                    if total_authors is not None:
                        self.total_authors = total_authors

                    # Calculate percentage based on authors processed
                    if self.total_authors > 0:
                        progress = min(
                            100, (self.processed_authors / self.total_authors) * 100
                        )
                    else:
                        progress = 0

                    task["progress"] = int(progress)
                    task["current_step"] = step
                    task["last_updated"] = datetime.utcnow().isoformat()

                    # Log author-based progress
                    if self.processed_authors > 0 and self.total_authors > 0:
                        logger.info(
                            f"Processing author {self.processed_authors} of {self.total_authors} ({int(progress)}%)"
                        )


class ProxyCurlProgressTracker:
    """Tracks progress for ProxyCurl enrichment tasks with lead/organization-based percentage calculation"""

    def __init__(self, task_id: str):
        self.task_id = task_id
        self.current_step = ""
        self.total_leads = 0
        self.processed_leads = 0
        self.total_orgs = 0
        self.processed_orgs = 0

    def update_progress(
        self,
        step: str,
        processed_leads: int = None,
        total_leads: int = None,
        processed_orgs: int = None,
        total_orgs: int = None,
    ):
        """
        Update task progress based on leads and organizations processed

        :param step: Current step description
        :param processed_leads: Number of leads processed so far
        :param total_leads: Total leads to process
        :param processed_orgs: Number of organizations processed so far
        :param total_orgs: Total organizations to process
        """
        with task_lock:
            if self.task_id in active_tasks:
                task = active_tasks[self.task_id]
                if task["status"] == "running":
                    self.current_step = step
                    if processed_leads is not None:
                        self.processed_leads = processed_leads
                    if total_leads is not None:
                        self.total_leads = total_leads
                    if processed_orgs is not None:
                        self.processed_orgs = processed_orgs
                    if total_orgs is not None:
                        self.total_orgs = total_orgs

                    # Calculate percentage based on total work processed
                    total_work = self.total_leads + self.total_orgs
                    processed_work = self.processed_leads + self.processed_orgs

                    if total_work > 0:
                        progress = min(100, (processed_work / total_work) * 100)
                    else:
                        progress = 0

                    task["progress"] = int(progress)
                    task["current_step"] = step
                    task["last_updated"] = datetime.utcnow().isoformat()

                    # Log enrichment-based progress
                    if processed_work > 0 and total_work > 0:
                        logger.info(
                            f"Enriched {processed_work} of {total_work} records ({int(progress)}%) - Leads: {self.processed_leads}/{self.total_leads}, Orgs: {self.processed_orgs}/{self.total_orgs}"
                        )


class OrganizationLinkingProgressTracker:
    """Tracks progress for Organization Linking tasks with affiliation-based percentage calculation"""

    def __init__(self, task_id: str):
        self.task_id = task_id
        self.current_step = ""
        self.total_affiliations = 0
        self.processed_affiliations = 0
        self.batches_processed = 0
        self.total_batches = 0

    def update_progress(
        self,
        step: str,
        processed_affiliations: int = None,
        total_affiliations: int = None,
        batches_processed: int = None,
        total_batches: int = None,
    ):
        """
        Update task progress based on affiliations processed vs total affiliations

        :param step: Current step description
        :param processed_affiliations: Number of affiliations processed so far
        :param total_affiliations: Total affiliations to process
        :param batches_processed: Number of batches completed
        :param total_batches: Total batches to process
        """
        with task_lock:
            if self.task_id in active_tasks:
                task = active_tasks[self.task_id]
                if task["status"] == "running":
                    self.current_step = step
                    if processed_affiliations is not None:
                        self.processed_affiliations = processed_affiliations
                    if total_affiliations is not None:
                        self.total_affiliations = total_affiliations
                    if batches_processed is not None:
                        self.batches_processed = batches_processed
                    if total_batches is not None:
                        self.total_batches = total_batches

                    # Calculate percentage based on affiliations processed
                    if self.total_affiliations > 0:
                        progress = min(
                            100,
                            (self.processed_affiliations / self.total_affiliations)
                            * 100,
                        )
                    else:
                        progress = 0

                    task["progress"] = int(progress)
                    task["current_step"] = step
                    task["last_updated"] = datetime.utcnow().isoformat()

                    # Log affiliation-based progress
                    if self.processed_affiliations > 0 and self.total_affiliations > 0:
                        batch_info = (
                            f" (batch {self.batches_processed}/{self.total_batches})"
                            if self.total_batches > 0
                            else ""
                        )
                        logger.info(
                            f"Processing affiliation {self.processed_affiliations} of {self.total_affiliations} ({int(progress)}%){batch_info}"
                        )


class ConnectionDetectionProgressTracker:
    """Tracks progress for Connection Detection tasks with personnel-based percentage calculation"""

    def __init__(self, task_id: str):
        self.task_id = task_id
        self.current_step = ""
        self.total_personnel = 0
        self.processed_personnel = 0
        self.batches_processed = 0
        self.total_batches = 0
        self.connections_detected = 0

    def update_progress(
        self,
        step: str,
        processed_personnel: int = None,
        total_personnel: int = None,
        batches_processed: int = None,
        total_batches: int = None,
        connections_detected: int = None,
    ):
        """
        Update task progress based on personnel processed vs total personnel

        :param step: Current step description
        :param processed_personnel: Number of personnel processed so far
        :param total_personnel: Total personnel to process
        :param batches_processed: Number of batches completed
        :param total_batches: Total batches to process
        :param connections_detected: Total connections detected so far
        """
        with task_lock:
            if self.task_id in active_tasks:
                task = active_tasks[self.task_id]
                if task["status"] == "running":
                    self.current_step = step
                    if processed_personnel is not None:
                        self.processed_personnel = processed_personnel
                    if total_personnel is not None:
                        self.total_personnel = total_personnel
                    if batches_processed is not None:
                        self.batches_processed = batches_processed
                    if total_batches is not None:
                        self.total_batches = total_batches
                    if connections_detected is not None:
                        self.connections_detected = connections_detected

                    # Calculate percentage based on personnel processed
                    if self.total_personnel > 0:
                        progress = min(
                            100, (self.processed_personnel / self.total_personnel) * 100
                        )
                    else:
                        progress = 0

                    task["progress"] = int(progress)
                    task["current_step"] = step
                    task["last_updated"] = datetime.utcnow().isoformat()

                    # Log personnel-based progress
                    if self.processed_personnel > 0 and self.total_personnel > 0:
                        batch_info = (
                            f" (batch {self.batches_processed}/{self.total_batches})"
                            if self.total_batches > 0
                            else ""
                        )
                        conn_info = (
                            f", {self.connections_detected} connections detected"
                            if self.connections_detected > 0
                            else ""
                        )
                        logger.info(
                            f"Processing personnel {self.processed_personnel} of {self.total_personnel} ({int(progress)}%){batch_info}{conn_info}"
                        )


def run_pubmed_scraper(task_id: str, parameters: dict = None):
    """Run the PubMed scraper in a separate thread"""
    # Set correlation ID for this task execution
    set_correlation_id(task_id)
    thread_start_time = time.time()

    progress_tracker = TaskProgressTracker(task_id)

    try:
        # Log task thread startup
        log_with_context(
            logger,
            logging.INFO,
            "=== PUBMED SCRAPER THREAD STARTED ===",
            operation="run_pubmed_scraper",
            task_id=task_id,
        )

        # Get max_expected from parameters for progress calculation
        max_expected = parameters.get("maxResult") if parameters else None

        progress_tracker.update_progress(
            "Initializing PubMed scraper", processed_papers=0, max_expected=max_expected
        )

        # Enhanced parameter logging for scraper thread startup
        if parameters:
            log_with_context(
                logger,
                logging.INFO,
                f"Runtime parameters received by scraper thread",
                operation="run_pubmed_scraper",
                task_id=task_id,
                count=len(parameters),
            )

            param_details = []
            for key, value in parameters.items():
                param_details.append(f"{key}={value} (type: {type(value).__name__})")
                logger.info(f"Parameter: {key}={value} (type: {type(value).__name__})")

            log_with_context(
                logger,
                logging.INFO,
                f"Parameter validation and processing complete",
                operation="parameter_processing",
                task_id=task_id,
            )
        else:
            log_with_context(
                logger,
                logging.INFO,
                "No runtime parameters provided - will use default configuration",
                operation="run_pubmed_scraper",
                task_id=task_id,
            )

        # Initialize the scraper with runtime parameters
        init_start_time = time.time()

        log_with_context(
            logger,
            logging.INFO,
            "Initializing PubMedScraper instance",
            operation="scraper_init",
            task_id=task_id,
        )

        scraper = PubMedScraper(runtime_params=parameters)

        init_duration = int((time.time() - init_start_time) * 1000)

        log_with_context(
            logger,
            logging.INFO,
            "PubMedScraper instance created successfully",
            operation="scraper_init",
            task_id=task_id,
            duration=init_duration,
        )

        # Update max_expected from scraper's final configuration
        max_expected = scraper.max_results
        progress_tracker.update_progress(
            "Starting PubMed search", processed_papers=0, max_expected=max_expected
        )

        # Override the scraper's methods to track progress
        original_fetch_method = scraper.fetch_and_store_publications

        def tracked_fetch_and_store():
            """Wrapper to track progress during scraping with paper-based percentage"""
            progress_tracker.update_progress(
                "Executing PubMed query", processed_papers=0
            )

            # Get the query and max results from config
            end_date = datetime.utcnow().date()
            from dateutil.relativedelta import relativedelta

            start_date = end_date - relativedelta(months=scraper.max_age_months)

            # Construct the date part of the query
            date_query_part = f'("{start_date.strftime("%Y/%m/%d")}"[Date - Publication] : "{end_date.strftime("%Y/%m/%d")}"[Date - Publication])'
            full_query = f"({scraper.pubmed_query_keyword}) AND {date_query_part}"

            log_with_context(
                logger,
                logging.INFO,
                f"Starting PubMed scraping session",
                operation="scraping_session",
                task_id=task_id,
            )

            logger.info(f"PubMed query: {full_query}")
            logger.info(f"Max results: {scraper.max_results}")
            logger.info(f"Max age (months): {scraper.max_age_months}")

            # Log parameter usage with context
            if parameters:
                used_params = []
                if "maxResult" in parameters:
                    used_params.append(f"maxResult={parameters['maxResult']}")
                if "maxAgeMonth" in parameters:
                    used_params.append(f"maxAgeMonth={parameters['maxAgeMonth']}")
                if "query" in parameters:
                    used_params.append(f"query='{parameters['query']}'")
                if used_params:
                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Using request parameters: {', '.join(used_params)}",
                        operation="parameter_usage",
                        task_id=task_id,
                        count=len(used_params),
                    )

            fetch_start_time = time.time()
            progress_tracker.update_progress(
                "Fetching articles from PubMed", processed_papers=0
            )

            log_with_context(
                logger,
                logging.INFO,
                "Starting article fetch from PubMed API",
                operation="fetch_articles",
                task_id=task_id,
            )

            # Fetch articles
            articles = scraper.fetch_articles_by_query(full_query, scraper.max_results)

            fetch_duration = int((time.time() - fetch_start_time) * 1000)

            if not articles:
                log_with_context(
                    logger,
                    logging.INFO,
                    "No articles found matching search criteria",
                    operation="fetch_articles",
                    task_id=task_id,
                    duration=fetch_duration,
                    count=0,
                )

                progress_tracker.update_progress(
                    "No articles found", processed_papers=0, total_papers=0
                )
                with task_lock:
                    if task_id in active_tasks:
                        active_tasks[task_id]["result"] = {
                            "message": "PubMed scraping completed successfully",
                            "articles_found": 0,
                            "articles_processed": 0,
                        }
                return

            log_with_context(
                logger,
                logging.INFO,
                f"Successfully fetched articles from PubMed",
                operation="fetch_articles",
                task_id=task_id,
                duration=fetch_duration,
                count=len(articles),
            )

            # Update progress with total papers found
            total_articles = len(articles)
            progress_tracker.update_progress(
                f"Found {total_articles} articles, starting processing",
                processed_papers=0,
                total_papers=total_articles,
            )

            log_with_context(
                logger,
                logging.INFO,
                f"Starting article storage processing",
                operation="store_articles",
                task_id=task_id,
                count=total_articles,
            )

            # Store articles with real-time progress updates
            processed_count = 0
            storage_start_time = time.time()

            for i, article_data in enumerate(articles):
                if (
                    task_id in active_tasks
                    and active_tasks[task_id]["status"] == "cancelled"
                ):
                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Task cancellation detected - stopping processing",
                        operation="store_articles",
                        task_id=task_id,
                        count=processed_count,
                    )
                    return

                # Store article
                try:
                    current_processing_time_iso = datetime.utcnow().isoformat()

                    update_result = scraper.articles_collection.update_one(
                        {"_id": article_data["_id"]},
                        {
                            "$set": article_data,
                            "$setOnInsert": {
                                "retrieved_at": current_processing_time_iso,
                                "_updates": [],
                            },
                        },
                        upsert=True,
                    )

                    # Store authors
                    for author_info in article_data.get("authors", []):
                        author_name = f"{author_info.get('lastname', '')}, {author_info.get('firstname', '')}".strip()
                        if not author_name or author_name == ",":
                            continue

                        article_ref = {
                            "article_mongo_id": article_data["_id"],
                            "arxiv_id": None,
                            "pubmed_id": article_data.get("pubmed_id"),
                            "title": article_data.get("title"),
                            "type": "pubmed",
                            "publication_date": article_data.get("publication_date"),
                        }

                        existing_author = scraper.authors_collection.find_one(
                            {"name": author_name}
                        )
                        if existing_author:
                            if not any(
                                ref.get("article_mongo_id") == article_data["_id"]
                                for ref in existing_author.get(
                                    "contributed_articles", []
                                )
                            ):
                                scraper.authors_collection.update_one(
                                    {"_id": existing_author["_id"]},
                                    {"$push": {"contributed_articles": article_ref}},
                                )
                        else:
                            author_doc = {
                                "name": author_name,
                                **author_info,
                                "contributed_articles": [article_ref],
                            }
                            scraper.authors_collection.insert_one(author_doc)

                    processed_count += 1

                    # Update progress based on papers processed with more granular updates
                    progress_tracker.update_progress(
                        f"Processing articles",
                        processed_papers=processed_count,
                        total_papers=total_articles,
                    )

                    # Update progress every 5 articles or on the last article for better granularity
                    if processed_count % 5 == 0 or processed_count == len(articles):
                        progress_tracker.update_progress(
                            f"Processed {processed_count} articles",
                            processed_papers=processed_count,
                            total_papers=total_articles,
                        )

                except Exception as e:
                    log_with_context(
                        logger,
                        logging.ERROR,
                        f"Error processing article",
                        operation="store_articles",
                        task_id=task_id,
                        error_context=f"Article ID: {article_data.get('_id', 'unknown')}, Error: {str(e)}",
                    )

            storage_duration = int((time.time() - storage_start_time) * 1000)

            progress_tracker.update_progress(
                "PubMed scraping completed",
                processed_papers=processed_count,
                total_papers=total_articles,
            )

            log_with_context(
                logger,
                logging.INFO,
                f"Article storage processing completed",
                operation="store_articles",
                task_id=task_id,
                duration=storage_duration,
                count=processed_count,
            )

            with task_lock:
                if task_id in active_tasks:
                    active_tasks[task_id]["result"] = {
                        "message": "PubMed scraping completed successfully",
                        "articles_found": len(articles),
                        "articles_processed": processed_count,
                    }

            log_with_context(
                logger,
                logging.INFO,
                f"PubMed scraping session completed successfully",
                operation="scraping_session",
                task_id=task_id,
                count=processed_count,
            )

        # Execute the scraping
        tracked_fetch_and_store()

        # Mark task as completed
        with task_lock:
            if task_id in active_tasks:
                task = active_tasks[task_id]
                if task["status"] != "cancelled":
                    task["status"] = "completed"
                    task["completed_at"] = datetime.utcnow().isoformat()
                    task["progress"] = 100

                    total_duration = int((time.time() - thread_start_time) * 1000)

                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Task marked as completed successfully",
                        operation="task_completion",
                        task_id=task_id,
                        duration=total_duration,
                    )

    except Exception as e:
        total_duration = int((time.time() - thread_start_time) * 1000)

        log_with_context(
            logger,
            logging.ERROR,
            f"Critical error in PubMed scraping task",
            operation="run_pubmed_scraper",
            task_id=task_id,
            duration=total_duration,
            error_context=str(e),
        )

        with task_lock:
            if task_id in active_tasks:
                active_tasks[task_id]["status"] = "failed"
                active_tasks[task_id]["error"] = str(e)
                active_tasks[task_id]["completed_at"] = datetime.utcnow().isoformat()

                log_with_context(
                    logger,
                    logging.ERROR,
                    f"Task marked as failed",
                    operation="task_failure",
                    task_id=task_id,
                    error_context=str(e),
                )


def run_arxiv_scraper(task_id: str, parameters: dict = None):
    """Run the ArXiv scraper in a separate thread"""
    # Set correlation ID for this task execution
    set_correlation_id(task_id)
    thread_start_time = time.time()

    progress_tracker = TaskProgressTracker(task_id)

    try:
        # Log task thread startup
        log_with_context(
            logger,
            logging.INFO,
            "=== ARXIV SCRAPER THREAD STARTED ===",
            operation="run_arxiv_scraper",
            task_id=task_id,
        )

        # Get max_expected from parameters for progress calculation
        max_expected = parameters.get("maxArticles") if parameters else None

        progress_tracker.update_progress(
            "Initializing ArXiv scraper", processed_papers=0, max_expected=max_expected
        )

        # Enhanced parameter logging for scraper thread startup
        if parameters:
            log_with_context(
                logger,
                logging.INFO,
                f"Runtime parameters received by scraper thread",
                operation="run_arxiv_scraper",
                task_id=task_id,
                count=len(parameters),
            )

            param_details = []
            for key, value in parameters.items():
                param_details.append(f"{key}={value} (type: {type(value).__name__})")
                logger.info(f"Parameter: {key}={value} (type: {type(value).__name__})")

            log_with_context(
                logger,
                logging.INFO,
                f"Parameter validation and processing complete",
                operation="parameter_processing",
                task_id=task_id,
            )
        else:
            log_with_context(
                logger,
                logging.INFO,
                "No runtime parameters provided - will use default configuration",
                operation="run_arxiv_scraper",
                task_id=task_id,
            )

        # Initialize the scraper with runtime parameters
        init_start_time = time.time()

        log_with_context(
            logger,
            logging.INFO,
            "Initializing ArxivScraper instance",
            operation="scraper_init",
            task_id=task_id,
        )

        scraper = ArxivScraper(runtime_params=parameters)

        init_duration = int((time.time() - init_start_time) * 1000)

        log_with_context(
            logger,
            logging.INFO,
            "ArxivScraper instance created successfully",
            operation="scraper_init",
            task_id=task_id,
            duration=init_duration,
        )

        # Update max_expected from scraper's final configuration
        max_expected = scraper.max_articles
        progress_tracker.update_progress(
            "Starting ArXiv search", processed_papers=0, max_expected=max_expected
        )

        # Override the scraper's methods to track progress
        original_fetch_method = scraper.fetch_and_store_publications

        def tracked_fetch_and_store():
            """Wrapper to track progress during scraping with article-based percentage"""
            progress_tracker.update_progress(
                "Executing ArXiv query", processed_papers=0
            )

            # Get the query and max results from config
            full_query = scraper.arxiv_query

            log_with_context(
                logger,
                logging.INFO,
                f"Starting ArXiv scraping session",
                operation="scraping_session",
                task_id=task_id,
            )

            logger.info(f"ArXiv query: {full_query}")
            logger.info(f"Max articles: {scraper.max_articles}")
            logger.info(f"Sort by: {scraper.sort_by.value}")
            logger.info(f"Sort order: {scraper.sort_order.value}")

            # Log parameter usage with context
            if parameters:
                used_params = []
                if "maxArticles" in parameters:
                    used_params.append(f"maxArticles={parameters['maxArticles']}")
                if "query" in parameters:
                    used_params.append(f"query='{parameters['query']}'")
                if "sortBy" in parameters:
                    used_params.append(f"sortBy={parameters['sortBy']}")
                if "sortOrder" in parameters:
                    used_params.append(f"sortOrder={parameters['sortOrder']}")
                if used_params:
                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Using request parameters: {', '.join(used_params)}",
                        operation="parameter_usage",
                        task_id=task_id,
                        count=len(used_params),
                    )

            fetch_start_time = time.time()
            progress_tracker.update_progress(
                "Fetching articles from ArXiv", processed_papers=0
            )

            log_with_context(
                logger,
                logging.INFO,
                "Starting article fetch from ArXiv API",
                operation="fetch_articles",
                task_id=task_id,
            )

            # Fetch articles
            articles = scraper.fetch_articles_by_query(full_query, scraper.max_articles)

            fetch_duration = int((time.time() - fetch_start_time) * 1000)

            if not articles:
                log_with_context(
                    logger,
                    logging.INFO,
                    "No articles found matching search criteria",
                    operation="fetch_articles",
                    task_id=task_id,
                    duration=fetch_duration,
                    count=0,
                )

                progress_tracker.update_progress(
                    "No articles found", processed_papers=0, total_papers=0
                )
                with task_lock:
                    if task_id in active_tasks:
                        active_tasks[task_id]["result"] = {
                            "message": "ArXiv scraping completed successfully",
                            "articles_found": 0,
                            "articles_processed": 0,
                        }
                return

            log_with_context(
                logger,
                logging.INFO,
                f"Successfully fetched articles from ArXiv",
                operation="fetch_articles",
                task_id=task_id,
                duration=fetch_duration,
                count=len(articles),
            )

            # Update progress with total papers found
            total_articles = len(articles)
            progress_tracker.update_progress(
                f"Found {total_articles} articles, starting processing",
                processed_papers=0,
                total_papers=total_articles,
            )

            log_with_context(
                logger,
                logging.INFO,
                f"Starting article storage processing",
                operation="store_articles",
                task_id=task_id,
                count=total_articles,
            )

            # Store articles with real-time progress updates
            processed_count = 0
            storage_start_time = time.time()

            for i, article_data in enumerate(articles):
                if (
                    task_id in active_tasks
                    and active_tasks[task_id]["status"] == "cancelled"
                ):
                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Task cancellation detected - stopping processing",
                        operation="store_articles",
                        task_id=task_id,
                        count=processed_count,
                    )
                    return

                # Store article
                try:
                    current_processing_time_iso = datetime.utcnow().isoformat()

                    update_result = scraper.articles_collection.update_one(
                        {"_id": article_data["_id"]},
                        {
                            "$set": article_data,
                            "$setOnInsert": {
                                "retrieved_at": current_processing_time_iso,
                                "_updates": [],
                            },
                        },
                        upsert=True,
                    )

                    # Store authors
                    for author_info in article_data.get("authors", []):
                        author_name = author_info.get("name")
                        if not author_name:
                            continue

                        # Extract ArXiv ID from the prefixed MongoDB ID
                        arxiv_id = (
                            article_data["_id"].replace("arxiv_", "")
                            if article_data["_id"].startswith("arxiv_")
                            else None
                        )

                        article_ref = {
                            "article_mongo_id": article_data["_id"],
                            "arxiv_id": arxiv_id,
                            "pubmed_id": None,
                            "title": article_data.get("title"),
                            "type": "arxiv",
                            "publication_date": article_data.get("published_date"),
                        }

                        existing_author = scraper.authors_collection.find_one(
                            {"name": author_name}
                        )
                        if existing_author:
                            if not any(
                                ref.get("article_mongo_id") == article_data["_id"]
                                for ref in existing_author.get(
                                    "contributed_articles", []
                                )
                            ):
                                scraper.authors_collection.update_one(
                                    {"_id": existing_author["_id"]},
                                    {"$push": {"contributed_articles": article_ref}},
                                )
                        else:
                            author_doc = {
                                "name": author_name,
                                **author_info,
                                "contributed_articles": [article_ref],
                            }
                            scraper.authors_collection.insert_one(author_doc)

                    processed_count += 1

                    # Update progress based on articles processed with more granular updates
                    progress_tracker.update_progress(
                        f"Processing articles",
                        processed_papers=processed_count,
                        total_papers=total_articles,
                    )

                    # Update progress every 5 articles or on the last article for better granularity
                    if processed_count % 5 == 0 or processed_count == len(articles):
                        progress_tracker.update_progress(
                            f"Processed {processed_count} articles",
                            processed_papers=processed_count,
                            total_papers=total_articles,
                        )

                except Exception as e:
                    log_with_context(
                        logger,
                        logging.ERROR,
                        f"Error processing article",
                        operation="store_articles",
                        task_id=task_id,
                        error_context=f"Article ID: {article_data.get('_id', 'unknown')}, Error: {str(e)}",
                    )

            storage_duration = int((time.time() - storage_start_time) * 1000)

            progress_tracker.update_progress(
                "ArXiv scraping completed",
                processed_papers=processed_count,
                total_papers=total_articles,
            )

            log_with_context(
                logger,
                logging.INFO,
                f"Article storage processing completed",
                operation="store_articles",
                task_id=task_id,
                duration=storage_duration,
                count=processed_count,
            )

            with task_lock:
                if task_id in active_tasks:
                    active_tasks[task_id]["result"] = {
                        "message": "ArXiv scraping completed successfully",
                        "articles_found": len(articles),
                        "articles_processed": processed_count,
                    }

            log_with_context(
                logger,
                logging.INFO,
                f"ArXiv scraping session completed successfully",
                operation="scraping_session",
                task_id=task_id,
                count=processed_count,
            )

        # Execute the scraping
        tracked_fetch_and_store()

        # Mark task as completed
        with task_lock:
            if task_id in active_tasks:
                task = active_tasks[task_id]
                if task["status"] != "cancelled":
                    task["status"] = "completed"
                    task["completed_at"] = datetime.utcnow().isoformat()
                    task["progress"] = 100

                    total_duration = int((time.time() - thread_start_time) * 1000)

                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Task marked as completed successfully",
                        operation="task_completion",
                        task_id=task_id,
                        duration=total_duration,
                    )

    except Exception as e:
        total_duration = int((time.time() - thread_start_time) * 1000)

        log_with_context(
            logger,
            logging.ERROR,
            f"Critical error in ArXiv scraping task",
            operation="run_arxiv_scraper",
            task_id=task_id,
            duration=total_duration,
            error_context=str(e),
        )

        with task_lock:
            if task_id in active_tasks:
                active_tasks[task_id]["status"] = "failed"
                active_tasks[task_id]["error"] = str(e)
                active_tasks[task_id]["completed_at"] = datetime.utcnow().isoformat()

                log_with_context(
                    logger,
                    logging.ERROR,
                    f"Task marked as failed",
                    operation="task_failure",
                    task_id=task_id,
                    error_context=str(e),
                )


def run_author_publications_scraper(task_id: str, parameters: dict = None):
    """Run the Author Publications scraper in a separate thread"""
    # Set correlation ID for this task execution
    set_correlation_id(task_id)
    thread_start_time = time.time()

    progress_tracker = AuthorProgressTracker(task_id)

    try:
        # Log task thread startup
        log_with_context(
            logger,
            logging.INFO,
            "=== AUTHOR PUBLICATIONS SCRAPER THREAD STARTED ===",
            operation="run_author_publications_scraper",
            task_id=task_id,
        )

        progress_tracker.update_progress(
            "Initializing Author Publications scraper", processed_authors=0
        )

        # Enhanced parameter logging for scraper thread startup
        if parameters:
            log_with_context(
                logger,
                logging.INFO,
                f"Runtime parameters received by scraper thread",
                operation="run_author_publications_scraper",
                task_id=task_id,
                count=len(parameters),
            )

            param_details = []
            for key, value in parameters.items():
                param_details.append(f"{key}={value} (type: {type(value).__name__})")
                logger.info(f"Parameter: {key}={value} (type: {type(value).__name__})")

            log_with_context(
                logger,
                logging.INFO,
                f"Parameter validation and processing complete",
                operation="parameter_processing",
                task_id=task_id,
            )
        else:
            log_with_context(
                logger,
                logging.INFO,
                "No runtime parameters provided - will use default configuration",
                operation="run_author_publications_scraper",
                task_id=task_id,
            )

        # Initialize the scraper with runtime parameters
        init_start_time = time.time()

        log_with_context(
            logger,
            logging.INFO,
            "Initializing AuthorPublicationsScraper instance",
            operation="scraper_init",
            task_id=task_id,
        )

        scraper = AuthorPublicationsScraper(runtime_params=parameters)

        init_duration = int((time.time() - init_start_time) * 1000)

        log_with_context(
            logger,
            logging.INFO,
            "AuthorPublicationsScraper instance created successfully",
            operation="scraper_init",
            task_id=task_id,
            duration=init_duration,
        )

        progress_tracker.update_progress(
            "Starting author publications processing", processed_authors=0
        )

        def progress_callback(
            step: str, processed_authors: int = None, total_authors: int = None
        ):
            """Callback to update progress during scraping"""
            progress_tracker.update_progress(step, processed_authors, total_authors)

        log_with_context(
            logger,
            logging.INFO,
            f"Starting Author Publications scraping session",
            operation="scraping_session",
            task_id=task_id,
        )

        # Log parameter usage with context
        if parameters:
            used_params = []
            if "maxArticlesPerSource" in parameters:
                used_params.append(
                    f"maxArticlesPerSource={parameters['maxArticlesPerSource']}"
                )
            if "authorLimit" in parameters:
                used_params.append(f"authorLimit={parameters['authorLimit']}")
            if "enablePubmed" in parameters:
                used_params.append(f"enablePubmed={parameters['enablePubmed']}")
            if "enableArxiv" in parameters:
                used_params.append(f"enableArxiv={parameters['enableArxiv']}")
            if used_params:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Using request parameters: {', '.join(used_params)}",
                    operation="parameter_usage",
                    task_id=task_id,
                    count=len(used_params),
                )

        # Execute the scraping with progress tracking
        scraping_start_time = time.time()

        log_with_context(
            logger,
            logging.INFO,
            "Starting author publications fetch and storage",
            operation="fetch_author_publications",
            task_id=task_id,
        )

        # Check for task cancellation before starting
        if task_id in active_tasks and active_tasks[task_id]["status"] == "cancelled":
            log_with_context(
                logger,
                logging.INFO,
                f"Task cancellation detected before processing - stopping",
                operation="fetch_author_publications",
                task_id=task_id,
            )
            return

        result = scraper.fetch_and_store_author_publications(
            progress_callback=progress_callback
        )

        scraping_duration = int((time.time() - scraping_start_time) * 1000)

        if not result:
            result = {"authors_processed": 0, "total_articles_found": 0}

        log_with_context(
            logger,
            logging.INFO,
            f"Author publications processing completed",
            operation="fetch_author_publications",
            task_id=task_id,
            duration=scraping_duration,
            authors_processed=result.get("authors_processed", 0),
            articles_found=result.get("total_articles_found", 0),
        )

        progress_tracker.update_progress(
            "Author Publications scraping completed",
            processed_authors=result.get("authors_processed", 0),
        )

        with task_lock:
            if task_id in active_tasks:
                active_tasks[task_id]["result"] = {
                    "message": "Author Publications scraping completed successfully",
                    "authors_processed": result.get("authors_processed", 0),
                    "total_articles_found": result.get("total_articles_found", 0),
                }

        log_with_context(
            logger,
            logging.INFO,
            f"Author Publications scraping session completed successfully",
            operation="scraping_session",
            task_id=task_id,
            authors_processed=result.get("authors_processed", 0),
            articles_found=result.get("total_articles_found", 0),
        )

        # Mark task as completed
        with task_lock:
            if task_id in active_tasks:
                task = active_tasks[task_id]
                if task["status"] != "cancelled":
                    task["status"] = "completed"
                    task["completed_at"] = datetime.utcnow().isoformat()
                    task["progress"] = 100

                    total_duration = int((time.time() - thread_start_time) * 1000)

                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Task marked as completed successfully",
                        operation="task_completion",
                        task_id=task_id,
                        duration=total_duration,
                    )

    except Exception as e:
        total_duration = int((time.time() - thread_start_time) * 1000)

        log_with_context(
            logger,
            logging.ERROR,
            f"Critical error in Author Publications scraping task",
            operation="run_author_publications_scraper",
            task_id=task_id,
            duration=total_duration,
            error_context=str(e),
        )

        with task_lock:
            if task_id in active_tasks:
                active_tasks[task_id]["status"] = "failed"
                active_tasks[task_id]["error"] = str(e)
                active_tasks[task_id]["completed_at"] = datetime.utcnow().isoformat()

                log_with_context(
                    logger,
                    logging.ERROR,
                    f"Task marked as failed",
                    operation="task_failure",
                    task_id=task_id,
                    error_context=str(e),
                )


def run_proxycurl_enrichment(task_id: str, parameters: dict = None):
    """Run the ProxyCurl enrichment service in a separate thread"""
    # Set correlation ID for this task execution
    set_correlation_id(task_id)
    thread_start_time = time.time()

    progress_tracker = ProxyCurlProgressTracker(task_id)

    try:
        # Log task thread startup
        log_with_context(
            logger,
            logging.INFO,
            "=== PROXYCURL ENRICHMENT THREAD STARTED ===",
            operation="run_proxycurl_enrichment",
            task_id=task_id,
        )

        progress_tracker.update_progress(
            "Initializing ProxyCurl enrichment service",
            processed_leads=0,
            processed_orgs=0,
        )

        # Enhanced parameter logging for enrichment thread startup
        if parameters:
            log_with_context(
                logger,
                logging.INFO,
                f"Runtime parameters received by enrichment thread",
                operation="run_proxycurl_enrichment",
                task_id=task_id,
                count=len(parameters),
            )

            param_details = []
            for key, value in parameters.items():
                param_details.append(f"{key}={value} (type: {type(value).__name__})")
                logger.info(f"Parameter: {key}={value} (type: {type(value).__name__})")

            log_with_context(
                logger,
                logging.INFO,
                f"Parameter validation and processing complete",
                operation="parameter_processing",
                task_id=task_id,
            )
        else:
            log_with_context(
                logger,
                logging.INFO,
                "No runtime parameters provided - will use default configuration",
                operation="run_proxycurl_enrichment",
                task_id=task_id,
            )

        # Initialize the enrichment service with runtime parameters
        init_start_time = time.time()

        log_with_context(
            logger,
            logging.INFO,
            "Initializing ProxyCurlEnrichmentService instance",
            operation="enrichment_init",
            task_id=task_id,
        )

        service = ProxyCurlEnrichmentService(runtime_params=parameters)

        init_duration = int((time.time() - init_start_time) * 1000)

        log_with_context(
            logger,
            logging.INFO,
            "ProxyCurlEnrichmentService instance created successfully",
            operation="enrichment_init",
            task_id=task_id,
            duration=init_duration,
        )

        # Extract parameters for enrichment
        batch_size = parameters.get("batchSize", 10) if parameters else 10
        max_batches = parameters.get("maxBatches") if parameters else None
        max_leads = parameters.get("maxLeads") if parameters else None

        progress_tracker.update_progress(
            "Starting ProxyCurl enrichment", processed_leads=0, processed_orgs=0
        )

        def progress_callback(
            step: str,
            processed_leads: int = None,
            total_leads: int = None,
            processed_orgs: int = None,
            total_orgs: int = None,
        ):
            """Callback to update progress during enrichment"""
            progress_tracker.update_progress(
                step, processed_leads, total_leads, processed_orgs, total_orgs
            )

        log_with_context(
            logger,
            logging.INFO,
            f"Starting ProxyCurl enrichment session",
            operation="enrichment_session",
            task_id=task_id,
        )

        # Log parameter usage with context
        if parameters:
            used_params = []
            if "batchSize" in parameters:
                used_params.append(f"batchSize={parameters['batchSize']}")
            if "maxBatches" in parameters:
                used_params.append(f"maxBatches={parameters['maxBatches']}")
            if "maxLeads" in parameters:
                used_params.append(f"maxLeads={parameters['maxLeads']}")
            if "enablePersons" in parameters:
                used_params.append(f"enablePersons={parameters['enablePersons']}")
            if "enableCompanies" in parameters:
                used_params.append(f"enableCompanies={parameters['enableCompanies']}")
            if used_params:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Using request parameters: {', '.join(used_params)}",
                    operation="parameter_usage",
                    task_id=task_id,
                    count=len(used_params),
                )

        # Execute the enrichment with progress tracking
        enrichment_start_time = time.time()

        log_with_context(
            logger,
            logging.INFO,
            "Starting ProxyCurl enrichment process",
            operation="enrichment_process",
            task_id=task_id,
        )

        # Check for task cancellation before starting
        if task_id in active_tasks and active_tasks[task_id]["status"] == "cancelled":
            log_with_context(
                logger,
                logging.INFO,
                f"Task cancellation detected before processing - stopping",
                operation="enrichment_process",
                task_id=task_id,
            )
            service.cancel()
            return

        result = service.run_full_enrichment(
            batch_size=batch_size,
            max_batches=max_batches,
            max_leads=max_leads,
            progress_callback=progress_callback,
            task_id=task_id,
        )

        # Check for cancellation during processing
        if task_id in active_tasks and active_tasks[task_id]["status"] == "cancelled":
            service.cancel()

        enrichment_duration = int((time.time() - enrichment_start_time) * 1000)

        if not result:
            result = {
                "leads": {"processed": 0, "enriched": 0, "failed": 0, "skipped": 0},
                "organizations": {
                    "processed": 0,
                    "enriched": 0,
                    "failed": 0,
                    "skipped": 0,
                },
            }

        log_with_context(
            logger,
            logging.INFO,
            f"ProxyCurl enrichment processing completed",
            operation="enrichment_process",
            task_id=task_id,
            duration=enrichment_duration,
            leads_processed=result["leads"]["processed"],
            leads_enriched=result["leads"]["enriched"],
            orgs_processed=result["organizations"]["processed"],
            orgs_enriched=result["organizations"]["enriched"],
        )

        total_processed = (
            result["leads"]["processed"] + result["organizations"]["processed"]
        )
        total_enriched = (
            result["leads"]["enriched"] + result["organizations"]["enriched"]
        )

        progress_tracker.update_progress(
            "ProxyCurl enrichment completed",
            processed_leads=result["leads"]["processed"],
            processed_orgs=result["organizations"]["processed"],
        )

        with task_lock:
            if task_id in active_tasks:
                active_tasks[task_id]["result"] = {
                    "message": "ProxyCurl enrichment completed successfully",
                    "leads_processed": result["leads"]["processed"],
                    "leads_enriched": result["leads"]["enriched"],
                    "organizations_processed": result["organizations"]["processed"],
                    "organizations_enriched": result["organizations"]["enriched"],
                    "total_processed": total_processed,
                    "total_enriched": total_enriched,
                }

        log_with_context(
            logger,
            logging.INFO,
            f"ProxyCurl enrichment session completed successfully",
            operation="enrichment_session",
            task_id=task_id,
            total_processed=total_processed,
            total_enriched=total_enriched,
        )

        # Mark task as completed
        with task_lock:
            if task_id in active_tasks:
                task = active_tasks[task_id]
                if task["status"] != "cancelled":
                    task["status"] = "completed"
                    task["completed_at"] = datetime.utcnow().isoformat()
                    task["progress"] = 100

                    total_duration = int((time.time() - thread_start_time) * 1000)

                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Task marked as completed successfully",
                        operation="task_completion",
                        task_id=task_id,
                        duration=total_duration,
                    )

    except Exception as e:
        total_duration = int((time.time() - thread_start_time) * 1000)

        log_with_context(
            logger,
            logging.ERROR,
            f"Critical error in ProxyCurl enrichment task",
            operation="run_proxycurl_enrichment",
            task_id=task_id,
            duration=total_duration,
            error_context=str(e),
        )

        with task_lock:
            if task_id in active_tasks:
                active_tasks[task_id]["status"] = "failed"
                active_tasks[task_id]["error"] = str(e)
                active_tasks[task_id]["completed_at"] = datetime.utcnow().isoformat()

                log_with_context(
                    logger,
                    logging.ERROR,
                    f"Task marked as failed",
                    operation="task_failure",
                    task_id=task_id,
                    error_context=str(e),
                )


def run_organization_linking(task_id: str, parameters: dict = None):
    """Run the Organization Linking service in a separate thread"""
    # Set correlation ID for this task execution
    set_correlation_id(task_id)
    thread_start_time = time.time()

    progress_tracker = OrganizationLinkingProgressTracker(task_id)

    try:
        # Log task thread startup
        log_with_context(
            logger,
            logging.INFO,
            "=== ORGANIZATION LINKING THREAD STARTED ===",
            operation="run_organization_linking",
            task_id=task_id,
        )

        progress_tracker.update_progress(
            "Initializing Organization Linking service", processed_affiliations=0
        )

        # Enhanced parameter logging for service thread startup
        if parameters:
            log_with_context(
                logger,
                logging.INFO,
                f"Runtime parameters received by service thread",
                operation="run_organization_linking",
                task_id=task_id,
                count=len(parameters),
            )

            param_details = []
            for key, value in parameters.items():
                param_details.append(f"{key}={value} (type: {type(value).__name__})")
                logger.info(f"Parameter: {key}={value} (type: {type(value).__name__})")

            log_with_context(
                logger,
                logging.INFO,
                f"Parameter validation and processing complete",
                operation="parameter_processing",
                task_id=task_id,
            )
        else:
            log_with_context(
                logger,
                logging.INFO,
                "No runtime parameters provided - will use default configuration",
                operation="run_organization_linking",
                task_id=task_id,
            )

        # Initialize the organization linking service with runtime parameters
        init_start_time = time.time()

        log_with_context(
            logger,
            logging.INFO,
            "Initializing OrganizationLinkingService instance",
            operation="service_init",
            task_id=task_id,
        )

        service = OrganizationLinkingService()

        init_duration = int((time.time() - init_start_time) * 1000)

        log_with_context(
            logger,
            logging.INFO,
            "OrganizationLinkingService instance created successfully",
            operation="service_init",
            task_id=task_id,
            duration=init_duration,
        )

        # Extract parameters for organization linking
        batch_size = parameters.get("batchSize", 100) if parameters else 100
        max_batches = parameters.get("maxBatches") if parameters else None
        max_affiliations = parameters.get("maxAffiliations") if parameters else None
        confidence_threshold = (
            parameters.get("confidenceThreshold", 0.7) if parameters else 0.7
        )
        enable_ror_lookup = (
            parameters.get("enableRorLookup", True) if parameters else True
        )

        progress_tracker.update_progress(
            "Starting Organization Linking process", processed_affiliations=0
        )

        def progress_callback(
            step: str,
            processed_affiliations: int = None,
            total_affiliations: int = None,
            batches_processed: int = None,
            total_batches: int = None,
        ):
            """Callback to update progress during organization linking"""
            progress_tracker.update_progress(
                step,
                processed_affiliations,
                total_affiliations,
                batches_processed,
                total_batches,
            )

        log_with_context(
            logger,
            logging.INFO,
            f"Starting Organization Linking session",
            operation="linking_session",
            task_id=task_id,
        )

        # Log parameter usage with context
        if parameters:
            used_params = []
            if "batchSize" in parameters:
                used_params.append(f"batchSize={parameters['batchSize']}")
            if "maxBatches" in parameters:
                used_params.append(f"maxBatches={parameters['maxBatches']}")
            if "maxAffiliations" in parameters:
                used_params.append(f"maxAffiliations={parameters['maxAffiliations']}")
            if "confidenceThreshold" in parameters:
                used_params.append(
                    f"confidenceThreshold={parameters['confidenceThreshold']}"
                )
            if "enableRorLookup" in parameters:
                used_params.append(f"enableRorLookup={parameters['enableRorLookup']}")
            if used_params:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Using request parameters: {', '.join(used_params)}",
                    operation="parameter_usage",
                    task_id=task_id,
                    count=len(used_params),
                )

        # Execute the organization linking with progress tracking
        linking_start_time = time.time()

        log_with_context(
            logger,
            logging.INFO,
            "Starting Organization Linking process",
            operation="linking_process",
            task_id=task_id,
        )

        # Check for task cancellation before starting
        if task_id in active_tasks and active_tasks[task_id]["status"] == "cancelled":
            log_with_context(
                logger,
                logging.INFO,
                f"Task cancellation detected before processing - stopping",
                operation="linking_process",
                task_id=task_id,
            )
            return

        result = run_batch_organization_linking(
            service=service,
            batch_size=batch_size,
            max_batches=max_batches,
            max_affiliations=max_affiliations,
            confidence_threshold=confidence_threshold,
            enable_ror_lookup=enable_ror_lookup,
            progress_callback=progress_callback,
            task_id=task_id,
        )

        # Check for cancellation during processing
        if task_id in active_tasks and active_tasks[task_id]["status"] == "cancelled":
            return

        linking_duration = int((time.time() - linking_start_time) * 1000)

        if not result:
            result = {
                "affiliations_processed": 0,
                "organizations_created": 0,
                "links_created": 0,
                "batches_processed": 0,
            }

        log_with_context(
            logger,
            logging.INFO,
            f"Organization Linking processing completed",
            operation="linking_process",
            task_id=task_id,
            duration=linking_duration,
            affiliations_processed=result.get("affiliations_processed", 0),
            organizations_created=result.get("organizations_created", 0),
            links_created=result.get("links_created", 0),
        )

        progress_tracker.update_progress(
            "Organization Linking completed",
            processed_affiliations=result.get("affiliations_processed", 0),
        )

        with task_lock:
            if task_id in active_tasks:
                active_tasks[task_id]["result"] = {
                    "message": "Organization Linking completed successfully",
                    "affiliations_processed": result.get("affiliations_processed", 0),
                    "organizations_created": result.get("organizations_created", 0),
                    "links_created": result.get("links_created", 0),
                    "batches_processed": result.get("batches_processed", 0),
                }

        log_with_context(
            logger,
            logging.INFO,
            f"Organization Linking session completed successfully",
            operation="linking_session",
            task_id=task_id,
            affiliations_processed=result.get("affiliations_processed", 0),
            organizations_created=result.get("organizations_created", 0),
        )

        # Mark task as completed
        with task_lock:
            if task_id in active_tasks:
                task = active_tasks[task_id]
                if task["status"] != "cancelled":
                    task["status"] = "completed"
                    task["completed_at"] = datetime.utcnow().isoformat()
                    task["progress"] = 100

                    total_duration = int((time.time() - thread_start_time) * 1000)

                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Task marked as completed successfully",
                        operation="task_completion",
                        task_id=task_id,
                        duration=total_duration,
                    )

    except Exception as e:
        total_duration = int((time.time() - thread_start_time) * 1000)

        log_with_context(
            logger,
            logging.ERROR,
            f"Critical error in Organization Linking task",
            operation="run_organization_linking",
            task_id=task_id,
            duration=total_duration,
            error_context=str(e),
        )

        with task_lock:
            if task_id in active_tasks:
                active_tasks[task_id]["status"] = "failed"
                active_tasks[task_id]["error"] = str(e)
                active_tasks[task_id]["completed_at"] = datetime.utcnow().isoformat()

                log_with_context(
                    logger,
                    logging.ERROR,
                    f"Task marked as failed",
                    operation="task_failure",
                    task_id=task_id,
                    error_context=str(e),
                )


def run_batch_organization_linking(
    service,
    batch_size,
    max_batches,
    max_affiliations,
    confidence_threshold,
    enable_ror_lookup,
    progress_callback,
    task_id,
):
    """Run batch organization linking processing"""
    from src.shared import mongo_handler

    try:
        # Get leads with affiliations that need organization linking
        leads_with_affiliations = get_leads_for_organization_linking(max_affiliations)

        if not leads_with_affiliations:
            log_with_context(
                logger,
                logging.INFO,
                "No leads with affiliations found for organization linking",
                operation="batch_linking",
                task_id=task_id,
            )
            return {
                "affiliations_processed": 0,
                "organizations_created": 0,
                "links_created": 0,
                "batches_processed": 0,
            }

        total_affiliations = len(leads_with_affiliations)
        total_batches = (
            min((total_affiliations + batch_size - 1) // batch_size, max_batches)
            if max_batches
            else (total_affiliations + batch_size - 1) // batch_size
        )

        progress_callback(
            "Starting batch processing", 0, total_affiliations, 0, total_batches
        )

        processed_affiliations = 0
        batches_processed = 0
        total_organizations_created = 0
        total_links_created = 0

        # Process in batches
        for batch_start in range(0, total_affiliations, batch_size):
            # Check for cancellation
            if (
                task_id in active_tasks
                and active_tasks[task_id]["status"] == "cancelled"
            ):
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Task cancellation detected - stopping batch processing",
                    operation="batch_linking",
                    task_id=task_id,
                    count=processed_affiliations,
                )
                break

            # Check max batches limit
            if max_batches and batches_processed >= max_batches:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Reached maximum batch limit: {max_batches}",
                    operation="batch_linking",
                    task_id=task_id,
                )
                break

            batch_end = min(batch_start + batch_size, total_affiliations)
            batch_items = leads_with_affiliations[batch_start:batch_end]

            progress_callback(
                f"Processing batch {batches_processed + 1}/{total_batches}",
                processed_affiliations,
                total_affiliations,
                batches_processed,
                total_batches,
            )

            # Process batch
            batch_result = service.batch_process_affiliations(batch_items)

            processed_affiliations += batch_result.get("processed", 0)
            total_organizations_created += batch_result.get("organizations_created", 0)
            total_links_created += batch_result.get("links_created", 0)
            batches_processed += 1

            progress_callback(
                f"Completed batch {batches_processed}/{total_batches}",
                processed_affiliations,
                total_affiliations,
                batches_processed,
                total_batches,
            )

            log_with_context(
                logger,
                logging.INFO,
                f"Batch {batches_processed} completed: processed {len(batch_items)} affiliations",
                operation="batch_linking",
                task_id=task_id,
                count=len(batch_items),
            )

        return {
            "affiliations_processed": processed_affiliations,
            "organizations_created": total_organizations_created,
            "links_created": total_links_created,
            "batches_processed": batches_processed,
        }

    except Exception as e:
        log_with_context(
            logger,
            logging.ERROR,
            f"Error in batch organization linking",
            operation="batch_linking",
            task_id=task_id,
            error_context=str(e),
        )
        raise


def get_leads_for_organization_linking(max_affiliations=None):
    """Get leads with affiliations that need organization linking"""
    from src.shared import mongo_handler

    try:
        # Query for leads that have affiliations but no organization links
        # or leads that have been updated recently and might need re-linking
        query = {
            "$and": [
                {"affiliations": {"$exists": True, "$not": {"$size": 0}}},
                {
                    "$or": [
                        {"organization_links": {"$exists": False}},
                        {"organization_links": {"$size": 0}},
                        {"needs_organization_linking": True},
                    ]
                },
            ]
        }

        limit = max_affiliations if max_affiliations else 0
        leads = mongo_handler.get_leads_by_filter(query, limit=limit)

        # Convert to required format for batch processing
        result = []
        for lead in leads:
            affiliations = lead.get("affiliations", [])
            if affiliations:
                result.append(
                    {"person_id": str(lead["_id"]), "affiliations": affiliations}
                )

        return result

    except Exception as e:
        logger.error(f"Error getting leads for organization linking: {e}")
        return []


def run_connection_detection(task_id: str, parameters: dict = None):
    """Run the Connection Detection service in a separate thread"""
    # Set correlation ID for this task execution
    set_correlation_id(task_id)
    thread_start_time = time.time()

    progress_tracker = ConnectionDetectionProgressTracker(task_id)

    try:
        # Log task thread startup
        log_with_context(
            logger,
            logging.INFO,
            "=== CONNECTION DETECTION THREAD STARTED ===",
            operation="run_connection_detection",
            task_id=task_id,
        )

        progress_tracker.update_progress(
            "Initializing Connection Detection service", processed_personnel=0
        )

        # Enhanced parameter logging for service thread startup
        if parameters:
            log_with_context(
                logger,
                logging.INFO,
                f"Runtime parameters received by service thread",
                operation="run_connection_detection",
                task_id=task_id,
                count=len(parameters),
            )

            param_details = []
            for key, value in parameters.items():
                param_details.append(f"{key}={value} (type: {type(value).__name__})")
                logger.info(f"Parameter: {key}={value} (type: {type(value).__name__})")

            log_with_context(
                logger,
                logging.INFO,
                f"Parameter validation and processing complete",
                operation="parameter_processing",
                task_id=task_id,
            )
        else:
            log_with_context(
                logger,
                logging.INFO,
                "No runtime parameters provided - will use default configuration",
                operation="run_connection_detection",
                task_id=task_id,
            )

        # Initialize the connection detection service with runtime parameters
        init_start_time = time.time()

        log_with_context(
            logger,
            logging.INFO,
            "Initializing ConnectionDetectionService instance",
            operation="service_init",
            task_id=task_id,
        )

        service = ConnectionDetectionService(runtime_params=parameters)

        init_duration = int((time.time() - init_start_time) * 1000)

        log_with_context(
            logger,
            logging.INFO,
            "ConnectionDetectionService instance created successfully",
            operation="service_init",
            task_id=task_id,
            duration=init_duration,
        )

        # Extract parameters for connection detection
        batch_size = parameters.get("batchSize", 100) if parameters else 100
        max_batches = parameters.get("maxBatches") if parameters else None
        max_personnel = parameters.get("maxPersonnel") if parameters else None
        confidence_threshold = (
            parameters.get("confidenceThreshold", 0.7) if parameters else 0.7
        )
        connection_types = (
            parameters.get(
                "connectionTypes", ["colleague", "coauthor", "collaboration"]
            )
            if parameters
            else ["colleague", "coauthor", "collaboration"]
        )

        progress_tracker.update_progress(
            "Starting Connection Detection process", processed_personnel=0
        )

        def progress_callback(
            step: str,
            processed_personnel: int = None,
            total_personnel: int = None,
            batches_processed: int = None,
            total_batches: int = None,
        ):
            """Callback to update progress during connection detection"""
            progress_tracker.update_progress(
                step,
                processed_personnel,
                total_personnel,
                batches_processed,
                total_batches,
            )

        log_with_context(
            logger,
            logging.INFO,
            f"Starting Connection Detection session",
            operation="detection_session",
            task_id=task_id,
        )

        # Log parameter usage with context
        if parameters:
            used_params = []
            if "batchSize" in parameters:
                used_params.append(f"batchSize={parameters['batchSize']}")
            if "maxBatches" in parameters:
                used_params.append(f"maxBatches={parameters['maxBatches']}")
            if "maxPersonnel" in parameters:
                used_params.append(f"maxPersonnel={parameters['maxPersonnel']}")
            if "confidenceThreshold" in parameters:
                used_params.append(
                    f"confidenceThreshold={parameters['confidenceThreshold']}"
                )
            if "connectionTypes" in parameters:
                used_params.append(f"connectionTypes={parameters['connectionTypes']}")
            if used_params:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Using request parameters: {', '.join(used_params)}",
                    operation="parameter_usage",
                    task_id=task_id,
                    count=len(used_params),
                )

        # Execute the connection detection with progress tracking
        detection_start_time = time.time()

        log_with_context(
            logger,
            logging.INFO,
            "Starting Connection Detection process",
            operation="detection_process",
            task_id=task_id,
        )

        # Check for task cancellation before starting
        if task_id in active_tasks and active_tasks[task_id]["status"] == "cancelled":
            log_with_context(
                logger,
                logging.INFO,
                f"Task cancellation detected before processing - stopping",
                operation="detection_process",
                task_id=task_id,
            )
            return

        result = run_batch_connection_detection(
            service=service,
            batch_size=batch_size,
            max_batches=max_batches,
            max_personnel=max_personnel,
            confidence_threshold=confidence_threshold,
            connection_types=connection_types,
            progress_callback=progress_callback,
            task_id=task_id,
        )

        # Check for cancellation during processing
        if task_id in active_tasks and active_tasks[task_id]["status"] == "cancelled":
            return

        detection_duration = int((time.time() - detection_start_time) * 1000)

        if not result:
            result = {
                "personnel_processed": 0,
                "connections_detected": 0,
                "connections_stored": 0,
                "batches_processed": 0,
            }

        log_with_context(
            logger,
            logging.INFO,
            f"Connection Detection processing completed",
            operation="detection_process",
            task_id=task_id,
            duration=detection_duration,
            personnel_processed=result.get("personnel_processed", 0),
            connections_detected=result.get("connections_detected", 0),
            connections_stored=result.get("connections_stored", 0),
        )

        progress_tracker.update_progress(
            "Connection Detection completed",
            processed_personnel=result.get("personnel_processed", 0),
            connections_detected=result.get("connections_detected", 0),
        )

        with task_lock:
            if task_id in active_tasks:
                active_tasks[task_id]["result"] = {
                    "message": "Connection Detection completed successfully",
                    "personnel_processed": result.get("personnel_processed", 0),
                    "connections_detected": result.get("connections_detected", 0),
                    "connections_stored": result.get("connections_stored", 0),
                    "batches_processed": result.get("batches_processed", 0),
                }

        log_with_context(
            logger,
            logging.INFO,
            f"Connection Detection session completed successfully",
            operation="detection_session",
            task_id=task_id,
            personnel_processed=result.get("personnel_processed", 0),
            connections_detected=result.get("connections_detected", 0),
        )

        # Mark task as completed
        with task_lock:
            if task_id in active_tasks:
                task = active_tasks[task_id]
                if task["status"] != "cancelled":
                    task["status"] = "completed"
                    task["completed_at"] = datetime.utcnow().isoformat()
                    task["progress"] = 100

                    total_duration = int((time.time() - thread_start_time) * 1000)

                    log_with_context(
                        logger,
                        logging.INFO,
                        f"Task marked as completed successfully",
                        operation="task_completion",
                        task_id=task_id,
                        duration=total_duration,
                    )

    except Exception as e:
        total_duration = int((time.time() - thread_start_time) * 1000)

        log_with_context(
            logger,
            logging.ERROR,
            f"Critical error in Connection Detection task",
            operation="run_connection_detection",
            task_id=task_id,
            duration=total_duration,
            error_context=str(e),
        )

        with task_lock:
            if task_id in active_tasks:
                active_tasks[task_id]["status"] = "failed"
                active_tasks[task_id]["error"] = str(e)
                active_tasks[task_id]["completed_at"] = datetime.utcnow().isoformat()

                log_with_context(
                    logger,
                    logging.ERROR,
                    f"Task marked as failed",
                    operation="task_failure",
                    task_id=task_id,
                    error_context=str(e),
                )


def run_batch_connection_detection(
    service,
    batch_size,
    max_batches,
    max_personnel,
    confidence_threshold,
    connection_types,
    progress_callback,
    task_id,
):
    """Run batch connection detection processing"""
    from src.shared import mongo_handler

    try:
        # Get personnel records for connection detection
        personnel_list = get_personnel_for_connection_detection(max_personnel)

        if not personnel_list:
            log_with_context(
                logger,
                logging.INFO,
                "No personnel found for connection detection",
                operation="batch_detection",
                task_id=task_id,
            )
            return {
                "personnel_processed": 0,
                "connections_detected": 0,
                "connections_stored": 0,
                "batches_processed": 0,
            }

        total_personnel = len(personnel_list)
        total_batches = (
            min((total_personnel + batch_size - 1) // batch_size, max_batches)
            if max_batches
            else (total_personnel + batch_size - 1) // batch_size
        )

        progress_callback(
            "Starting batch processing", 0, total_personnel, 0, total_batches
        )

        # Use service's batch detection method
        result = service.batch_detect_connections(
            personnel_batch=personnel_list,
            batch_size=batch_size,
            max_batches=max_batches,
            connection_types=connection_types,
            progress_callback=progress_callback,
            task_id=task_id,
        )

        return result

    except Exception as e:
        log_with_context(
            logger,
            logging.ERROR,
            f"Error in batch connection detection",
            operation="batch_detection",
            task_id=task_id,
            error_context=str(e),
        )
        raise


def get_personnel_for_connection_detection(max_personnel=None):
    """Get personnel records for connection detection"""
    from src.shared import mongo_handler

    try:
        # Query for leads that could have connections but haven't been analyzed yet
        # or leads that have been updated recently and might need re-analysis
        query = {
            "$and": [
                {"name": {"$exists": True, "$ne": ""}},
                {
                    "$or": [
                        {"connections": {"$exists": False}},
                        {"connections": {"$size": 0}},
                        {"needs_connection_detection": True},
                    ]
                },
            ]
        }

        limit = max_personnel if max_personnel else 0
        leads = mongo_handler.get_leads_by_filter(query, limit=limit)

        # Convert to required format for batch processing
        result = []
        for lead in leads:
            result.append(
                {
                    "person_id": str(lead["_id"]),
                    "name": lead.get("name", ""),
                    "job_title": lead.get("job_title", ""),
                    "affiliations": lead.get("affiliations", []),
                    "email": lead.get("email", ""),
                    "research_areas": lead.get("research_areas", []),
                }
            )

        return result

    except Exception as e:
        logger.error(f"Error getting personnel for connection detection: {e}")
        return []


@tasks_bp.route("/start", methods=["POST"])
def start_task():
    """Start a new task."""
    request_start_time = time.time()
    task_id = str(uuid.uuid4())

    # Set correlation ID for this request
    set_correlation_id(task_id)

    # Parse request data
    request_data = request.json or {}
    task_type = request_data.get("task_type", "unknown")
    parameters = request_data.get("parameters", {})

    # Enhanced parameter logging for API level
    log_with_context(
        logger,
        logging.INFO,
        "=== TASK START REQUEST RECEIVED ===",
        operation="start_task",
        task_id=task_id,
    )

    logger.info(f"Task Type: {task_type}")
    logger.info(f"Request Body: {request_data}")
    logger.info(f"Client IP: {request.remote_addr}")
    logger.info(f"User Agent: {request.headers.get('User-Agent', 'Unknown')}")

    if parameters:
        log_with_context(
            logger,
            logging.INFO,
            f"Request parameters received from frontend",
            operation="parameter_validation",
            task_id=task_id,
            count=len(parameters),
        )

        for key, value in parameters.items():
            logger.info(f"Parameter: {key}={value} (type: {type(value).__name__})")
    else:
        log_with_context(
            logger,
            logging.INFO,
            "No parameters provided - will use default configuration",
            operation="parameter_validation",
            task_id=task_id,
            count=0,
        )

    if task_type not in [
        "pubmed",
        "arxiv",
        "author_publications",
        "proxycurl_enrichment",
        "organization_linking",
        "connection_detection",
    ]:
        log_with_context(
            logger,
            logging.ERROR,
            f"Unsupported task type requested",
            operation="start_task",
            task_id=task_id,
            error_context=f"Requested type: {task_type}",
        )
        return (
            jsonify(
                {
                    "success": False,
                    "error": f"Unsupported task type: {task_type}. Supported types: pubmed, arxiv, author_publications, proxycurl_enrichment, organization_linking, connection_detection",
                }
            ),
            400,
        )

    # Enhanced parameter validation with comprehensive logging
    validated_parameters = {}
    validation_results = []

    if parameters:
        logger.info(f"=== PARAMETER VALIDATION ===")

        if task_type == "pubmed":
            # PubMed parameter validation
            # Validate maxResult parameter
            if "maxResult" in parameters:
                max_result = parameters.get("maxResult")
                if isinstance(max_result, int) and (1 <= max_result <= 10000):
                    validated_parameters["maxResult"] = max_result
                    validation_results.append(f"✓ maxResult: {max_result} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - maxResult: {max_result}"
                    )
                else:
                    validation_results.append(
                        f"✗ maxResult: {max_result} (invalid - must be integer 1-10000)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - maxResult: {max_result} (must be integer between 1-10000)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid maxResult parameter '{max_result}'. Must be integer between 1-10000.",
                            }
                        ),
                        400,
                    )

            # Validate maxAgeMonth parameter
            if "maxAgeMonth" in parameters:
                max_age_month = parameters.get("maxAgeMonth")
                if isinstance(max_age_month, int) and (1 <= max_age_month <= 120):
                    validated_parameters["maxAgeMonth"] = max_age_month
                    validation_results.append(f"✓ maxAgeMonth: {max_age_month} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - maxAgeMonth: {max_age_month}"
                    )
                else:
                    validation_results.append(
                        f"✗ maxAgeMonth: {max_age_month} (invalid - must be integer 1-120)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - maxAgeMonth: {max_age_month} (must be integer between 1-120)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid maxAgeMonth parameter '{max_age_month}'. Must be integer between 1-120.",
                            }
                        ),
                        400,
                    )

            # Validate query parameter
            if "query" in parameters:
                query = parameters.get("query")
                if isinstance(query, str) and query.strip():
                    validated_parameters["query"] = query.strip()
                    validation_results.append(f"✓ query: '{query.strip()}' (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - query: '{query.strip()}'"
                    )
                else:
                    validation_results.append(
                        f"✗ query: '{query}' (invalid - must be non-empty string)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - query: '{query}' (must be non-empty string)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid query parameter '{query}'. Must be non-empty string.",
                            }
                        ),
                        400,
                    )

        elif task_type == "arxiv":
            # ArXiv parameter validation
            # Validate maxArticles parameter
            if "maxArticles" in parameters:
                max_articles = parameters.get("maxArticles")
                if isinstance(max_articles, int) and (1 <= max_articles <= 10000):
                    validated_parameters["maxArticles"] = max_articles
                    validation_results.append(f"✓ maxArticles: {max_articles} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - maxArticles: {max_articles}"
                    )
                else:
                    validation_results.append(
                        f"✗ maxArticles: {max_articles} (invalid - must be integer 1-10000)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - maxArticles: {max_articles} (must be integer between 1-10000)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid maxArticles parameter '{max_articles}'. Must be integer between 1-10000.",
                            }
                        ),
                        400,
                    )

            # Validate query parameter
            if "query" in parameters:
                query = parameters.get("query")
                if isinstance(query, str) and query.strip():
                    validated_parameters["query"] = query.strip()
                    validation_results.append(f"✓ query: '{query.strip()}' (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - query: '{query.strip()}'"
                    )
                else:
                    validation_results.append(
                        f"✗ query: '{query}' (invalid - must be non-empty string)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - query: '{query}' (must be non-empty string)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid query parameter '{query}'. Must be non-empty string.",
                            }
                        ),
                        400,
                    )

            # Validate sortBy parameter
            if "sortBy" in parameters:
                sort_by = parameters.get("sortBy")
                valid_sort_options = ["relevance", "lastUpdatedDate", "submittedDate"]
                valid_sort_options_lower = [
                    option.lower() for option in valid_sort_options
                ]
                if (
                    isinstance(sort_by, str)
                    and sort_by.lower() in valid_sort_options_lower
                ):
                    validated_parameters["sortBy"] = sort_by
                    validation_results.append(f"✓ sortBy: '{sort_by}' (valid)")
                    logger.info(f"Parameter validation SUCCESS - sortBy: '{sort_by}'")
                else:
                    validation_results.append(
                        f"✗ sortBy: '{sort_by}' (invalid - must be one of: {valid_sort_options})"
                    )
                    logger.error(
                        f"Parameter validation FAILED - sortBy: '{sort_by}' (must be one of: {valid_sort_options})"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid sortBy parameter '{sort_by}'. Must be one of: {valid_sort_options}.",
                            }
                        ),
                        400,
                    )

            # Validate sortOrder parameter
            if "sortOrder" in parameters:
                sort_order = parameters.get("sortOrder")
                valid_order_options = ["ascending", "descending"]
                valid_order_options_lower = [
                    option.lower() for option in valid_order_options
                ]
                if (
                    isinstance(sort_order, str)
                    and sort_order.lower() in valid_order_options_lower
                ):
                    validated_parameters["sortOrder"] = sort_order
                    validation_results.append(f"✓ sortOrder: '{sort_order}' (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - sortOrder: '{sort_order}'"
                    )
                else:
                    validation_results.append(
                        f"✗ sortOrder: '{sort_order}' (invalid - must be one of: {valid_order_options})"
                    )
                    logger.error(
                        f"Parameter validation FAILED - sortOrder: '{sort_order}' (must be one of: {valid_order_options})"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid sortOrder parameter '{sort_order}'. Must be one of: {valid_order_options}.",
                            }
                        ),
                        400,
                    )

        elif task_type == "author_publications":
            # Author Publications parameter validation
            # Validate maxArticlesPerSource parameter
            if "maxArticlesPerSource" in parameters:
                max_articles_per_source = parameters.get("maxArticlesPerSource")
                if isinstance(max_articles_per_source, int) and (
                    1 <= max_articles_per_source <= 100
                ):
                    validated_parameters[
                        "maxArticlesPerSource"
                    ] = max_articles_per_source
                    validation_results.append(
                        f"✓ maxArticlesPerSource: {max_articles_per_source} (valid)"
                    )
                    logger.info(
                        f"Parameter validation SUCCESS - maxArticlesPerSource: {max_articles_per_source}"
                    )
                else:
                    validation_results.append(
                        f"✗ maxArticlesPerSource: {max_articles_per_source} (invalid - must be integer 1-100)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - maxArticlesPerSource: {max_articles_per_source} (must be integer between 1-100)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid maxArticlesPerSource parameter '{max_articles_per_source}'. Must be integer between 1-100.",
                            }
                        ),
                        400,
                    )

            # Validate authorLimit parameter (optional)
            if "authorLimit" in parameters:
                author_limit = parameters.get("authorLimit")
                if isinstance(author_limit, int) and author_limit > 0:
                    validated_parameters["authorLimit"] = author_limit
                    validation_results.append(f"✓ authorLimit: {author_limit} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - authorLimit: {author_limit}"
                    )
                else:
                    validation_results.append(
                        f"✗ authorLimit: {author_limit} (invalid - must be positive integer)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - authorLimit: {author_limit} (must be positive integer)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid authorLimit parameter '{author_limit}'. Must be positive integer.",
                            }
                        ),
                        400,
                    )

            # Validate enablePubmed parameter
            if "enablePubmed" in parameters:
                enable_pubmed = parameters.get("enablePubmed")
                if isinstance(enable_pubmed, bool):
                    validated_parameters["enablePubmed"] = enable_pubmed
                    validation_results.append(
                        f"✓ enablePubmed: {enable_pubmed} (valid)"
                    )
                    logger.info(
                        f"Parameter validation SUCCESS - enablePubmed: {enable_pubmed}"
                    )
                else:
                    validation_results.append(
                        f"✗ enablePubmed: {enable_pubmed} (invalid - must be boolean)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - enablePubmed: {enable_pubmed} (must be boolean)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid enablePubmed parameter '{enable_pubmed}'. Must be boolean.",
                            }
                        ),
                        400,
                    )

            # Validate enableArxiv parameter
            if "enableArxiv" in parameters:
                enable_arxiv = parameters.get("enableArxiv")
                if isinstance(enable_arxiv, bool):
                    validated_parameters["enableArxiv"] = enable_arxiv
                    validation_results.append(f"✓ enableArxiv: {enable_arxiv} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - enableArxiv: {enable_arxiv}"
                    )
                else:
                    validation_results.append(
                        f"✗ enableArxiv: {enable_arxiv} (invalid - must be boolean)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - enableArxiv: {enable_arxiv} (must be boolean)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid enableArxiv parameter '{enable_arxiv}'. Must be boolean.",
                            }
                        ),
                        400,
                    )

        elif task_type == "proxycurl_enrichment":
            # ProxyCurl Enrichment parameter validation
            # Validate batchSize parameter
            if "batchSize" in parameters:
                batch_size = parameters.get("batchSize")
                if isinstance(batch_size, int) and (1 <= batch_size <= 100):
                    validated_parameters["batchSize"] = batch_size
                    validation_results.append(f"✓ batchSize: {batch_size} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - batchSize: {batch_size}"
                    )
                else:
                    validation_results.append(
                        f"✗ batchSize: {batch_size} (invalid - must be integer 1-100)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - batchSize: {batch_size} (must be integer between 1-100)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid batchSize parameter '{batch_size}'. Must be integer between 1-100.",
                            }
                        ),
                        400,
                    )

            # Validate maxBatches parameter (optional)
            if "maxBatches" in parameters:
                max_batches = parameters.get("maxBatches")
                if isinstance(max_batches, int) and max_batches > 0:
                    validated_parameters["maxBatches"] = max_batches
                    validation_results.append(f"✓ maxBatches: {max_batches} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - maxBatches: {max_batches}"
                    )
                else:
                    validation_results.append(
                        f"✗ maxBatches: {max_batches} (invalid - must be positive integer)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - maxBatches: {max_batches} (must be positive integer)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid maxBatches parameter '{max_batches}'. Must be positive integer.",
                            }
                        ),
                        400,
                    )

            # Validate maxLeads parameter (optional)
            if "maxLeads" in parameters:
                max_leads = parameters.get("maxLeads")
                if isinstance(max_leads, int) and max_leads > 0:
                    validated_parameters["maxLeads"] = max_leads
                    validation_results.append(f"✓ maxLeads: {max_leads} (valid)")
                    logger.info(f"Parameter validation SUCCESS - maxLeads: {max_leads}")
                else:
                    validation_results.append(
                        f"✗ maxLeads: {max_leads} (invalid - must be positive integer)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - maxLeads: {max_leads} (must be positive integer)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid maxLeads parameter '{max_leads}'. Must be positive integer.",
                            }
                        ),
                        400,
                    )

            # Validate enablePersons parameter
            if "enablePersons" in parameters:
                enable_persons = parameters.get("enablePersons")
                if isinstance(enable_persons, bool):
                    validated_parameters["enablePersons"] = enable_persons
                    validation_results.append(
                        f"✓ enablePersons: {enable_persons} (valid)"
                    )
                    logger.info(
                        f"Parameter validation SUCCESS - enablePersons: {enable_persons}"
                    )
                else:
                    validation_results.append(
                        f"✗ enablePersons: {enable_persons} (invalid - must be boolean)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - enablePersons: {enable_persons} (must be boolean)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid enablePersons parameter '{enable_persons}'. Must be boolean.",
                            }
                        ),
                        400,
                    )

            # Validate enableCompanies parameter
            if "enableCompanies" in parameters:
                enable_companies = parameters.get("enableCompanies")
                if isinstance(enable_companies, bool):
                    validated_parameters["enableCompanies"] = enable_companies
                    validation_results.append(
                        f"✓ enableCompanies: {enable_companies} (valid)"
                    )
                    logger.info(
                        f"Parameter validation SUCCESS - enableCompanies: {enable_companies}"
                    )
                else:
                    validation_results.append(
                        f"✗ enableCompanies: {enable_companies} (invalid - must be boolean)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - enableCompanies: {enable_companies} (must be boolean)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid enableCompanies parameter '{enable_companies}'. Must be boolean.",
                            }
                        ),
                        400,
                    )

        elif task_type == "organization_linking":
            # Organization Linking parameter validation
            # Validate batchSize parameter
            if "batchSize" in parameters:
                batch_size = parameters.get("batchSize")
                if isinstance(batch_size, int) and (1 <= batch_size <= 1000):
                    validated_parameters["batchSize"] = batch_size
                    validation_results.append(f"✓ batchSize: {batch_size} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - batchSize: {batch_size}"
                    )
                else:
                    validation_results.append(
                        f"✗ batchSize: {batch_size} (invalid - must be integer 1-1000)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - batchSize: {batch_size} (must be integer between 1-1000)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid batchSize parameter '{batch_size}'. Must be integer between 1-1000.",
                            }
                        ),
                        400,
                    )

            # Validate maxBatches parameter (optional)
            if "maxBatches" in parameters:
                max_batches = parameters.get("maxBatches")
                if isinstance(max_batches, int) and max_batches > 0:
                    validated_parameters["maxBatches"] = max_batches
                    validation_results.append(f"✓ maxBatches: {max_batches} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - maxBatches: {max_batches}"
                    )
                else:
                    validation_results.append(
                        f"✗ maxBatches: {max_batches} (invalid - must be positive integer)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - maxBatches: {max_batches} (must be positive integer)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid maxBatches parameter '{max_batches}'. Must be positive integer.",
                            }
                        ),
                        400,
                    )

            # Validate confidenceThreshold parameter
            if "confidenceThreshold" in parameters:
                confidence_threshold = parameters.get("confidenceThreshold")
                if isinstance(confidence_threshold, (int, float)) and (
                    0.0 <= confidence_threshold <= 1.0
                ):
                    validated_parameters["confidenceThreshold"] = float(
                        confidence_threshold
                    )
                    validation_results.append(
                        f"✓ confidenceThreshold: {confidence_threshold} (valid)"
                    )
                    logger.info(
                        f"Parameter validation SUCCESS - confidenceThreshold: {confidence_threshold}"
                    )
                else:
                    validation_results.append(
                        f"✗ confidenceThreshold: {confidence_threshold} (invalid - must be number 0.0-1.0)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - confidenceThreshold: {confidence_threshold} (must be number between 0.0-1.0)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid confidenceThreshold parameter '{confidence_threshold}'. Must be number between 0.0-1.0.",
                            }
                        ),
                        400,
                    )

            # Validate enableRorLookup parameter
            if "enableRorLookup" in parameters:
                enable_ror_lookup = parameters.get("enableRorLookup")
                if isinstance(enable_ror_lookup, bool):
                    validated_parameters["enableRorLookup"] = enable_ror_lookup
                    validation_results.append(
                        f"✓ enableRorLookup: {enable_ror_lookup} (valid)"
                    )
                    logger.info(
                        f"Parameter validation SUCCESS - enableRorLookup: {enable_ror_lookup}"
                    )
                else:
                    validation_results.append(
                        f"✗ enableRorLookup: {enable_ror_lookup} (invalid - must be boolean)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - enableRorLookup: {enable_ror_lookup} (must be boolean)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid enableRorLookup parameter '{enable_ror_lookup}'. Must be boolean.",
                            }
                        ),
                        400,
                    )

            # Validate maxAffiliations parameter (optional)
            if "maxAffiliations" in parameters:
                max_affiliations = parameters.get("maxAffiliations")
                if isinstance(max_affiliations, int) and max_affiliations > 0:
                    validated_parameters["maxAffiliations"] = max_affiliations
                    validation_results.append(
                        f"✓ maxAffiliations: {max_affiliations} (valid)"
                    )
                    logger.info(
                        f"Parameter validation SUCCESS - maxAffiliations: {max_affiliations}"
                    )
                else:
                    validation_results.append(
                        f"✗ maxAffiliations: {max_affiliations} (invalid - must be positive integer)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - maxAffiliations: {max_affiliations} (must be positive integer)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid maxAffiliations parameter '{max_affiliations}'. Must be positive integer.",
                            }
                        ),
                        400,
                    )

        elif task_type == "connection_detection":
            # Connection Detection parameter validation
            # Validate batchSize parameter
            if "batchSize" in parameters:
                batch_size = parameters.get("batchSize")
                if isinstance(batch_size, int) and (1 <= batch_size <= 1000):
                    validated_parameters["batchSize"] = batch_size
                    validation_results.append(f"✓ batchSize: {batch_size} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - batchSize: {batch_size}"
                    )
                else:
                    validation_results.append(
                        f"✗ batchSize: {batch_size} (invalid - must be integer 1-1000)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - batchSize: {batch_size} (must be integer between 1-1000)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid batchSize parameter '{batch_size}'. Must be integer between 1-1000.",
                            }
                        ),
                        400,
                    )

            # Validate maxBatches parameter (optional)
            if "maxBatches" in parameters:
                max_batches = parameters.get("maxBatches")
                if isinstance(max_batches, int) and max_batches > 0:
                    validated_parameters["maxBatches"] = max_batches
                    validation_results.append(f"✓ maxBatches: {max_batches} (valid)")
                    logger.info(
                        f"Parameter validation SUCCESS - maxBatches: {max_batches}"
                    )
                else:
                    validation_results.append(
                        f"✗ maxBatches: {max_batches} (invalid - must be positive integer)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - maxBatches: {max_batches} (must be positive integer)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid maxBatches parameter '{max_batches}'. Must be positive integer.",
                            }
                        ),
                        400,
                    )

            # Validate confidenceThreshold parameter
            if "confidenceThreshold" in parameters:
                confidence_threshold = parameters.get("confidenceThreshold")
                if isinstance(confidence_threshold, (int, float)) and (
                    0.0 <= confidence_threshold <= 1.0
                ):
                    validated_parameters["confidenceThreshold"] = float(
                        confidence_threshold
                    )
                    validation_results.append(
                        f"✓ confidenceThreshold: {confidence_threshold} (valid)"
                    )
                    logger.info(
                        f"Parameter validation SUCCESS - confidenceThreshold: {confidence_threshold}"
                    )
                else:
                    validation_results.append(
                        f"✗ confidenceThreshold: {confidence_threshold} (invalid - must be number 0.0-1.0)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - confidenceThreshold: {confidence_threshold} (must be number between 0.0-1.0)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid confidenceThreshold parameter '{confidence_threshold}'. Must be number between 0.0-1.0.",
                            }
                        ),
                        400,
                    )

            # Validate connectionTypes parameter
            if "connectionTypes" in parameters:
                connection_types = parameters.get("connectionTypes")
                if isinstance(connection_types, list) and all(
                    isinstance(ct, str) for ct in connection_types
                ):
                    validated_parameters["connectionTypes"] = connection_types
                    validation_results.append(
                        f"✓ connectionTypes: {connection_types} (valid)"
                    )
                    logger.info(
                        f"Parameter validation SUCCESS - connectionTypes: {connection_types}"
                    )
                else:
                    validation_results.append(
                        f"✗ connectionTypes: {connection_types} (invalid - must be array of strings)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - connectionTypes: {connection_types} (must be array of strings)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid connectionTypes parameter '{connection_types}'. Must be array of strings.",
                            }
                        ),
                        400,
                    )

            # Validate maxPersonnel parameter (optional)
            if "maxPersonnel" in parameters:
                max_personnel = parameters.get("maxPersonnel")
                if isinstance(max_personnel, int) and max_personnel > 0:
                    validated_parameters["maxPersonnel"] = max_personnel
                    validation_results.append(
                        f"✓ maxPersonnel: {max_personnel} (valid)"
                    )
                    logger.info(
                        f"Parameter validation SUCCESS - maxPersonnel: {max_personnel}"
                    )
                else:
                    validation_results.append(
                        f"✗ maxPersonnel: {max_personnel} (invalid - must be positive integer)"
                    )
                    logger.error(
                        f"Parameter validation FAILED - maxPersonnel: {max_personnel} (must be positive integer)"
                    )
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Invalid maxPersonnel parameter '{max_personnel}'. Must be positive integer.",
                            }
                        ),
                        400,
                    )

        logger.info(
            f"Parameter validation summary: {len(validation_results)} parameters processed"
        )
        for result in validation_results:
            logger.info(f"  {result}")
    else:
        logger.info(f"=== PARAMETER VALIDATION ===")
        logger.info(f"No parameters provided - will use default configuration values")

    # Create task with parameters information
    task = {
        "task_id": task_id,
        "task_type": task_type,
        "parameters": validated_parameters if validated_parameters else parameters,
        "status": "running",
        "progress": 0,
        "current_step": "Initializing",
        "result": None,
        "error": None,
        "created_at": datetime.utcnow().isoformat(),
        "completed_at": None,
        "last_updated": datetime.utcnow().isoformat(),
    }

    with task_lock:
        active_tasks[task_id] = task

    # Enhanced logging for task startup
    logger.info(f"=== TASK CREATION COMPLETE ===")
    final_parameters = validated_parameters if validated_parameters else parameters
    if final_parameters:
        logger.info(f"Final parameters being passed to scraper: {final_parameters}")
        param_summary = []
        for key, value in final_parameters.items():
            param_summary.append(f"{key}={value}")
        logger.info(f"Parameter summary: {', '.join(param_summary)}")
    else:
        logger.info(
            f"No parameters provided - scraper will use default configuration values"
        )

    # Start the scraper in a separate thread with parameters
    if task_type == "pubmed":
        thread = threading.Thread(
            target=run_pubmed_scraper, args=(task_id, final_parameters)
        )
        thread.daemon = True
        thread.start()

        logger.info(f"=== PUBMED SCRAPER THREAD STARTED ===")
        logger.info(f"Task ID: {task_id}")
        logger.info(f"Thread started successfully for PubMed scraping")
        if final_parameters:
            logger.info(
                f"Scraper will be initialized with parameters: {final_parameters}"
            )
        else:
            logger.info(f"Scraper will be initialized with default configuration")

    elif task_type == "arxiv":
        thread = threading.Thread(
            target=run_arxiv_scraper, args=(task_id, final_parameters)
        )
        thread.daemon = True
        thread.start()

        logger.info(f"=== ARXIV SCRAPER THREAD STARTED ===")
        logger.info(f"Task ID: {task_id}")
        logger.info(f"Thread started successfully for ArXiv scraping")
        if final_parameters:
            logger.info(
                f"Scraper will be initialized with parameters: {final_parameters}"
            )
        else:
            logger.info(f"Scraper will be initialized with default configuration")

    elif task_type == "author_publications":
        thread = threading.Thread(
            target=run_author_publications_scraper, args=(task_id, final_parameters)
        )
        thread.daemon = True
        thread.start()

        logger.info(f"=== AUTHOR PUBLICATIONS SCRAPER THREAD STARTED ===")
        logger.info(f"Task ID: {task_id}")
        logger.info(f"Thread started successfully for Author Publications scraping")
        if final_parameters:
            logger.info(
                f"Scraper will be initialized with parameters: {final_parameters}"
            )
        else:
            logger.info(f"Scraper will be initialized with default configuration")

    elif task_type == "proxycurl_enrichment":
        thread = threading.Thread(
            target=run_proxycurl_enrichment, args=(task_id, final_parameters)
        )
        thread.daemon = True
        thread.start()

        logger.info(f"=== PROXYCURL ENRICHMENT THREAD STARTED ===")
        logger.info(f"Task ID: {task_id}")
        logger.info(f"Thread started successfully for ProxyCurl enrichment")
        if final_parameters:
            logger.info(
                f"Enrichment service will be initialized with parameters: {final_parameters}"
            )
        else:
            logger.info(
                f"Enrichment service will be initialized with default configuration"
            )

    elif task_type == "organization_linking":
        thread = threading.Thread(
            target=run_organization_linking, args=(task_id, final_parameters)
        )
        thread.daemon = True
        thread.start()

        logger.info(f"=== ORGANIZATION LINKING THREAD STARTED ===")
        logger.info(f"Task ID: {task_id}")
        logger.info(f"Thread started successfully for Organization Linking")
        if final_parameters:
            logger.info(
                f"Organization Linking service will be initialized with parameters: {final_parameters}"
            )
        else:
            logger.info(
                f"Organization Linking service will be initialized with default configuration"
            )

    elif task_type == "connection_detection":
        thread = threading.Thread(
            target=run_connection_detection, args=(task_id, final_parameters)
        )
        thread.daemon = True
        thread.start()

        logger.info(f"=== CONNECTION DETECTION THREAD STARTED ===")
        logger.info(f"Task ID: {task_id}")
        logger.info(f"Thread started successfully for Connection Detection")
        if final_parameters:
            logger.info(
                f"Connection Detection service will be initialized with parameters: {final_parameters}"
            )
        else:
            logger.info(
                f"Connection Detection service will be initialized with default configuration"
            )

    return jsonify({"task_id": task_id, "status": "running"}), 202


@tasks_bp.route("/<task_id>/status", methods=["GET"])
def get_task_status(task_id):
    """Get the status of a task."""
    with task_lock:
        task = active_tasks.get(task_id)

    if not task:
        return jsonify({"success": False, "error": "Task not found"}), 404

    return jsonify(task)


@tasks_bp.route("/<task_id>/cancel", methods=["POST"])
def cancel_task(task_id):
    """Cancel a task."""
    with task_lock:
        task = active_tasks.get(task_id)

    if not task:
        return jsonify({"success": False, "error": "Task not found"}), 404

    if task["status"] == "running":
        with task_lock:
            task["status"] = "cancelled"
            task["error"] = "Task was cancelled by user."
            task["completed_at"] = datetime.utcnow().isoformat()

        logger.info(f"Cancelled {task['task_type']} scraping session: {task_id}")

    return jsonify({"success": True, "message": "Task cancellation requested."})


@tasks_bp.route("", methods=["GET"])
def get_all_tasks():
    """Get all tasks."""
    with task_lock:
        return jsonify(list(active_tasks.values()))
