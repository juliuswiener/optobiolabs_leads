"""
A scraper specifically designed to fetch and process research articles from the arXiv repository.

This module provides the `ArxivScraper` class, which inherits from `ScraperBase`
and implements the logic required to interact with the official `arxiv` Python library.
It handles searching for articles based on a query, fetching the results, parsing
them into a standardized format, and storing them in the database.

The scraper is configurable via the project's central configuration files and can
also have its behavior modified at runtime through parameters, making it flexible
for different use cases, such as targeted data collection or large-scale backfills.
"""

import logging
import time
import uuid
from typing import Any, Dict, List

import arxiv
from bson import ObjectId

from scrapers.scraper_base import ScraperBase, ScraperConfigError
from shared import logging_setup
from shared.logging_setup import (
    log_with_context,
)
from shared.relationship_handler import create_coauthor_relationships

logger = logging.getLogger(__name__)


class ArxivScraper(ScraperBase):
    """
    Implements a scraper for fetching and storing research articles from arXiv.

    This class leverages the `arxiv` library to search for publications. It handles
    configuration, parameter validation, data transformation, and storage, all within
    the framework provided by the `ScraperBase` class.
    """

    def __init__(self, runtime_params: Dict[str, Any] = None):
        """
        Initializes the ArxivScraper.

        Sets up the scraper by calling the base class constructor, applying any
        runtime parameters, loading the specific arXiv configuration, and logging
        a summary of the final settings.

        Args:
            runtime_params: An optional dictionary of parameters that can override
                the default configuration at runtime (e.g., `maxArticles`, `query`).
        """
        # Initialize base class
        super().__init__(scraper_name="ArxivScraper", config_section="arxiv")

        # Apply runtime parameters if provided
        if runtime_params:
            self.config = self.validate_and_apply_runtime_params(runtime_params)

        # Setup ArXiv-specific configuration
        self._setup_arxiv_config()

        # Log final configuration
        self._log_configuration_summary()

        # Pagination state: track current start offset between batches
        self._arxiv_start_offset = 0

    def _setup_arxiv_config(self):
        """
        Loads and validates the arXiv-specific configuration from the loaded settings.

        This method extracts parameters like the search query, max articles, and sorting
        preferences from the main config dictionary and sets them as instance attributes.
        It also converts string representations of sorting options into the enums
        required by the `arxiv` library.

        Raises:
            ScraperConfigError: If the configuration setup fails.
        """
        try:
            # Extract configuration values
            self.arxiv_query = self.config.get("query", "optogenetics")
            self.max_articles = self.config.get("max_articles", 10)
            # Optional age filter in months (0 = disabled)
            try:
                self.max_age_months = int(self.config.get("max_age_months", 0) or 0)
            except Exception:
                self.max_age_months = 0

            # Setup sort criteria
            sort_by_str = self.config.get("sort_by", "SubmittedDate")
            sort_order_str = self.config.get("sort_order", "DESCENDING")

            # Validate and set sort criteria
            self.sort_by = self._get_arxiv_sort_criterion(sort_by_str)
            self.sort_order = self._get_arxiv_sort_order(sort_order_str)

            # Ensure base-class fetch-until-full uses the intended count
            # by providing a 'max_results' alias that matches other scrapers.
            try:
                self.config["max_results"] = int(self.max_articles)
            except Exception:
                self.config["max_results"] = 10

        except Exception as e:
            raise ScraperConfigError(
                f"Failed to setup ArXiv configuration: {e}", self.scraper_name
            )

    def _get_arxiv_sort_criterion(self, sort_by_str: str) -> arxiv.SortCriterion:
        """
        Safely converts a string to an `arxiv.SortCriterion` enum.

        Args:
            sort_by_str: The string representation of the sort criterion (e.g., "SubmittedDate").

        Returns:
            The corresponding `arxiv.SortCriterion` enum member. Defaults to `SubmittedDate`
            if the string is invalid.
        """
        try:
            return getattr(arxiv.SortCriterion, sort_by_str)
        except AttributeError:
            self.logger.warning(
                f"Invalid sort_by value '{sort_by_str}'. Expected one of: "
                "Relevance, LastUpdatedDate, SubmittedDate. Defaulting to SubmittedDate."
            )
            return arxiv.SortCriterion.SubmittedDate

    def _get_arxiv_sort_order(self, sort_order_str: str) -> arxiv.SortOrder:
        """
        Safely converts a string to an `arxiv.SortOrder` enum.

        Args:
            sort_order_str: The string representation of the sort order (e.g., "DESCENDING").

        Returns:
            The corresponding `arxiv.SortOrder` enum member. Defaults to `Descending`
            if the string is invalid.
        """
        try:
            return getattr(arxiv.SortOrder, sort_order_str.capitalize())
        except AttributeError:
            self.logger.warning(
                f"Invalid sort_order value '{sort_order_str}'. Expected ASCENDING or DESCENDING. "
                "Defaulting to Descending."
            )
            return arxiv.SortOrder.Descending

    def _validate_runtime_parameters(
        self, runtime_params: Dict[str, Any], config: Dict[str, Any]
    ) -> List[str]:
        """
        Validates runtime parameters specific to the ArxivScraper.

        This method checks for parameters like `maxArticles`, `query`, `sortBy`, and
        `sortOrder`, validates their types and values, and applies them to the
        scraper's configuration if they are valid.

        Args:
            runtime_params: The dictionary of runtime parameters to validate.
            config: The scraper's configuration dictionary, which will be updated.

        Returns:
            A list of strings summarizing the validation results for logging.
        """
        results = []

        # Validate max articles parameter (accept both camelCase and snake_case)
        max_articles_val = None
        if "maxArticles" in runtime_params:
            max_articles_val = runtime_params["maxArticles"]
        elif "max_articles" in runtime_params:
            max_articles_val = runtime_params["max_articles"]

        if max_articles_val is not None:
            try:
                max_int = int(max_articles_val)
                if 1 <= max_int <= 10000:
                    config["max_articles"] = max_int
                    # Also provide alias for base class
                    config["max_results"] = max_int
                    results.append(f"✓ max_articles: {max_int} (valid, applied)")
                else:
                    results.append(
                        f"✗ max_articles: {max_articles_val} (invalid - must be integer 1-10000)"
                    )
            except (ValueError, TypeError):
                results.append(
                    f"✗ max_articles: {max_articles_val} (invalid - must be integer 1-10000)"
                )

        # Validate query parameter
        if "query" in runtime_params:
            query = runtime_params["query"]
            if isinstance(query, str) and query.strip():
                config["query"] = query.strip()
                results.append(f"✓ query: '{query.strip()}' (valid, applied)")
            else:
                results.append(
                    f"✗ query: '{query}' (invalid - must be non-empty string)"
                )

        # Validate sortBy parameter
        if "sortBy" in runtime_params:
            sort_by = runtime_params["sortBy"]
            valid_options = ["relevance", "lastUpdatedDate", "submittedDate"]
            if isinstance(sort_by, str) and sort_by.lower() in valid_options:
                sort_by_map = {
                    "relevance": "Relevance",
                    "lastupdateddate": "LastUpdatedDate",
                    "submitteddate": "SubmittedDate",
                }
                config["sort_by"] = sort_by_map[sort_by.lower()]
                results.append(f"✓ sortBy: '{sort_by}' (valid, applied)")
            else:
                results.append(
                    f"✗ sortBy: '{sort_by}' (invalid - must be one of: {valid_options})"
                )

        # Validate sortOrder parameter
        if "sortOrder" in runtime_params:
            sort_order = runtime_params["sortOrder"]
            valid_orders = ["ascending", "descending"]
            if isinstance(sort_order, str) and sort_order.lower() in valid_orders:
                sort_order_map = {
                    "ascending": "ASCENDING",
                    "descending": "DESCENDING",
                }
                config["sort_order"] = sort_order_map[sort_order.lower()]
                results.append(f"✓ sortOrder: '{sort_order}' (valid, applied)")
            else:
                results.append(
                    f"✗ sortOrder: '{sort_order}' (invalid - must be one of: {valid_orders})"
                )

        # Validate optional max_age_months parameter
        if "max_age_months" in runtime_params:
            try:
                v = int(runtime_params["max_age_months"])
                if 0 <= v <= 120:
                    config["max_age_months"] = v
                    # keep alias in case others read from config
                    results.append(f"✓ max_age_months: {v} (valid, applied)")
                else:
                    results.append(
                        f"✗ max_age_months: {runtime_params['max_age_months']} (invalid - must be 0-120)"
                    )
            except (ValueError, TypeError):
                results.append(
                    f"✗ max_age_months: {runtime_params['max_age_months']} (invalid - must be integer 0-120)"
                )

        return results

    def _log_configuration_summary(self):
        """Logs a summary of the scraper's final configuration after initialization."""
        self.logger.debug("=== ARXIV SCRAPER READY ===")
        self.logger.debug(
            f"Configuration: maxArticles={self.max_articles}, query='{self.arxiv_query}', "
            f"sortBy={self.sort_by.value}, sortOrder={self.sort_order.value}, "
            f"maxAgeMonths={getattr(self, 'max_age_months', 0)}"
        )

    def _article_to_dict(self, arxiv_result: arxiv.Result) -> Dict[str, Any]:
        """
        Transforms an `arxiv.Result` object into a standardized dictionary format.

        This method is responsible for mapping the data from the `arxiv` library's
        result object to the schema used within this application's database. It ensures
        that all articles, regardless of their source, are stored in a consistent structure.

        Args:
            arxiv_result: An instance of `arxiv.Result` from a search.

        Returns:
            A dictionary containing the article's data in the application's standard format.
        """
        arxiv_id = arxiv_result.get_short_id()

        # Normalize authors to common shape while preserving original name
        authors_list: List[Dict[str, Any]] = []
        for author in arxiv_result.authors:
            full = author.name or ""
            first = ""
            last = ""
            initials = ""
            try:
                parts = [p for p in full.replace("\u00a0", " ").split(" ") if p]
                if parts:
                    last = parts[-1]
                    first = " ".join(parts[:-1]) if len(parts) > 1 else ""
                    initials = "".join([p[0] for p in parts if p and p[0].isalpha()])
            except Exception:
                pass
            authors_list.append(
                {
                    "name": full,
                    "lastname": last,
                    "firstname": first,
                    "initials": initials,
                    "affiliation": None,
                    "equal_contrib": False,
                }
            )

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
            "journal": None,
            "iso_abbreviation": "",
            "issn": "",
            "pdf_url": arxiv_result.pdf_url,
            "publication_date": (
                arxiv_result.published.isoformat() if arxiv_result.published else None
            ),
            "updated_date": (
                arxiv_result.updated.isoformat() if arxiv_result.updated else None
            ),
            "pmc_id": None,
            "pubmed_id": None,
            "keywords": [],
            "mesh_headings": [],
            "publication_types": [],
            "structured_abstract": None,
            "conclusions": None,
            "methods": None,
            "results": None,
            "copyrights": None,
            "links": [
                {"href": link.href, "title": link.title, "rel": link.rel}
                for link in arxiv_result.links
            ],
        }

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

        log_with_context(
            self.logger,
            logging.INFO,
            "Starting ArXiv article fetch operation",
            operation="fetch_articles_by_query",
            task_id=operation_id,
            count=max_results,
        )

        self.logger.info(f"Query: '{query}', Max results: {max_results}")
        self.logger.info(
            f"Sort by: {self.sort_by.value}, Sort order: {self.sort_order.value}"
        )

        page_start = max(self._arxiv_start_offset, 0)
        page_size = max_results

        request_params = {
            "query": query,
            "max_results": page_size,
            "start": page_start,
            "sort_by": self.sort_by.value,
            "sort_order": self.sort_order.value,
        }

        try:
            # Execute ArXiv search with pagination support.
            # Prefer using `start` if the library version supports it; otherwise
            # request a larger window and skip items locally.
            try:
                search = arxiv.Search(
                    query=query,
                    max_results=page_size,
                    sort_by=self.sort_by,
                    sort_order=self.sort_order,
                    start=page_start,  # type: ignore[arg-type]
                )
                results_iterator = search.results()
            except TypeError:
                # Fallback for arxiv library versions without `start` arg
                window_size = page_start + page_size
                search = arxiv.Search(
                    query=query,
                    max_results=window_size,
                    sort_by=self.sort_by,
                    sort_order=self.sort_order,
                )
                it = search.results()
                # Skip already seen items from earlier pages
                for _ in range(page_start):
                    try:
                        next(it)
                    except StopIteration:
                        break
                results_iterator = it
            parsed_articles = []
            seen_count = 0
            # Prepare date filtering if configured
            apply_age_filter = (
                isinstance(getattr(self, "max_age_months", 0), int)
                and self.max_age_months > 0
            )
            if apply_age_filter:
                from datetime import datetime, timedelta, timezone

                earliest = datetime.utcnow() - timedelta(days=30 * self.max_age_months)
            else:
                earliest = None

            # Process results with progress tracking
            for count, result in enumerate(results_iterator, 1):
                try:
                    seen_count = count
                    # Date filter (published or updated)
                    if apply_age_filter:
                        dt = result.published or result.updated
                        try:
                            if dt is not None and dt.tzinfo is not None:
                                dt_utc = dt.astimezone(timezone.utc).replace(
                                    tzinfo=None
                                )
                            else:
                                dt_utc = dt
                        except Exception:
                            dt_utc = dt
                        if (
                            dt_utc is not None
                            and earliest is not None
                            and dt_utc < earliest
                        ):
                            continue
                    article_data = self._article_to_dict(result)
                    parsed_articles.append(article_data)

                    # Log progress every 10 articles
                    if count % 10 == 0 or count == max_results:
                        log_with_context(
                            self.logger,
                            logging.DEBUG,
                            f"Parsed {count} articles so far",
                            operation="parse_articles",
                            task_id=operation_id,
                            count=count,
                        )

                except Exception as parse_error:
                    log_with_context(
                        self.logger,
                        logging.WARNING,
                        f"Failed to parse ArXiv article {count}",
                        operation="parse_articles",
                        task_id=operation_id,
                        error_context=f"ArXiv ID: {result.get_short_id()}, Error: {str(parse_error)}",
                    )

            # Advance pagination offset for the next batch by total seen items
            self._arxiv_start_offset += seen_count

            # Log successful completion
            total_duration = int((time.time() - operation_start_time) * 1000)
            log_with_context(
                self.logger,
                logging.INFO,
                "ArXiv fetch completed successfully",
                operation="fetch_articles_by_query",
                task_id=operation_id,
                duration=total_duration,
                count=len(parsed_articles),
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

            log_with_context(
                self.logger,
                logging.ERROR,
                "ArXiv search operation failed",
                operation="fetch_articles_by_query",
                task_id=operation_id,
                duration=total_duration,
                error_context=f"Query: '{query}', Error: {str(e)}",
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
        The main entry point for the scraper, orchestrating the full fetch-and-store process.

        This method uses the scraper's instance configuration (`self.arxiv_query`,
        `self.max_articles`) to call `fetch_articles_by_query`. It then iterates
        through the fetched articles, upserts them into the `articles_collection`,
        and updates the `authors_collection` with references to the new articles.

        Returns:
            A dictionary containing statistics about the completed scraping session,
            including the number of articles processed and authors updated.
        """
        # Fetch articles from ArXiv
        articles = self.fetch_articles_by_query(self.arxiv_query, self.max_articles)

        articles_processed = len(articles)
        authors_updated = 0
        relationships_created = 0

        # Store articles in database
        for article_data in articles:
            try:
                # Upsert article
                self.articles_collection.update_one(
                    {"_id": article_data["_id"]},
                    {"$set": article_data},
                    upsert=True
                )

                # Update author records
                authors_updated += self._update_authors_collection(article_data)

                # Create or get lead IDs for all authors
                author_lead_ids = self._get_or_create_lead_ids(article_data)

                # Create co-author relationships
                if len(author_lead_ids) >= 2:
                    article_id = article_data.get("_id")
                    article_title = article_data.get("title", "Untitled")
                    # Extract publication year
                    pub_date = article_data.get("publication_date", "")
                    pub_year = pub_date[:4] if pub_date and len(pub_date) >= 4 else "Unknown"
                    try:
                        pub_year = int(pub_year)
                    except (ValueError, TypeError):
                        pub_year = 0

                    count = create_coauthor_relationships(
                        article_id=article_id,
                        article_title=article_title,
                        pub_year=pub_year,
                        author_lead_ids=author_lead_ids,
                    )
                    relationships_created += count

            except Exception as e:
                self.logger.error(f"Error storing article {article_data.get('_id')}: {e}")

        return {
            "articles_processed": articles_processed,
            "authors_updated": authors_updated,
            "relationships_created": relationships_created,
        }

    def _update_authors_collection(self, article_data: Dict[str, Any]) -> int:
        """
        Updates or creates author records based on an article's author list.

        For a given article, this method iterates through its authors. For each author,
        it checks if they exist in the `authors_collection`.
        - If the author exists, it adds a reference to the article to their list of
          publications (if not already present).
        - If the author does not exist, it creates a new author document with the
          article reference.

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
            "publication_date": article_data.get("publication_date"),
        }

        for author_info in article_data.get("authors", []):
            # Support both raw arXiv author shape (with 'name') and normalized shape
            author_name = author_info.get("name")
            if not author_name:
                last = str(author_info.get("lastname", "")).strip()
                first = str(author_info.get("firstname", "")).strip()
                if last or first:
                    author_name = f"{last}, {first}".strip()
            if not author_name or author_name == ",":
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

    def _get_or_create_lead_ids(self, article_data: Dict[str, Any]) -> List[ObjectId]:
        """
        Get or create lead records for all authors of an article.

        Args:
            article_data: The standardized dictionary of the article being processed.

        Returns:
            List of lead ObjectIds for all authors.
        """
        lead_ids = []

        for author_info in article_data.get("authors", []):
            # Extract author name
            author_name = author_info.get("name")
            if not author_name:
                last = str(author_info.get("lastname", "")).strip()
                first = str(author_info.get("firstname", "")).strip()
                if last or first:
                    author_name = f"{first} {last}".strip()

            if not author_name or author_name.strip() == "":
                continue

            try:
                # Check if lead exists for this author
                existing_lead = self.db["researchers"].find_one({"name": author_name})

                if existing_lead:
                    lead_ids.append(existing_lead["_id"])
                else:
                    # Create new lead for this author
                    lead_doc = {
                        "name": author_name,
                        "source": "papers",
                        "affiliation": author_info.get("affiliation"),
                        "status": "pending",
                        "publications": [],
                    }
                    result = self.db["researchers"].insert_one(lead_doc)
                    lead_ids.append(result.inserted_id)
                    self.logger.debug(f"Created new lead for author: {author_name}")

            except Exception as e:
                self.logger.error(f"Error creating lead for author {author_name}: {e}")

        return lead_ids

    def scrape_entry(self, entry: Dict[str, Any]) -> bool:
        """
        Processes a single existing entry from the database.

        This method is not implemented for the `ArxivScraper` because its primary
        function is to fetch new articles based on a query, rather than updating
        existing ones.

        Args:
            entry: A document entry from the database.

        Returns:
            Always returns False as this functionality is not supported.
        """
        self.logger.debug(
            f"scrape_entry called for {entry.get('_id')} but not implemented for ArXiv scraper"
        )
        return False


if __name__ == "__main__":
    """Standalone execution for testing."""
    logging_setup.setup_logging(level=logging.INFO)

    logger.info("Starting ArXiv scraper in standalone mode")
    scraper = ArxivScraper()

    result = scraper.fetch_and_store_publications()
    logger.info(f"Scraping completed with result: {result}")
