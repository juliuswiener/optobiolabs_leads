"""
A meta-scraper that enriches existing author profiles with their publications.

This module provides the `AuthorPublicationsScraper`, which is a specialized type of
scraper that doesn't query for new articles directly. Instead, it iterates through
authors already present in the database and uses other scrapers (specifically,
`ArxivScraper`, `PubMedScraper`, and `EuropePMCScraper`) to find publications associated with them.

Its primary purpose is to backfill publication data for authors who may have been
added to the system through other means, ensuring their profiles are comprehensive.
It acts as an orchestrator, delegating the actual fetching and parsing to the
source-specific scrapers.
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List

from scrapers.arxiv_scraper import ArxivScraper
from scrapers.pubmed_scraper import PubMedScraper
from scrapers.europe_pmc_scraper import EuropePMCScraper
from scrapers.scraper_base import ScraperBase
from shared import logging_setup
from shared.logging_setup import log_with_context
from shared.user_friendly_output import ProgressTracker

logger = logging.getLogger(__name__)


class AuthorPublicationsScraper(ScraperBase):
    """
    Orchestrates fetching publications for existing authors from multiple sources.

    This scraper iterates through author records in the database, constructs search
    queries based on their names, and then uses the `ArxivScraper`, `PubMedScraper`,
    and `EuropePMCScraper` to find and store their publications. It is designed to enrich the dataset by
    finding works for authors already known to the system.
    """

    def __init__(self, runtime_params: Dict[str, Any] = None):
        """
        Initializes the AuthorPublicationsScraper.

        Sets up the scraper's own configuration and then initializes instances of
        the child scrapers (`ArxivScraper`, `PubMedScraper`, `EuropePMCScraper`) that it will use to
        fetch data.

        Args:
            runtime_params: An optional dictionary of parameters that can override
                the default configuration at runtime (e.g., `authorLimit`).
        """
        # Initialize base class
        super().__init__(
            scraper_name="AuthorPublicationsScraper",
            config_section="author_publications",
        )

        # Apply runtime parameters if provided
        if runtime_params:
            self.config = self.validate_and_apply_runtime_params(runtime_params)

        # Setup configuration
        self._setup_config()

        # Initialize child scrapers
        self._setup_child_scrapers()

        # Log final configuration
        self._log_configuration_summary()

    def _setup_config(self):
        """Loads the specific configuration for the author publications workflow."""
        # Extract configuration values
        self.max_articles_per_source = self.config.get("max_articles_per_source", 5)
        self.enable_pubmed = self.config.get("enable_pubmed", True)
        self.enable_arxiv = self.config.get("enable_arxiv", True)
        self.enable_europe_pmc = self.config.get("enable_europe_pmc", True)
        self.author_limit = None  # Will be set from runtime params
        self.max_author_workers = self.config.get(
            "max_author_workers", 3
        )  # Default 3 concurrent author processors

    def _setup_child_scrapers(self):
        """
        Initializes the child scraper instances (`PubMedScraper`, `ArxivScraper`, `EuropePMCScraper`).

        This method creates instances of the scrapers that will be used to query
        the actual data sources. It's important that it also passes the database
        collection handles from this parent scraper to the children, ensuring they
        all write to the same collections and don't create separate database connections.
        """
        # Initialize PubMed scraper if enabled
        if self.enable_pubmed:
            self.pubmed_scraper = PubMedScraper()
            # Share database collections
            self.pubmed_scraper.articles_collection = self.articles_collection
            self.pubmed_scraper.authors_collection = self.authors_collection
            self.pubmed_scraper.api_data_collection = self.api_data_collection
        else:
            self.pubmed_scraper = None

        # Initialize ArXiv scraper if enabled
        if self.enable_arxiv:
            self.arxiv_scraper = ArxivScraper()
            # Share database collections
            self.arxiv_scraper.articles_collection = self.articles_collection
            self.arxiv_scraper.authors_collection = self.authors_collection
            self.arxiv_scraper.api_data_collection = self.api_data_collection
        else:
            self.arxiv_scraper = None

        # Initialize Europe PMC scraper if enabled
        if self.enable_europe_pmc:
            self.europe_pmc_scraper = EuropePMCScraper()
            # Share database collections
            self.europe_pmc_scraper.articles_collection = self.articles_collection
            self.europe_pmc_scraper.authors_collection = self.authors_collection
            self.europe_pmc_scraper.api_data_collection = self.api_data_collection
        else:
            self.europe_pmc_scraper = None

    def _validate_runtime_parameters(
        self, runtime_params: Dict[str, Any], config: Dict[str, Any]
    ) -> List[str]:
        """
        Validates runtime parameters specific to the AuthorPublicationsScraper.

        This method checks for parameters like `maxArticlesPerSource` and `authorLimit`
        and applies them to the configuration if they are valid.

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
            if isinstance(max_articles, int) and 1 <= max_articles <= 100:
                config["max_articles_per_source"] = max_articles
                results.append(
                    f"✓ maxArticlesPerSource: {max_articles} (valid, applied)"
                )
            else:
                results.append(
                    f"✗ maxArticlesPerSource: {max_articles} (invalid - must be integer 1-100)"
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

        # Validate maxAuthorWorkers parameter
        if "maxAuthorWorkers" in runtime_params:
            max_author_workers = runtime_params["maxAuthorWorkers"]
            if isinstance(max_author_workers, int) and 1 <= max_author_workers <= 10:
                config["max_author_workers"] = max_author_workers
                results.append(
                    f"✓ maxAuthorWorkers: {max_author_workers} (valid, applied)"
                )
            else:
                results.append(
                    f"✗ maxAuthorWorkers: {max_author_workers} (invalid - must be integer 1-10)"
                )

        # Store authorLimit for processing
        if "authorLimit" in runtime_params:
            author_limit = runtime_params["authorLimit"]
            if isinstance(author_limit, int) and author_limit > 0:
                self.author_limit = author_limit
                results.append(f"✓ authorLimit: {author_limit} (valid, applied)")
            else:
                results.append(
                    f"✗ authorLimit: {author_limit} (invalid - must be positive integer)"
                )

        return results

    def _log_configuration_summary(self):
        """Logs a summary of the scraper's final configuration after initialization."""
        self.logger.info("=== AUTHOR PUBLICATIONS SCRAPER READY ===")
        self.logger.info(
            f"Configuration: maxArticlesPerSource={self.max_articles_per_source}, "
            f"enablePubmed={self.enable_pubmed}, enableArxiv={self.enable_arxiv}, "
            f"enableEuropePMC={self.enable_europe_pmc}, maxAuthorWorkers={self.max_author_workers}"
        )
        if self.author_limit:
            self.logger.info(f"Author limit: {self.author_limit}")

    def fetch_articles_by_query(
        self, query: str, max_results: int
    ) -> List[Dict[str, Any]]:
        """
        This method is not implemented for the `AuthorPublicationsScraper`.

        This scraper's workflow is based on iterating through existing authors in the
        database, not on executing a direct search query for articles. Therefore,
        this abstract method from the base class is not applicable.

        Args:
            query: Not used.
            max_results: Not used.

        Returns:
            An empty list.
        """
        self.logger.warning(
            "fetch_articles_by_query not implemented for Author Publications scraper"
        )
        return []

    def fetch_and_store_publications(self) -> Dict[str, Any]:
        """
        The main entry point for the scraper.

        This method orchestrates the entire process:
        1. Fetches a cursor for all authors in the database (respecting any `authorLimit`).
        2. Processes authors in parallel (up to max_author_workers) to improve performance.
        3. For each author, calls the enabled child scrapers (`PubMed`, `ArXiv`, `EuropePMC`) to find articles.
        4. Stores any new articles found and updates the author's record.
        5. Logs progress and returns a summary of the session.

        Returns:
            A dictionary containing statistics about the completed scraping session.
        """
        log_with_context(
            self.logger,
            logging.INFO,
            "Starting Author Publications scraping session",
            operation="fetch_author_publications",
            enable_pubmed=self.enable_pubmed,
            enable_arxiv=self.enable_arxiv,
            enable_europe_pmc=self.enable_europe_pmc,
            max_articles_per_source=self.max_articles_per_source,
            author_limit=self.author_limit,
            max_author_workers=self.max_author_workers,
        )

        try:
            # Get total authors count for progress tracking
            total_authors_count = self.authors_collection.count_documents({})
            if self.author_limit and self.author_limit < total_authors_count:
                total_authors_count = self.author_limit

            # Create progress tracker for cleaner output
            progress_tracker = ProgressTracker(
                total_authors_count, "Processing Authors"
            )

            self.logger.info(f"Found {total_authors_count} authors to process")

            # Get authors cursor with limit if specified
            if self.author_limit:
                authors_cursor = self.authors_collection.find({}).limit(
                    self.author_limit
                )
            else:
                authors_cursor = self.authors_collection.find({})

            # Convert cursor to list to enable parallel processing
            authors_list = list(authors_cursor)
            authors_count = len(authors_list)

            if authors_count == 0:
                self.logger.info("No authors found to process")
                return {"authors_processed": 0, "total_articles_found": 0}

            self.logger.info(
                f"Processing {authors_count} authors in parallel (max {self.max_author_workers} workers)"
            )

            # Process authors in parallel
            authors_processed = 0
            total_articles_found = 0

            # Process authors in batches to avoid overwhelming the system
            with ThreadPoolExecutor(max_workers=self.max_author_workers) as executor:
                # Submit all author processing tasks
                future_to_author = {
                    executor.submit(self._process_single_author, author_doc): author_doc
                    for author_doc in authors_list
                }

                # Collect results as they complete
                for future in as_completed(future_to_author):
                    author_doc = future_to_author[future]
                    try:
                        result = future.result()
                        authors_processed += 1
                        total_articles_found += result.get("articles_found", 0)

                        # Update progress tracker
                        author_name = author_doc.get("name", "Unknown")
                        progress_tracker.update(authors_processed, author_name)

                    except Exception as e:
                        author_name = author_doc.get("name", "unknown")
                        self.logger.error(f"Error processing author {author_name}: {e}")

            # Log completion with cleaner output
            progress_tracker.finish()

            log_with_context(
                self.logger,
                logging.INFO,
                "Author Publications scraping completed",
                operation="fetch_author_publications",
                authors_processed=authors_processed,
                total_articles_found=total_articles_found,
            )

            return {
                "authors_processed": authors_processed,
                "total_articles_found": total_articles_found,
            }

        except Exception as e:
            self.logger.error(
                f"Error in Author Publications scraping session: {e}", exc_info=True
            )
            return {"error": str(e), "authors_processed": 0, "total_articles_found": 0}

    def _process_single_author(self, author_doc: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a single author in parallel.

        Args:
            author_doc: The author document from the database.

        Returns:
            Dictionary with processing results.
        """
        try:
            author_name = author_doc.get("name")
            author_id = author_doc.get("_id")

            if not author_name:
                log_with_context(
                    self.logger,
                    logging.WARNING,
                    "Skipping author document with no name",
                    operation="process_author",
                    author_id=str(author_id),
                )
                return {"articles_found": 0}

            log_with_context(
                self.logger,
                logging.INFO,
                f"Processing author: {author_name}",
                operation="process_author",
                author_id=str(author_id),
                author_name=author_name,
            )

            author_articles_found = 0

            # Fetch from PubMed
            if self.enable_pubmed and self.pubmed_scraper:
                pubmed_articles = self._fetch_pubmed_articles_for_author(author_name)
                if pubmed_articles:
                    self._store_articles_and_update_author(
                        author_doc, pubmed_articles, "pubmed"
                    )
                    author_articles_found += len(pubmed_articles)

            # Fetch from ArXiv
            if self.enable_arxiv and self.arxiv_scraper:
                arxiv_articles = self._fetch_arxiv_articles_for_author(author_name)
                if arxiv_articles:
                    self._store_articles_and_update_author(
                        author_doc, arxiv_articles, "arxiv"
                    )
                    author_articles_found += len(arxiv_articles)

            # Fetch from Europe PMC
            if self.enable_europe_pmc and self.europe_pmc_scraper:
                europe_pmc_articles = self._fetch_europe_pmc_articles_for_author(
                    author_name
                )
                if europe_pmc_articles:
                    self._store_articles_and_update_author(
                        author_doc, europe_pmc_articles, "europe_pmc"
                    )
                    author_articles_found += len(europe_pmc_articles)

            log_with_context(
                self.logger,
                logging.INFO,
                f"Completed processing author {author_name}",
                operation="process_author",
                author_name=author_name,
                articles_found=author_articles_found,
            )

            return {"articles_found": author_articles_found}

        except Exception as e:
            self.logger.error(
                f"Error processing author {author_doc.get('name', 'unknown')}: {e}"
            )
            return {"articles_found": 0, "error": str(e)}

    def _fetch_pubmed_articles_for_author(
        self, author_name: str
    ) -> List[Dict[str, Any]]:
        """
        Uses the child PubMed scraper to fetch articles for a given author.

        It generates several query variations based on the author's name to improve
        the chances of finding a match and then calls the `PubMedScraper`'s
        `fetch_articles_by_query` method.

        Args:
            author_name: The name of the author to search for.

        Returns:
            A list of unique, parsed article dictionaries from PubMed.
        """
        if not self.pubmed_scraper:
            return []

        # Construct PubMed author queries
        pubmed_queries = self._generate_pubmed_author_queries(author_name)

        pubmed_articles = []
        for query in pubmed_queries:
            log_with_context(
                self.logger,
                logging.DEBUG,
                f"Searching PubMed for author with query: {query}",
                operation="pubmed_query",
                author_name=author_name,
                query=query,
            )

            articles = self.pubmed_scraper.fetch_articles_by_query(
                query=query,
                max_results=self.max_articles_per_source,
            )

            if articles:
                pubmed_articles.extend(articles)

            # Stop if we have enough articles
            if len(pubmed_articles) >= self.max_articles_per_source:
                pubmed_articles = pubmed_articles[: self.max_articles_per_source]
                break

        # Remove duplicates
        return self._remove_duplicate_articles(pubmed_articles)

    def _fetch_arxiv_articles_for_author(
        self, author_name: str
    ) -> List[Dict[str, Any]]:
        """
        Uses the child ArXiv scraper to fetch articles for a given author.

        It generates a specific query format required by the arXiv API and then
        calls the `ArxivScraper`'s `fetch_articles_by_query` method.

        Args:
            author_name: The name of the author to search for.

        Returns:
            A list of parsed article dictionaries from arXiv.
        """
        if not self.arxiv_scraper:
            return []

        # Construct ArXiv author query
        arxiv_query = self._generate_arxiv_author_query(author_name)

        if not arxiv_query:
            log_with_context(
                self.logger,
                logging.WARNING,
                f"Could not construct valid ArXiv query for author: {author_name}",
                operation="arxiv_query",
                author_name=author_name,
            )
            return []

        log_with_context(
            self.logger,
            logging.DEBUG,
            f"Searching ArXiv for author: {arxiv_query}",
            operation="arxiv_query",
            author_name=author_name,
            query=arxiv_query,
        )

        return self.arxiv_scraper.fetch_articles_by_query(
            query=arxiv_query,
            max_results=self.max_articles_per_source,
        )

    def _fetch_europe_pmc_articles_for_author(
        self, author_name: str
    ) -> List[Dict[str, Any]]:
        """
        Uses the child Europe PMC scraper to fetch articles for a given author.

        It generates a specific query format required by the Europe PMC API and then
        calls the `EuropePMCScraper`'s `fetch_articles_by_query` method.

        Args:
            author_name: The name of the author to search for.

        Returns:
            A list of parsed article dictionaries from Europe PMC.
        """
        if not self.europe_pmc_scraper:
            return []

        # Construct Europe PMC author query
        europe_pmc_query = self._generate_europe_pmc_author_query(author_name)

        if not europe_pmc_query:
            log_with_context(
                self.logger,
                logging.WARNING,
                f"Could not construct valid Europe PMC query for author: {author_name}",
                operation="europe_pmc_query",
                author_name=author_name,
            )
            return []

        log_with_context(
            self.logger,
            logging.DEBUG,
            f"Searching Europe PMC for author: {europe_pmc_query}",
            operation="europe_pmc_query",
            author_name=author_name,
            query=europe_pmc_query,
        )

        return self.europe_pmc_scraper.fetch_articles_by_query(
            query=europe_pmc_query,
            max_results=self.max_articles_per_source,
        )

    def _generate_pubmed_author_queries(self, author_name: str) -> List[str]:
        """
        Generates a list of likely PubMed query variations for an author's name.

        This is a helper method to increase the recall of PubMed searches, as author
        names can be formatted in multiple ways. For a name like "Doe, John A", it
        might generate queries for "Doe John A"[Author], "John A Doe"[Author], and
        "Doe J"[Author].

        Args:
            author_name: The author's name, typically in "Last, First" format.

        Returns:
            A list of formatted query strings for the PubMed API.
        """
        queries = []
        author_name_stripped = author_name.strip()

        # Parse name parts
        name_parts = author_name.split(",")
        if len(name_parts) == 2:
            last_name = name_parts[0].strip()
            first_name = name_parts[1].strip()

            if last_name and first_name:
                # Standard formats
                queries.append(f'"{last_name} {first_name}"[Author]')
                queries.append(f'"{first_name} {last_name}"[Author]')

                # Initial format
                if first_name:
                    first_initial = first_name[0]
                    queries.append(f'"{last_name} {first_initial}"[Author]')
            elif last_name:
                queries.append(f'"{last_name}"[Author]')
        else:
            # Handle other formats
            queries.append(f'"{author_name_stripped}"[Author]')

            # Try reversing for multi-part names
            simple_parts = author_name_stripped.split()
            if len(simple_parts) > 1:
                queries.append(f'"{simple_parts[-1]} {simple_parts[0]}"[Author]')

        # Remove duplicates while preserving order
        return list(dict.fromkeys(queries))

    def _generate_arxiv_author_query(self, author_name: str) -> str:
        """
        Generates an author query string formatted for the arXiv API.

        The arXiv API has a specific format for author queries (e.g., `au:Lastname_F`).
        This method attempts to parse the author's name and construct a query in
        that format.

        Args:
            author_name: The author's name, typically in "Last, First" format.

        Returns:
            A formatted query string for the arXiv API.
        """
        # Parse name parts for ArXiv format
        name_parts = author_name.split(",")
        if len(name_parts) == 2:
            last_name = name_parts[0].strip()
            first_name = name_parts[1].strip()
            if last_name and first_name:
                return f"au:{last_name}_{first_name}"
            elif last_name:
                return f"au:{last_name}"

        # Fallback to quoted full name
        return f'au:"{author_name.strip()}"'

    def _generate_europe_pmc_author_query(self, author_name: str) -> str:
        """
        Generates an author query string formatted for the Europe PMC API.

        Europe PMC uses a specific format for author queries. This method attempts
        to parse the author's name and construct a query in that format.

        Args:
            author_name: The author's name, typically in "Last, First" format.

        Returns:
            A formatted query string for the Europe PMC API.
        """
        # Parse name parts for Europe PMC format
        name_parts = author_name.split(",")
        if len(name_parts) == 2:
            last_name = name_parts[0].strip()
            first_name = name_parts[1].strip()
            if last_name and first_name:
                # Europe PMC format: author:Lastname FirstName
                return f"author:{last_name} {first_name}"
            elif last_name:
                return f"author:{last_name}"

        # Fallback to quoted full name
        return f'author:"{author_name.strip()}"'

    def _remove_duplicate_articles(
        self, articles: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Removes duplicate articles from a list based on their `_id`.

        Args:
            articles: A list of article dictionaries.

        Returns:
            A new list containing only the unique articles.
        """
        if not articles:
            return articles

        seen_ids = set()
        unique_articles = []

        for article in articles:
            article_id = article.get("_id")
            if article_id and article_id not in seen_ids:
                unique_articles.append(article)
                seen_ids.add(article_id)

        return unique_articles

    def _store_articles_and_update_author(
        self,
        author_doc: Dict[str, Any],
        articles: List[Dict[str, Any]],
        source_type: str,
    ):
        """
        Stores a list of articles and updates the author's record with references to them.

        For each article, this method performs an upsert into the `articles_collection`.
        It then adds a reference to that article to the `publications` array
        in the author's document, using `$addToSet` to prevent duplicate references.

        Args:
            author_doc: The author's document from the database.
            articles: A list of standardized article dictionaries to store.
            source_type: A string indicating the source of the articles ("pubmed" or "arxiv").
        """
        import datetime
        from datetime import timezone

        author_id = author_doc.get("_id")
        author_name = author_doc.get("name")

        for article_data in articles:
            try:
                article_id = article_data.get("_id")
                if not article_id:
                    self.logger.warning(
                        f"Skipping article with no ID from {source_type} for author {author_name}"
                    )
                    continue

                # Normalize DOI and check for duplicates across sources
                from scrapers.scraper_base import ScraperBase

                doi_canonical = ScraperBase._normalize_doi(article_data.get("doi"))
                if doi_canonical:
                    article_data["doi_canonical"] = doi_canonical
                    existing = self.articles_collection.find_one(
                        {"doi_canonical": doi_canonical}
                    )
                else:
                    existing = None

                # Use canonical article id if duplicate by DOI exists
                article_id_to_use = article_id
                if existing and existing.get("_id") != article_id:
                    article_id_to_use = existing["_id"]

                # Store/update article
                current_time = datetime.datetime.now(timezone.utc).isoformat()

                if not existing:
                    self.articles_collection.update_one(
                        {"_id": article_id},
                        {
                            "$set": article_data,
                            "$setOnInsert": {
                                "retrieved_at": current_time,
                                "_updates": [],
                            },
                        },
                        upsert=True,
                    )

                # Create article reference for author
                article_ref = {
                    "article_mongo_id": article_id_to_use,
                    "arxiv_id": article_data.get("arxiv_id"),
                    "pubmed_id": article_data.get("pubmed_id"),
                    "title": article_data.get("title"),
                    "type": source_type,
                    "publication_date": (
                        article_data.get("published_date")
                        if source_type == "arxiv"
                        else article_data.get("publication_date")
                    ),
                }

                # Update author with article reference (use $addToSet to prevent duplicates)
                self.authors_collection.update_one(
                    {"_id": author_id},
                    {"$addToSet": {"publications": article_ref}},
                )

            except Exception as e:
                self.logger.error(
                    f"Error storing article {article_data.get('_id')} for author {author_name}: {e}"
                )

    def scrape_entry(self, entry: Dict[str, Any]) -> bool:
        """
        Processes a single existing entry from the database.

        This method is not implemented for the `AuthorPublicationsScraper` because its
        workflow is driven by iterating through the `authors_collection`, not the
        `articles_collection`.

        Args:
            entry: A document entry from the database.

        Returns:
            Always returns False as this functionality is not supported.
        """
        self.logger.debug(
            f"scrape_entry called for {entry.get('_id')} but not implemented for Author Publications scraper"
        )
        return False


if __name__ == "__main__":
    """Standalone execution for testing."""
    logging_setup.setup_logging(level=logging.INFO)

    logger.info("Starting Author Publications scraper in standalone mode")
    scraper = AuthorPublicationsScraper()

    result = scraper.fetch_and_store_publications()
    logger.info(f"Scraping completed with result: {result}")
