"""
Memory-efficient scraper implementations for improved performance and scalability.

This module provides memory-efficient versions of the scraper classes that
reduce memory usage and improve performance for large-scale operations.
"""

import logging
import time
import uuid
from datetime import timezone
from typing import Any, Dict, List

from scrapers.scraper_base import ScraperBase
from shared.performance_monitor import timer
from shared.logging_setup import (
    set_correlation_id,
)

logger = logging.getLogger(__name__)


class MemoryEfficientScraperBase(ScraperBase):
    """
    Base class for memory-efficient scrapers.

    This class provides memory optimization techniques for large-scale scraping
    operations, including batch processing and memory monitoring.
    """

    def __init__(self, scraper_name: str, config_section: str = None):
        """
        Initializes the base components of the memory-efficient scraper.

        Args:
            scraper_name: The official name of the scraper.
            config_section: The section name in the configuration files.
        """
        super().__init__(scraper_name, config_section)

        # Memory monitoring
        self.batch_size = self.config.get("batch_size", 100)
        self.memory_threshold = self.config.get("memory_threshold_mb", 100)

        self.logger.info(f"{scraper_name} initialized with memory efficiency settings")

    def _process_in_batches(
        self, items: List[Any], process_func, batch_size: int = None
    ) -> List[Any]:
        """
        Process items in batches to reduce memory usage.

        Args:
            items: List of items to process
            process_func: Function to process each item
            batch_size: Size of each batch

        Returns:
            List of processed results
        """
        if batch_size is None:
            batch_size = self.batch_size

        results = []
        total_items = len(items)

        for i in range(0, total_items, batch_size):
            batch = items[i : i + batch_size]
            batch_results = []

            for item in batch:
                try:
                    result = process_func(item)
                    batch_results.append(result)
                except Exception as e:
                    self.logger.error(f"Error processing item {item}: {e}")
                    batch_results.append(None)

            results.extend(batch_results)

            # Log progress
            if total_items > batch_size:
                progress = min(i + batch_size, total_items)
                self.logger.debug(f"Processed {progress}/{total_items} items")

        return results

    def _monitor_memory_usage(self) -> None:
        """
        Monitor memory usage and log warnings if threshold is exceeded.
        """
        try:
            import psutil

            process = psutil.Process()
            memory_mb = process.memory_info().rss / 1024 / 1024

            if memory_mb > self.memory_threshold:
                self.logger.warning(
                    f"High memory usage detected: {memory_mb:.2f} MB "
                    f"(threshold: {self.memory_threshold} MB)"
                )
        except ImportError:
            # psutil not available, skip memory monitoring
            pass
        except Exception as e:
            self.logger.debug(f"Failed to monitor memory: {e}")


class MemoryEfficientArxivScraper(MemoryEfficientScraperBase):
    """
    Memory-efficient scraper for fetching and storing research articles from arXiv.
    """

    def __init__(self, runtime_params: Dict[str, Any] = None):
        """
        Initializes the MemoryEfficientArxivScraper.

        Args:
            runtime_params: Runtime parameters for the scraper.
        """
        super().__init__(
            scraper_name="MemoryEfficientArxivScraper", config_section="arxiv"
        )

        # Apply runtime parameters if provided
        if runtime_params:
            self.config = self.validate_and_apply_runtime_params(runtime_params)

        # Setup ArXiv-specific configuration
        self._setup_arxiv_config()

        # Log final configuration
        self._log_configuration_summary()

    def _setup_arxiv_config(self):
        """Setup ArXiv-specific configuration."""
        try:
            self.arxiv_query = self.config.get("query", "machine learning")
            self.max_articles = self.config.get("max_articles", 10)
            self.sort_by = self.config.get("sort_by", "SubmittedDate")
            self.sort_order = self.config.get("sort_order", "DESCENDING")
        except Exception as e:
            raise self.ScraperConfigError(
                f"Failed to setup ArXiv configuration: {e}", self.scraper_name
            )

    def _log_configuration_summary(self):
        """Log a summary of the scraper's final configuration."""
        self.logger.info("=== MEMORY-EFFICIENT ARXIV SCRAPER READY ===")
        self.logger.info(
            f"Configuration: maxArticles={self.max_articles}, query='{self.arxiv_query}'"
        )

    def _article_to_dict(self, arxiv_result) -> Dict[str, Any]:
        """
        Transforms an `arxiv.Result` object into a standardized dictionary format.

        This method is responsible for mapping the data from the `arxiv` library's
        result object to the schema used within this application's database. It ensures
        that all articles, regardless of their source, are stored in a consistent structure.
        """
        arxiv_id = arxiv_result.get_short_id()
        authors_list = [{"name": author.name} for author in arxiv_result.authors]

        return {
            "_id": f"arxiv_{arxiv_id}",
            "article_type": "arxiv",
            "arxiv_id": arxiv_id,
            "entry_id_url": arxiv_result.entry_id,
            "title": arxiv_result.title,
            "abstract": arxiv_result.summary,
            "authors": authors_list,
            "categories": arxiv_result.categories,
            "primary_category": arxiv_result.primary_category,
            "comment": arxiv_result.comment,
            "doi": arxiv_result.doi,
            "journal_ref": arxiv_result.journal_ref,
            "pdf_url": arxiv_result.pdf_url,
            "published_date": (
                arxiv_result.published.isoformat() if arxiv_result.published else None
            ),
            "updated_date": (
                arxiv_result.updated.isoformat() if arxiv_result.updated else None
            ),
            "links": [
                {"href": link.href, "title": link.title, "rel": link.rel}
                for link in arxiv_result.links
            ],
        }

    @timer
    def fetch_articles_by_query(
        self, query: str, max_results: int
    ) -> List[Dict[str, Any]]:
        """
        Fetches and parses a list of articles from arXiv based on a search query.

        This method orchestrates the search process using the `arxiv` library. It
        logs the operation, iterates through the search results, transforms each result
        into the standard dictionary format, and logs the outcome.

        Args:
            query: The search query string to be sent to the arXiv API.
            max_results: The maximum number of articles to retrieve.

        Returns:
            A list of dictionaries, where each dictionary is a parsed article. Returns
            an empty list if the API call fails.
        """
        operation_start_time = time.time()
        operation_id = str(uuid.uuid4())[:8]

        self.logger.info(
            f"Starting memory-efficient ArXiv article fetch operation: {operation_id}"
        )
        self.logger.info(f"Query: '{query}', Max results: {max_results}")

        request_params = {
            "query": query,
            "max_results": max_results,
        }

        try:
            # Import arxiv here to avoid issues with async context
            import arxiv

            # Execute ArXiv search
            search = arxiv.Search(
                query=query,
                max_results=max_results,
                sort_by=getattr(arxiv.SortCriterion, self.sort_by),
                sort_order=getattr(arxiv.SortOrder, self.sort_order.capitalize()),
            )

            results_iterator = search.results()
            parsed_articles = []

            # Process results with memory-efficient approach
            for count, result in enumerate(results_iterator, 1):
                try:
                    article_data = self._article_to_dict(result)
                    parsed_articles.append(article_data)

                    # Monitor memory usage periodically
                    if count % 50 == 0:
                        self._monitor_memory_usage()

                    # Log progress every 10 articles
                    if count % 10 == 0 or count == max_results:
                        self.logger.debug(f"Parsed {count} articles so far")

                except Exception as parse_error:
                    self.logger.warning(
                        f"Failed to parse ArXiv article {count}: {str(parse_error)}"
                    )

            # Log successful completion
            total_duration = int((time.time() - operation_start_time) * 1000)
            self.logger.info(
                f"Memory-efficient ArXiv fetch completed successfully: {len(parsed_articles)} articles in {total_duration}ms"
            )

            # Log API call for tracking
            self.log_api_call(
                query_key=query,
                request_params=request_params,
                response_data={
                    "count": len(parsed_articles),
                    "articles_summary": [
                        {"arxiv_id": a.get("arxiv_id"), "title": a.get("title")}
                        for a in parsed_articles
                    ],
                },
                successful=True,
            )

            return parsed_articles

        except Exception as e:
            total_duration = int((time.time() - operation_start_time) * 1000)

            self.logger.error(
                f"Memory-efficient ArXiv search operation failed after {total_duration}ms: {str(e)}"
            )

            self.log_api_call(
                query_key=query,
                request_params=request_params,
                response_data={"error": str(e), "step": "fetch/processing"},
                successful=False,
            )

            return []

    def fetch_and_store_publications(self) -> Dict[str, Any]:
        """
        The main entry point for the memory-efficient scraper, orchestrating
        the full fetch-and-store process.

        Returns:
            A dictionary containing statistics about the completed scraping session.
        """
        start_time = time.time()
        session_id = str(uuid.uuid4())[:8]
        set_correlation_id(session_id)

        self.logger.info(
            f"Starting memory-efficient ArXiv scraping session with query: '{self.arxiv_query}', "
            f"max_results={self.max_articles}"
        )

        try:
            # Fetch articles using the configured query
            articles_data = self.fetch_articles_by_query(
                query=self.arxiv_query, max_results=self.max_articles
            )

            if not articles_data:
                self.logger.info("No articles found for the configured query")
                return {"articles_processed": 0, "authors_updated": 0}

            # Process articles in batches to reduce memory usage
            articles_processed = 0
            authors_updated = 0

            # Process in batches
            batch_size = self.config.get("batch_size", 50)
            for i in range(0, len(articles_data), batch_size):
                batch = articles_data[i : i + batch_size]

                for article_data in batch:
                    try:
                        # Normalize DOI and check for duplicates across sources
                        from scrapers.scraper_base import ScraperBase

                        doi_canonical = ScraperBase._normalize_doi(
                            article_data.get("doi")
                        )
                        if doi_canonical:
                            article_data["doi_canonical"] = doi_canonical
                            existing = self.articles_collection.find_one(
                                {"doi_canonical": doi_canonical}
                            )
                        else:
                            existing = None

                        if existing and existing.get("_id") != article_data.get("_id"):
                            # Duplicate by DOI; update authors with canonical _id and skip store
                            try:
                                if article_data.get("authors"):
                                    copy_for_authors = dict(article_data)
                                    copy_for_authors["_id"] = existing["_id"]
                                    authors_updated += self._update_authors_collection(
                                        copy_for_authors
                                    )
                            except Exception:
                                pass
                            continue

                        # Store/update article
                        current_time = time.datetime.now(timezone.utc).isoformat()

                        self.articles_collection.update_one(
                            {"_id": article_data["_id"]},
                            {
                                "$set": article_data,
                                "$setOnInsert": {
                                    "retrieved_at": current_time,
                                    "_updates": [],
                                },
                            },
                            upsert=True,
                        )

                        # Update processing record
                        self.update_record(
                            record_id=article_data["_id"],
                            status="success",
                            description="Fetched and stored publication data from ArXiv",
                        )

                        articles_processed += 1

                        # Update authors collection
                        if article_data.get("authors"):
                            authors_updated += self._update_authors_collection(
                                article_data
                            )

                        # Log progress
                        title = article_data.get("title", "N/A")[:60]
                        arxiv_id = article_data.get("arxiv_id", "N/A")
                        self.logger.info(f"Stored: {title}... (ArXiv ID: {arxiv_id})")

                        # Monitor memory usage periodically
                        if articles_processed % 50 == 0:
                            self._monitor_memory_usage()

                    except Exception as e:
                        self.logger.error(
                            f"Error processing article {article_data.get('_id')}: {e}"
                        )

            # Log completion
            duration = int((time.time() - start_time) * 1000)
            self.logger.info(
                f"Memory-efficient ArXiv scraping completed: {articles_processed} articles processed, "
                f"{authors_updated} authors updated in {duration}ms"
            )

            return {
                "articles_processed": articles_processed,
                "authors_updated": authors_updated,
                "duration_ms": duration,
            }

        except Exception as e:
            self.logger.error(
                f"Error in memory-efficient ArXiv scraping session: {e}", exc_info=True
            )
            return {"error": str(e), "articles_processed": 0, "authors_updated": 0}

    def _update_authors_collection(self, article_data: Dict[str, Any]) -> int:
        """
        Updates or creates author records based on an article's author list.

        Args:
            article_data: The standardized dictionary of the article being processed.

        Returns:
            The number of author records that were either created or updated.
        """
        authors_updated = 0

        article_ref = {
            "article_mongo_id": article_data["_id"],
            "arxiv_id": article_data.get("arxiv_id"),
            "pubmed_id": None,
            "title": article_data.get("title"),
            "type": "arxiv",
            "publication_date": article_data.get("published_date"),
        }

        for author_info in article_data.get("authors", []):
            author_name = author_info.get("name")
            if not author_name:
                continue

            try:
                # Check if author exists
                existing_author = self.authors_collection.find_one(
                    {"name": author_name}
                )

                if existing_author:
                    # Add article reference if not already present
                    if not any(
                        ref.get("article_mongo_id") == article_data["_id"]
                        for ref in existing_author.get("publications", [])
                    ):
                        self.authors_collection.update_one(
                            {"_id": existing_author["_id"]},
                            {"$addToSet": {"publications": article_ref}},
                        )
                        authors_updated += 1
                else:
                    # Create new author document
                    author_doc = {
                        "name": author_name,
                        "publications": [article_ref],
                    }
                    self.authors_collection.insert_one(author_doc)
                    authors_updated += 1

            except Exception as e:
                self.logger.error(f"Error updating author {author_name}: {e}")

        return authors_updated

    def scrape_entry(self, entry: Dict[str, Any]) -> bool:
        """
        Processes a single existing entry from the database.

        This method is not implemented for the `MemoryEfficientArxivScraper` because
        its primary function is to fetch new articles based on a query, rather than
        updating existing ones.

        Args:
            entry: A document entry from the database.

        Returns:
            Always returns False as this functionality is not supported.
        """
        self.logger.debug(
            f"scrape_entry called for {entry.get('_id')} but not implemented for Memory-Efficient ArXiv scraper"
        )
        return False
