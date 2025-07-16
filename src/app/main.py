#!/usr/bin/env python3
"""
Unified CLI for Research Pipeline Control System

This module provides a single command-line interface for all application operations,
replacing the old separate startup scripts (`run_all_scrapers.py`, `start_api.py`)
with a modern, unified CLI built using Typer. This consolidation simplifies project
management, execution, and deployment by providing a central point of control.

Usage:
    python -m src.app.main [command] [options]

Examples:
    python -m src.app.main run-pipeline --component researcher_discovery
    python -m src.app.main run-api --port 8000 --debug

Commands:
    run-pipeline    Run data collection and processing pipelines
    run-api         Start the Flask REST API server
"""

import logging
import os
import sys
from typing import Any, Dict, List, Optional

try:
    import typer
except ImportError:
    print("❌ Typer is required for the CLI. Install it with: pip install typer")
    sys.exit(1)

# Add the src directory to the Python path for imports
# This ensures that modules within 'src' can be imported directly,
# supporting the new consolidated application structure.
project_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.join(project_root, "src"))

from src.shared.logging_setup import setup_logging

# Initialize Typer app
app = typer.Typer(
    name="research-pipeline",
    help="Research Pipeline Control System - Unified CLI",
    add_completion=False,  # Disable shell completion generation by default
)

# Setup logging for the main CLI application
setup_logging(level=logging.INFO)
logger = logging.getLogger(__name__)


@app.command("run-pipeline")
def run_pipeline(
    component: Optional[str] = typer.Option(
        "all",
        "--component",
        "-c",
        help="Specify which pipeline component to run. 'all' runs a predefined sequence. "
        "Available components: arxiv, pubmed, author_publications, author_emails, "
        "researcher_discovery, researcher_extraction, article_evaluation, "
        "data_migration, proxycurl_enrichment.",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Enable verbose (DEBUG level) logging for detailed output.",
    ),
    param: Optional[List[str]] = typer.Option(
        None,
        "--param",
        help="Component-specific parameter in 'key=value' format. Can be used multiple times. "
        "Example: --param max_results=100 --param max_age_months=6",
    ),
):
    """
    Executes various data collection, processing, and enrichment pipelines.

    This command serves as the central orchestrator for all data-related operations,
    replacing the previous `run_all_scrapers.py` script. It allows granular control
    over which pipeline components are executed, facilitating testing and modular
    operation of the research data flow.
    """
    if verbose:
        setup_logging(level=logging.DEBUG)
        logger.debug("Verbose logging enabled for pipeline execution.")

    # Parse component-specific parameters
    params_dict = {}
    if param:
        for p in param:
            if "=" in p:
                key, value = p.split("=", 1)
                params_dict[key.strip()] = value.strip()
            else:
                logger.warning(
                    f"Skipping malformed parameter: '{p}' (expected format: key=value)"
                )

    logger.info("=== Research Pipeline Runner ===")
    logger.info(f"Attempting to run component: {component}")
    if params_dict:
        logger.info(f"With runtime parameters: {params_dict}")

    # Dynamically import pipeline and service functions to avoid circular dependencies
    # and only load necessary modules based on the requested component.
    try:
        from src.pipelines.researcher_data_extraction.process_01_discovery import (
            main as discovery_main,
        )
        from src.pipelines.researcher_data_extraction.process_02_extraction_and_storage import (
            main as extraction_main,
        )
        from src.scrapers.arxiv_scraper import ArxivScraper
        from src.scrapers.author_publications_scraper import AuthorPublicationsScraper
        from src.scrapers.pubmed_scraper import PubMedScraper
        from src.services.article_evaluation.article_evaluator import (
            process_articles_from_mongodb_for_evaluation,
        )
        from src.services.proxycurl_enrichment import ProxyCurlEnrichmentService
        from src.shared.config import config
        from src.shared.mongo_handler import (
            backup_existing_collections,
            create_new_collections_with_indexes,
            migrate_extracted_personnel_to_leads,
            migrate_scientific_articles_to_research_articles,
            migrate_scientific_authors_to_leads,
            validate_migration_integrity,
        )
        from src.utils.extract_author_emails import extract_emails_from_affiliations
    except ImportError as e:
        logger.critical(
            f"Failed to import one or more required modules for pipeline execution: {e}"
        )
        logger.critical(
            "Please ensure all dependencies are installed and the 'src' directory is correctly configured in PYTHONPATH."
        )
        raise typer.Exit(1)

    # Log the active configuration system, emphasizing the shift to a consolidated approach.
    logger.info("Using consolidated configuration system for pipeline operations.")
    logger.info(f"MongoDB URI: {config.env.mongo_uri}")
    logger.info(f"Database: {config.app.database.name}")

    # Map component names to their respective execution functions.
    # This dictionary centralizes the dispatch logic for pipeline components.
    components = {
        "arxiv": _run_arxiv_scraper,
        "pubmed": _run_pubmed_scraper,
        "author_publications": _run_author_publications_scraper,
        "author_emails": _run_author_email_extraction,
        "researcher_discovery": _run_researcher_discovery,
        "researcher_extraction": _run_researcher_extraction,
        "article_evaluation": _run_article_evaluation,
        "data_migration": _run_data_migration,
        "proxycurl_enrichment": _run_proxycurl_enrichment,
    }

    valid_components = list(components.keys()) + ["all"]

    if component not in valid_components:
        logger.error(f"Invalid component specified: '{component}'.")
        logger.info(f"Valid components are: {', '.join(valid_components)}")
        raise typer.Exit(1)

    # Execute the specified component or all components in a predefined order.
    if component == "all":
        logger.info("### Running All Configured Pipeline Components ###")
        results = {}

        # Execute core data scrapers (ArXiv, PubMed, Author Publications)
        # These are foundational data collection steps.
        logger.info("### Executing Core Data Scrapers ###")
        results["arxiv"] = _run_arxiv_scraper(params=params_dict)
        results["pubmed"] = _run_pubmed_scraper(params=params_dict)
        results["author_publications"] = _run_author_publications_scraper(
            params=params_dict
        )
        results["author_emails"] = _run_author_email_extraction(params=params_dict)

        # Execute new researcher data extraction pipelines
        # These represent the refined and modularized data processing stages.
        logger.info("### Executing Researcher Data Extraction Pipelines ###")
        results["researcher_discovery"] = _run_researcher_discovery(params=params_dict)
        results["researcher_extraction"] = _run_researcher_extraction(
            params=params_dict
        )

        # Execute article evaluation service
        # This step leverages LLMs for content analysis.
        logger.info("### Executing Article Evaluation Service ###")
        results["article_evaluation"] = _run_article_evaluation(params=params_dict)

        # Execute data migration and enrichment services
        # These are critical for data quality, consolidation, and external data integration.
        logger.info("### Executing Data Migration and Enrichment Services ###")
        results["data_migration"] = _run_data_migration(params=params_dict)
        results["proxycurl_enrichment"] = _run_proxycurl_enrichment(params=params_dict)

        # Provide a summary of all executed components.
        logger.info("### Pipeline Execution Summary ###")
        total_success = 0
        for comp, success in results.items():
            status = "✓ SUCCESS" if success else "✗ FAILED"
            logger.info(f"  {comp}: {status}")
            if success:
                total_success += 1

        logger.info(
            f"Overall: {total_success}/{len(results)} components completed successfully."
        )

        if total_success < len(results):
            logger.error(
                "One or more pipeline components failed. Please review logs for details."
            )
            raise typer.Exit(1)
    else:
        # Execute a single, specified component.
        logger.info(f"### Running Selected Component: {component} ###")
        success = components[component](params=params_dict)
        status = "Successfully" if success else "Failed"
        logger.info(f"Component '{component}' completed: {status}")

        if not success:
            logger.error(
                f"Component '{component}' failed. Please review logs for details."
            )
            raise typer.Exit(1)

    logger.info("=== Pipeline Runner Finished ===")


@app.command("run-api")
def run_api(
    host: str = typer.Option(
        "0.0.0.0", "--host", help="The host IP address to bind the API server to."
    ),
    port: int = typer.Option(
        8000, "--port", help="The port number on which the API server will listen."
    ),
    debug: bool = typer.Option(
        False,
        "--debug",
        help="Enable Flask debug mode, which provides a debugger and reloader.",
    ),
):
    """
    Starts the Flask REST API server.

    This command launches the backend API for the research pipeline system,
    serving data and functionalities to a potential frontend (e.g., Next.js).
    It replaces the previous `start_api.py` script, centralizing API startup.
    """
    logger.info("=== Starting API Server ===")
    logger.info(f"Configured Host: {host}")
    logger.info(f"Configured Port: {port}")
    logger.info(f"Debug Mode: {'Enabled' if debug else 'Disabled'}")

    try:
        # Import the Flask API application instance from src.app.api.
        # This modular approach keeps the API logic separate from the CLI entrypoint.
        from src.app.api import app as api_app
        from src.shared.config import get_database_config

        db_config = get_database_config()
        logger.info(f"Connected to MongoDB Database: {db_config.name}")

        logger.info("🌐 Key API Endpoints:")
        logger.info(f"  Health Check: http://{host}:{port}/health")
        logger.info(f"  API Information: http://{host}:{port}/api")
        logger.info(f"  Authentication: http://{host}:{port}/api/v1/auth")
        logger.info(f"  Configuration Management: http://{host}:{port}/api/v1/config")
        logger.info(f"  Leads Data: http://{host}:{port}/api/v1/leads")
        logger.info(f"  Statistics: http://{host}:{port}/api/v1/stats")

        logger.info(f"Initiating Flask API server on {host}:{port}...")
        api_app.run(host=host, port=port, debug=debug, threaded=True)

    except ImportError as e:
        logger.critical(
            f"Failed to import API application. Ensure 'src/app/api.py' exists and is valid: {e}"
        )
        raise typer.Exit(1)
    except KeyboardInterrupt:
        logger.info("API server stopped gracefully by user (Ctrl+C).")
    except Exception as e:
        logger.critical(
            f"An unexpected error occurred while starting the API server: {e}",
            exc_info=True,
        )
        raise typer.Exit(1)


# Helper functions for pipeline components.
# These functions encapsulate the execution logic for each distinct pipeline step,
# promoting modularity and reusability within the unified CLI.
def _run_arxiv_scraper(params: Optional[Dict[str, Any]] = None) -> bool:
    """
    Executes the ArXiv scraper to fetch and store scientific publications.
    This component is responsible for integrating data from the ArXiv repository.

    Args:
        params: Optional dictionary of runtime parameters to override defaults.
    """
    logger.info("--- Initializing and Running Arxiv Scraper ---")
    if params:
        logger.info(f"With runtime parameters: {params}")
    try:
        from src.scrapers.arxiv_scraper import ArxivScraper

        arxiv_scraper = ArxivScraper(runtime_params=params)
        arxiv_scraper.fetch_and_store_publications()
        logger.info("--- Arxiv Scraper Finished Successfully ---")
        return True
    except Exception as e:
        logger.error(f"Error running Arxiv scraper: {e}", exc_info=True)
        return False


def _run_pubmed_scraper(params: Optional[Dict[str, Any]] = None) -> bool:
    """
    Executes the PubMed scraper to fetch and store biomedical publications.
    This component integrates data from the PubMed/NCBI database.

    Args:
        params: Optional dictionary of runtime parameters to override defaults.
    """
    logger.info("--- Initializing and Running PubMed Scraper ---")
    if params:
        logger.info(f"With runtime parameters: {params}")
    try:
        from src.scrapers.pubmed_scraper import PubMedScraper

        pubmed_scraper = PubMedScraper(runtime_params=params)
        pubmed_scraper.fetch_and_store_publications()
        logger.info("--- PubMed Scraper Finished Successfully ---")
        return True
    except Exception as e:
        logger.error(f"Error running PubMed scraper: {e}", exc_info=True)
        return False


def _run_author_publications_scraper(params: Optional[Dict[str, Any]] = None) -> bool:
    """
    Executes the Author Publications scraper to find and associate publications
    with existing authors in the database. This leverages both ArXiv and PubMed
    scrapers internally.

    Args:
        params: Optional dictionary of runtime parameters to override defaults.
    """
    logger.info("--- Initializing and Running Author Publications Scraper ---")
    if params:
        logger.info(f"With runtime parameters: {params}")
    try:
        from src.scrapers.author_publications_scraper import AuthorPublicationsScraper

        author_scraper = AuthorPublicationsScraper(runtime_params=params)
        author_scraper.fetch_and_store_publications()
        logger.info("--- Author Publications Scraper Finished Successfully ---")
        return True
    except Exception as e:
        logger.error(f"Error running Author Publications scraper: {e}", exc_info=True)
        return False


def _run_author_email_extraction(params: Optional[Dict[str, Any]] = None) -> bool:
    """
    Executes the utility for extracting author emails from affiliations.
    This is a data enrichment step to improve lead contact information.

    Args:
        params: Optional dictionary of runtime parameters (not used by this function).
    """
    logger.info("--- Running Author Email Extraction ---")
    if params:
        logger.info(
            f"Runtime parameters provided but not used by this component: {params}"
        )
    try:
        from src.utils.extract_author_emails import extract_emails_from_affiliations

        extract_emails_from_affiliations()
        logger.info("--- Author Email Extraction Finished Successfully ---")
        return True
    except Exception as e:
        logger.error(f"Error running author email extraction: {e}", exc_info=True)
        return False


def _run_researcher_discovery(params: Optional[Dict[str, Any]] = None) -> bool:
    """
    Executes the first phase of the researcher data extraction pipeline: discovery.
    This process identifies potential researchers from various sources.

    Args:
        params: Optional dictionary of runtime parameters. Supports:
            - force-all: Process all researchers regardless of status (boolean)
            - batch-size: Number of researchers per batch (integer, default: 10)
            - researcher-ids: Comma-separated ObjectIds of specific researchers (string)
            - status-filter: Override default status filtering (string)
    """
    logger.info("--- Running Researcher Discovery Pipeline ---")

    # Parse and validate parameters
    discovery_params = {}
    if params:
        logger.info(f"With runtime parameters: {params}")

        # Parse force-all parameter
        if "force-all" in params:
            force_all_str = str(params["force-all"]).lower()
            if force_all_str in ("true", "1", "yes"):
                discovery_params["force_all"] = True
                logger.info(
                    "Force-all mode enabled: will process all researchers regardless of status"
                )
            elif force_all_str in ("false", "0", "no"):
                discovery_params["force_all"] = False
            else:
                logger.error(
                    f"Invalid force-all value: {params['force-all']}. Must be true/false"
                )
                return False

        # Parse batch-size parameter
        if "batch-size" in params:
            try:
                batch_size = int(params["batch-size"])
                if batch_size <= 0:
                    logger.error(
                        f"Invalid batch-size: {batch_size}. Must be positive integer"
                    )
                    return False
                discovery_params["batch_size"] = batch_size
                logger.info(f"Custom batch size: {batch_size}")
            except ValueError:
                logger.error(
                    f"Invalid batch-size format: {params['batch-size']}. Must be integer"
                )
                return False

        # Parse researcher-ids parameter
        if "researcher-ids" in params:
            researcher_ids_str = str(params["researcher-ids"]).strip()
            if researcher_ids_str:
                # Split by comma and clean up whitespace
                researcher_ids = [
                    rid.strip() for rid in researcher_ids_str.split(",") if rid.strip()
                ]
                if researcher_ids:
                    discovery_params["researcher_ids"] = researcher_ids
                    logger.info(
                        f"Processing specific researchers: {len(researcher_ids)} IDs provided"
                    )
                else:
                    logger.error(
                        "researcher-ids parameter provided but no valid IDs found"
                    )
                    return False

        # Parse status-filter parameter
        if "status-filter" in params:
            status_filter = str(params["status-filter"]).strip()
            if status_filter:
                discovery_params["status_filter"] = status_filter
                logger.info(f"Custom status filter: {status_filter}")

    try:
        from src.pipelines.researcher_data_extraction.process_01_discovery import (
            main as discovery_main,
        )

        discovery_main(**discovery_params)
        logger.info("--- Researcher Discovery Pipeline Finished Successfully ---")
        return True
    except Exception as e:
        logger.error(f"Error running researcher discovery pipeline: {e}", exc_info=True)
        return False


def _run_researcher_extraction(params: Optional[Dict[str, Any]] = None) -> bool:
    """
    Executes the second phase of the researcher data extraction pipeline: extraction and storage.
    This process extracts detailed information for discovered researchers and stores it.

    Args:
        params: Optional dictionary of runtime parameters (not used by this function).
    """
    logger.info("--- Running Researcher Extraction Pipeline ---")
    if params:
        logger.info(
            f"Runtime parameters provided but not used by this component: {params}"
        )
    try:
        from src.pipelines.researcher_data_extraction.process_02_extraction_and_storage import (
            main as extraction_main,
        )

        extraction_main()
        logger.info("--- Researcher Extraction Pipeline Finished Successfully ---")
        return True
    except Exception as e:
        logger.error(
            f"Error running researcher extraction pipeline: {e}", exc_info=True
        )
        return False


def _run_article_evaluation(params: Optional[Dict[str, Any]] = None) -> bool:
    """
    Executes the article evaluation service, which uses an LLM to assess the relevance
    of scientific articles to a predefined topic. This helps in filtering and prioritizing
    research content.

    Args:
        params: Optional dictionary of runtime parameters. Supports 'topic' and 'limit'.
    """
    logger.info("--- Running Article Evaluation Service ---")
    if params:
        logger.info(f"With runtime parameters: {params}")
    try:
        from src.services.article_evaluation.article_evaluator import (
            process_articles_from_mongodb_for_evaluation,
        )

        # Use runtime parameters if provided, otherwise use defaults
        topic = (
            params.get("topic", "automated liquid handling")
            if params
            else "automated liquid handling"
        )
        limit = int(params.get("limit", 5)) if params and params.get("limit") else 5

        logger.info(f"Running article evaluation for topic: '{topic}' (limit: {limit})")
        process_articles_from_mongodb_for_evaluation(topic=topic, limit=limit)
        logger.info("--- Article Evaluation Service Finished Successfully ---")
        return True
    except Exception as e:
        logger.error(f"Error running article evaluation service: {e}", exc_info=True)
        return False


def _run_data_migration(params: Optional[Dict[str, Any]] = None) -> bool:
    """
    Executes the data migration process, transforming and consolidating data
    from older collection schemas into new, optimized collections (e.g., for ProxyCurl).
    This is a critical step for data consistency and future-proofing.

    Args:
        params: Optional dictionary of runtime parameters (not used by this function).
    """
    logger.info("--- Running Data Migration ---")
    if params:
        logger.info(
            f"Runtime parameters provided but not used by this component: {params}"
        )
    try:
        from datetime import datetime

        from src.shared.mongo_handler import (
            backup_existing_collections,
            create_new_collections_with_indexes,
            migrate_extracted_personnel_to_leads,
            migrate_scientific_articles_to_research_articles,
            migrate_scientific_authors_to_leads,
            validate_migration_integrity,
        )

        # Step 1: Create backup of existing collections before migration.
        # This is a safety measure to prevent data loss during schema changes.
        logger.info("Creating backup of existing collections...")
        backup_suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_result = backup_existing_collections(backup_suffix)
        logger.info(f"Backup completed: {backup_result}")

        # Step 2: Create new collections with optimized indexes.
        # This prepares the target schema for the migrated data.
        logger.info("Creating new collections with indexes...")
        create_result = create_new_collections_with_indexes()
        logger.info(f"Collection creation completed: {create_result}")

        # Step 3-5: Perform data migration from various source collections to the new 'leads' and 'articles' collections.
        # This involves transforming documents to fit the new, unified schema.
        logger.info("Migrating scientific authors to leads...")
        authors_stats = migrate_scientific_authors_to_leads()
        logger.info(f"Authors migration stats: {authors_stats}")

        logger.info("Migrating extracted personnel to leads...")
        personnel_stats = migrate_extracted_personnel_to_leads()
        logger.info(f"Personnel migration stats: {personnel_stats}")

        logger.info("Migrating scientific articles to research articles...")
        articles_stats = migrate_scientific_articles_to_research_articles()
        logger.info(f"Articles migration stats: {articles_stats}")

        # Step 6: Validate the integrity of the migration.
        # Ensures that data has been transferred correctly and consistently.
        logger.info("Validating migration integrity...")
        validation_result = validate_migration_integrity()
        logger.info(f"Migration validation: {validation_result}")

        # Summarize the migration results.
        total_migrated = (
            authors_stats.get("migrated", 0)
            + personnel_stats.get("migrated", 0)
            + articles_stats.get("migrated", 0)
        )

        logger.info("--- Data Migration Finished Successfully ---")
        logger.info(f"Total records migrated: {total_migrated}")
        logger.info(f"Backup created with suffix: {backup_suffix}")

        return True
    except Exception as e:
        logger.error(f"Error running data migration: {e}", exc_info=True)
        return False


def _run_proxycurl_enrichment(params: Optional[Dict[str, Any]] = None) -> bool:
    """
    Executes the ProxyCurl enrichment service to enhance lead and organization data
    with information from LinkedIn profiles. This adds valuable business intelligence
    to the collected data.

    Args:
        params: Optional dictionary of runtime parameters. Supports 'batch_size' and 'max_batches'.
    """
    logger.info("--- Running ProxyCurl Enrichment ---")
    if params:
        logger.info(f"With runtime parameters: {params}")
    try:
        from src.services.proxycurl_enrichment import ProxyCurlEnrichmentService

        # Initialize the enrichment service.
        enrichment_service = ProxyCurlEnrichmentService()

        # Use runtime parameters if provided, otherwise use defaults
        batch_size = (
            int(params.get("batch_size", 25))
            if params and params.get("batch_size")
            else 25
        )
        max_batches_param = params.get("max_batches") if params else None
        max_batches = int(max_batches_param) if max_batches_param is not None else None

        # Run full enrichment. Batch sizes and limits can be configured
        # to manage API usage and execution time.
        logger.info("Starting ProxyCurl enrichment process...")
        results = enrichment_service.run_full_enrichment(
            batch_size=batch_size, max_batches=max_batches
        )

        # Log detailed results for both leads and organizations.
        leads_stats = results["leads"]
        orgs_stats = results["organizations"]

        logger.info("--- ProxyCurl Enrichment Results ---")
        logger.info(
            f"Leads - Processed: {leads_stats['processed']}, Enriched: {leads_stats['enriched']}, "
            f"Failed: {leads_stats['failed']}, Skipped: {leads_stats['skipped']}"
        )
        logger.info(
            f"Organizations - Processed: {orgs_stats['processed']}, Enriched: {orgs_stats['enriched']}, "
            f"Failed: {orgs_stats['failed']}, Skipped: {orgs_stats['skipped']}"
        )

        total_enriched = leads_stats["enriched"] + orgs_stats["enriched"]
        total_processed = leads_stats["processed"] + orgs_stats["processed"]

        logger.info("--- ProxyCurl Enrichment Finished Successfully ---")
        logger.info(f"Total records enriched: {total_enriched}/{total_processed}")

        return True
    except Exception as e:
        logger.error(f"Error running ProxyCurl enrichment: {e}", exc_info=True)
        return False


def main():
    """
    Main entry point for the Research Pipeline Control System CLI application.
    This function initializes the Typer application and serves as the primary
    interface for executing all system operations.
    """
    app()


if __name__ == "__main__":
    # This block ensures that the `main()` function is called when the script is
    # executed directly, making it a runnable CLI application.
    main()
