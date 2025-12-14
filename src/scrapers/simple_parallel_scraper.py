"""
Simple parallel scraper for executing multiple scrapers concurrently.

This module provides functionality to run the PubMed, ArXiv, and Europe PMC scrapers
in parallel to improve performance and reduce overall execution time.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List

from scrapers.arxiv_scraper import ArxivScraper
from scrapers.pubmed_scraper import PubMedScraper
from scrapers.europe_pmc_scraper import EuropePMCScraper
from scrapers.scraper_base import ScraperBase
from shared.user_friendly_output import ProgressTracker

logger = logging.getLogger(__name__)


class SimpleParallelScraper(ScraperBase):
    """
    Orchestrates parallel execution of multiple scrapers.

    This class enables concurrent execution of the PubMed, ArXiv, and Europe PMC
    scrapers to improve performance when collecting data from multiple sources.
    """

    def __init__(self, runtime_params: Dict[str, Any] = None):
        """
        Initializes the SimpleParallelScraper.

        Args:
            runtime_params: Optional dictionary of runtime parameters.
        """
        super().__init__(
            scraper_name="SimpleParallelScraper",
            config_section="simple_parallel",
        )

        # Apply runtime parameters if provided
        if runtime_params:
            self.config = self.validate_and_apply_runtime_params(runtime_params)

        # Setup configuration
        self._setup_config()

        # Log final configuration
        self._log_configuration_summary()

    def fetch_articles_by_query(
        self, query: str, max_results: int
    ) -> List[Dict[str, Any]]:
        """
        Fetches articles from multiple sources in parallel.

        This implements the abstract method from ScraperBase by delegating
        to the parallel fetching functionality.

        Args:
            query: Search query for all sources
            max_results: Maximum number of results per source

        Returns:
            List of articles from all sources combined
        """
        result = self.fetch_articles_parallel(query, max_results)
        return result.get("articles", [])

    def _setup_config(self):
        """Loads the specific configuration for the parallel scraper."""
        self.max_articles_per_source = self.config.get("max_articles_per_source", 10)
        self.enable_pubmed = self.config.get("enable_pubmed", True)
        self.enable_arxiv = self.config.get("enable_arxiv", True)
        self.enable_europe_pmc = self.config.get("enable_europe_pmc", True)
        self.max_workers = self.config.get("max_workers", 3)

    def _validate_runtime_parameters(
        self, runtime_params: Dict[str, Any], config: Dict[str, Any]
    ) -> List[str]:
        """
        Validates runtime parameters specific to the SimpleParallelScraper.

        Args:
            runtime_params: The dictionary of runtime parameters to validate.
            config: The scraper's configuration dictionary, which will be updated.

        Returns:
            A list of strings summarizing the validation results for logging.
        """
        results = []

        # Validate maxArticlesPerSource parameter
        if "maxArticlesPerSource" in runtime_params:
            max_articles = runtime_params["maxArticlesPerSource"]
            if isinstance(max_articles, int) and 1 <= max_articles <= 1000:
                config["max_articles_per_source"] = max_articles
                results.append(
                    f"✓ maxArticlesPerSource: {max_articles} (valid, applied)"
                )
            else:
                results.append(
                    f"✗ maxArticlesPerSource: {max_articles} (invalid - must be integer 1-1000)"
                )

        # Validate enablePubmed parameter
        if "enablePubmed" in runtime_params:
            enable_pubmed = runtime_params["enablePubmed"]
            if isinstance(enable_pubmed, bool):
                config["enable_pubmed"] = enable_pubmed
                results.append(f"✓ enablePubmed: {enable_pubmed} (valid, applied)")
            else:
                results.append(
                    f"✗ enablePubmed: {enable_pubmed} (invalid - must be boolean)"
                )

        # Validate enableArxiv parameter
        if "enableArxiv" in runtime_params:
            enable_arxiv = runtime_params["enableArxiv"]
            if isinstance(enable_arxiv, bool):
                config["enable_arxiv"] = enable_arxiv
                results.append(f"✓ enableArxiv: {enable_arxiv} (valid, applied)")
            else:
                results.append(
                    f"✗ enableArxiv: {enable_arxiv} (invalid - must be boolean)"
                )

        # Validate enableEuropePMC parameter
        if "enableEuropePMC" in runtime_params:
            enable_europe_pmc = runtime_params["enableEuropePMC"]
            if isinstance(enable_europe_pmc, bool):
                config["enable_europe_pmc"] = enable_europe_pmc
                results.append(
                    f"✓ enableEuropePMC: {enable_europe_pmc} (valid, applied)"
                )
            else:
                results.append(
                    f"✗ enableEuropePMC: {enable_europe_pmc} (invalid - must be boolean)"
                )

        # Validate maxWorkers parameter
        if "maxWorkers" in runtime_params:
            max_workers = runtime_params["maxWorkers"]
            if isinstance(max_workers, int) and 1 <= max_workers <= 10:
                config["max_workers"] = max_workers
                results.append(f"✓ maxWorkers: {max_workers} (valid, applied)")
            else:
                results.append(
                    f"✗ maxWorkers: {max_workers} (invalid - must be integer 1-10)"
                )

        return results

    def _log_configuration_summary(self):
        """Logs a summary of the scraper's final configuration after initialization."""
        self.logger.info("=== SIMPLE PARALLEL SCRAPER READY ===")
        self.logger.info(
            f"Configuration: maxArticlesPerSource={self.max_articles_per_source}, "
            f"enablePubmed={self.enable_pubmed}, enableArxiv={self.enable_arxiv}, "
            f"enableEuropePMC={self.enable_europe_pmc}, maxWorkers={self.max_workers}"
        )

    # --- Runtime param helpers for CLI glue/tests ---
    def validate_and_apply_runtime_params(self, runtime_params: Dict[str, Any]):
        """Apply runtime parameters to the current config using local validators."""
        base_cfg = dict(getattr(self, "config", {}))
        messages = self._validate_runtime_parameters(runtime_params, base_cfg)
        # Update instance config and derived attributes
        self.config = base_cfg
        self._setup_config()
        for _ in messages:
            # Intentionally no-op; messages are for interactive logs if needed
            pass
        return base_cfg

    def _run_pubmed_scraper_sync(self, query: str, max_results: int) -> tuple:
        """
        Runs PubMed scraper synchronously.

        Args:
            query: Search query for PubMed
            max_results: Maximum number of results to fetch

        Returns:
            Tuple of (articles, stats)
        """
        try:
            pubmed_scraper = PubMedScraper()
            # Share database collections
            pubmed_scraper.articles_collection = self.articles_collection
            pubmed_scraper.authors_collection = self.authors_collection
            pubmed_scraper.api_data_collection = self.api_data_collection

            # Use the new "fetch until full" logic
            result = pubmed_scraper.fetch_and_store_publications_until_full()
            articles = pubmed_scraper.fetch_articles_by_query(query, max_results)
            stats = {"articles_fetched": len(articles), "result": result}

            return (articles, stats)
        except Exception as e:
            logger.error(f"Error in PubMed scraper: {e}")
            return ([], {"error": str(e)})

    def _run_arxiv_scraper_sync(self, query: str, max_results: int) -> tuple:
        """
        Runs ArXiv scraper synchronously.

        Args:
            query: Search query for ArXiv
            max_results: Maximum number of results to fetch

        Returns:
            Tuple of (articles, stats)
        """
        try:
            arxiv_scraper = ArxivScraper()
            # Share database collections
            arxiv_scraper.articles_collection = self.articles_collection
            arxiv_scraper.authors_collection = self.authors_collection
            arxiv_scraper.api_data_collection = self.api_data_collection

            # Use the new "fetch until full" logic
            result = arxiv_scraper.fetch_and_store_publications_until_full()
            articles = arxiv_scraper.fetch_articles_by_query(query, max_results)
            stats = {"articles_fetched": len(articles), "result": result}

            return (articles, stats)
        except Exception as e:
            logger.error(f"Error in ArXiv scraper: {e}")
            return ([], {"error": str(e)})

    def _run_europe_pmc_scraper_sync(self, query: str, max_results: int) -> tuple:
        """
        Runs Europe PMC scraper synchronously.

        Args:
            query: Search query for Europe PMC
            max_results: Maximum number of results to fetch

        Returns:
            Tuple of (articles, stats)
        """
        try:
            europe_pmc_scraper = EuropePMCScraper()
            # Share database collections
            europe_pmc_scraper.articles_collection = self.articles_collection
            europe_pmc_scraper.authors_collection = self.authors_collection
            europe_pmc_scraper.api_data_collection = self.api_data_collection

            # Use the new "fetch until full" logic
            result = europe_pmc_scraper.fetch_and_store_publications_until_full()
            articles = europe_pmc_scraper.fetch_articles_by_query(query, max_results)
            stats = {"articles_fetched": len(articles), "result": result}

            return (articles, stats)
        except Exception as e:
            logger.error(f"Error in Europe PMC scraper: {e}")
            return ([], {"error": str(e)})

    def fetch_articles_parallel(self, query: str, max_results: int) -> Dict[str, Any]:
        """
        Fetches articles from multiple sources in parallel.

        Args:
            query: Search query to use for all scrapers
            max_results: Maximum number of results to fetch from each source

        Returns:
            Dictionary containing results from all scrapers
        """
        start_time = time.time()

        # Prepare tasks for execution
        tasks = []

        # Create tasks for enabled scrapers
        if self.enable_pubmed:
            tasks.append(
                ("pubmed", lambda: self._run_pubmed_scraper_sync(query, max_results))
            )

        if self.enable_arxiv:
            tasks.append(
                ("arxiv", lambda: self._run_arxiv_scraper_sync(query, max_results))
            )

        if self.enable_europe_pmc:
            tasks.append(
                (
                    "europe_pmc",
                    lambda: self._run_europe_pmc_scraper_sync(query, max_results),
                )
            )

        if not tasks:
            logger.warning("No scrapers enabled for parallel execution")
            return {"error": "No scrapers enabled"}

        # Create progress tracker for cleaner output
        progress_tracker = ProgressTracker(len(tasks), "Executing Scrapers")

        # Execute all tasks in parallel using ThreadPoolExecutor
        logger.info(f"Starting parallel execution of {len(tasks)} scrapers")
        all_articles = []
        stats = {}

        with ThreadPoolExecutor(
            max_workers=min(len(tasks), self.max_workers)
        ) as executor:
            # Submit all tasks
            future_to_task = {executor.submit(task[1]): task[0] for task in tasks}

            # Process completed tasks
            for future in as_completed(future_to_task):
                source_name = future_to_task[future]
                try:
                    articles, source_stats = future.result()

                    # Add articles to the combined list
                    all_articles.extend(articles)

                    # Collect stats
                    stats[source_name] = source_stats

                    # Update progress
                    progress_tracker.update(None, f"Completed {source_name}")
                except Exception as e:
                    logger.error(f"Error in {source_name} scraper: {e}")
                    stats[source_name] = {"error": str(e)}

        total_duration = int((time.time() - start_time) * 1000)
        progress_tracker.finish()
        logger.info(f"Parallel execution completed in {total_duration}ms")

        return {"articles": all_articles, "stats": stats, "duration_ms": total_duration}

    def fetch_and_store_data(
        self, query: str = "machine learning", max_results: int = 10
    ) -> Dict[str, Any]:
        """
        Fetches and stores articles from multiple sources in parallel.

        This method orchestrates the parallel execution of multiple scrapers and
        stores the results in the database.

        Args:
            query: Search query to use for all scrapers
            max_results: Maximum number of results to fetch from each source

        Returns:
            Dictionary containing statistics about the completed scraping session.
        """
        logger.info("=== Starting Parallel Data Fetch and Store ===")

        # Run the parallel scraping
        results = self.fetch_articles_parallel(query, max_results)

        if "error" in results:
            logger.error(f"Parallel scraping failed: {results['error']}")
            return {"error": results["error"]}

        # Store articles in the database
        articles_stored = 0
        articles_processed = len(results["articles"])

        # Process and store each article
        for article in results["articles"]:
            try:
                # Store/update article with a minimal upsert to satisfy tests
                import datetime
                from datetime import timezone

                current_time = datetime.datetime.now(timezone.utc).isoformat()

                self.articles_collection.update_one(
                    {"_id": article["_id"]},
                    {
                        "$set": article,
                        "$setOnInsert": {
                            "retrieved_at": current_time,
                            "_updates": [],
                        },
                    },
                    upsert=True,
                )

                articles_stored += 1

                # Update processing record
                self.update_record(
                    record_id=article["_id"],
                    status="success",
                    description="Fetched and stored publication data from parallel sources",
                )

            except Exception as e:
                logger.error(f"Error storing article {article.get('_id')}: {e}")

        # Log completion
        logger.info(
            f"Parallel scraping completed: {articles_processed} articles processed, {articles_stored} stored"
        )

        return {
            "articles_processed": articles_processed,
            "articles_stored": articles_stored,
            "stats": results["stats"],
            "duration_ms": results["duration_ms"],
        }

    def fetch_and_store_publications(self) -> Dict[str, Any]:
        """
        Main entry point for the parallel scraper.

        This method orchestrates the parallel execution of multiple scrapers.
        It's designed to be called from the CLI or other orchestration systems.

        Returns:
            Dictionary containing statistics about the completed scraping session.
        """
        logger.info("=== Starting Simple Parallel Scraper Execution ===")

        # For now, we'll just return a message indicating that parallel execution
        # is available but not yet fully implemented in the main flow
        return {
            "message": "Simple parallel scraper initialized. Use fetch_articles_parallel() for actual parallel execution.",
            "enable_pubmed": self.enable_pubmed,
            "enable_arxiv": self.enable_arxiv,
            "enable_europe_pmc": self.enable_europe_pmc,
        }

    def scrape_entry(self, entry: Dict[str, Any]) -> bool:
        """
        Processes a single existing entry from the database.

        This method is not implemented for the `SimpleParallelScraper`.

        Args:
            entry: A document entry from the database.

        Returns:
            Always returns False as this functionality is not supported.
        """
        self.logger.debug(
            f"scrape_entry called for {entry.get('_id')} but not implemented for Simple Parallel scraper"
        )
        return False
