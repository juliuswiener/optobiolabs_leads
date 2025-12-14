"""
A scraper for fetching and processing biomedical research articles from Europe PMC.

This module provides the `EuropePMCScraper` class, which is a specialized implementation
of the `ScraperBase`. It is designed to interact with the Europe PMC RESTful API,
which provides access to over 33 million publications from various sources including
PubMed, Agricola, EPO, and NICE.

The scraper handles the RESTful API calls to fetch article metadata and transforms
the JSON responses into the application's standardized article format.
"""

import json
import logging
import time
import uuid
from typing import Any, Dict, List, Optional

import requests
import re
from datetime import datetime, timedelta
from bson import ObjectId

from scrapers.scraper_base import ScraperBase, ScraperConfigError
from shared import logging_setup
from shared.logging_setup import (
    log_with_context,
)
from shared.relationship_handler import create_coauthor_relationships

logger = logging.getLogger(__name__)


class EuropePMCScraper(ScraperBase):
    """
    Implements a scraper for fetching and storing publication data from Europe PMC.

    This class uses the Europe PMC RESTful API to search and retrieve publication data.
    It manages the entire workflow, from constructing search queries to parsing
    the resulting JSON and storing the data in a standardized format.
    """

    def __init__(self, runtime_params: Dict[str, Any] = None):
        """
        Initializes the EuropePMCScraper.

        This sets up the scraper by calling the base class constructor, applying
        runtime parameters, loading Europe PMC-specific configuration, and configuring
        the API endpoint.

        Args:
            runtime_params: An optional dictionary of parameters that can override
                the default configuration at runtime (e.g., `maxResult`, `query`).
        """
        # Initialize base class
        super().__init__(scraper_name="EuropePMCScraper", config_section="europe_pmc")

        # Apply runtime parameters if provided
        if runtime_params:
            self.config = self.validate_and_apply_runtime_params(runtime_params)

        # Setup Europe PMC-specific configuration
        self._setup_europe_pmc_config()

        # Configure API endpoint
        self._configure_api()

        # Log final configuration
        self._log_configuration_summary()

        # Pagination state
        # - Europe PMC responses provide a 'nextPageUrl' which we should prefer over
        #   page numbers to avoid sources that ignore or repeat 'page' params.
        # - Fallback to page counter only if 'nextPageUrl' is unavailable.
        self._europe_pmc_page = 1  # 1-based fallback
        self._europe_pmc_next_url: Optional[str] = None
        self._last_query: Optional[str] = None

    def _setup_europe_pmc_config(self):
        """
        Loads and validates the Europe PMC-specific configuration from the loaded settings.

        This method extracts parameters like the search query, max results, and article
        age limits from the main config dictionary.

        Raises:
            ScraperConfigError: If the configuration setup fails.
        """
        try:
            # Extract configuration values
            self.europe_pmc_query_keyword = self.config.get("query", "optogenetics")
            self.max_results = self.config.get("max_results", 10)
            self.max_age_months = self.config.get("max_age_months", 12)
            self.result_type = self.config.get(
                "result_type", "lite"
            )  # lite, core, idlist

        except Exception as e:
            raise ScraperConfigError(
                f"Failed to setup Europe PMC configuration: {e}", self.scraper_name
            )

    def _configure_api(self):
        """
        Configures the Europe PMC API endpoint and settings.

        Sets up the base URL for the Europe PMC RESTful API and configures
        request headers and parameters.
        """
        self.api_base_url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": "Research-Pipeline-Scraper/1.0",
                "Accept": "application/json",
            }
        )

    def _validate_runtime_parameters(
        self, runtime_params: Dict[str, Any], config: Dict[str, Any]
    ) -> List[str]:
        """
        Validates runtime parameters specific to the EuropePMCScraper.

        This method checks for parameters like `max_results`, `max_age_months`, `query`,
        and `result_type`, validates their types and values, and applies them to the scraper's
        configuration if they are valid.

        Args:
            runtime_params: The dictionary of runtime parameters to validate.
            config: The scraper's configuration dictionary, which will be updated.

        Returns:
            A list of strings summarizing the validation results for logging.
        """
        results = []

        # Validate max_results parameter
        if "max_results" in runtime_params:
            try:
                max_result_int = int(runtime_params["max_results"])
                if 1 <= max_result_int <= 10000:
                    config["max_results"] = max_result_int
                    results.append(f"✓ max_results: {max_result_int} (valid, applied)")
                else:
                    results.append(
                        f"✗ max_results: {runtime_params['max_results']} (invalid - must be integer 1-10000)"
                    )
            except (ValueError, TypeError):
                results.append(
                    f"✗ max_results: {runtime_params['max_results']} (invalid - must be integer 1-10000)"
                )

        # Validate max_age_months parameter
        if "max_age_months" in runtime_params:
            try:
                max_age_int = int(runtime_params["max_age_months"])
                if 0 <= max_age_int <= 120:
                    config["max_age_months"] = max_age_int
                    results.append(f"✓ max_age_months: {max_age_int} (valid, applied)")
                else:
                    results.append(
                        f"✗ max_age_months: {runtime_params['max_age_months']} (invalid - must be integer 0-120)"
                    )
            except (ValueError, TypeError):
                results.append(
                    f"✗ max_age_months: {runtime_params['max_age_months']} (invalid - must be integer 0-120)"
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

        # Validate result_type parameter
        if "result_type" in runtime_params:
            result_type = runtime_params["result_type"]
            valid_types = ["idlist", "lite", "core"]
            if result_type in valid_types:
                config["result_type"] = result_type
                results.append(f"✓ result_type: '{result_type}' (valid, applied)")
            else:
                results.append(
                    f"✗ result_type: '{result_type}' (invalid - must be one of {valid_types})"
                )

        return results

    def _log_configuration_summary(self):
        """Logs a summary of the scraper's final configuration after initialization."""
        self.logger.debug("=== EUROPE PMC SCRAPER READY ===")
        self.logger.debug(
            f"Configuration: maxResult={self.max_results}, maxAgeMonth={self.max_age_months}, "
            f"query='{self.europe_pmc_query_keyword}', result_type='{self.result_type}'"
        )

    def _parse_date(self, date_str: str) -> Optional[str]:
        """
        Parses date strings from Europe PMC into standard ISO format.

        Args:
            date_str: Date string from Europe PMC API

        Returns:
            Date string in "YYYY-MM-DD" format, or None if parsing fails
        """
        if not date_str:
            return None

        try:
            s = str(date_str).strip()
            if not s:
                return None
            # Common forms: YYYY-MM-DD, YYYY/MM/DD, YYYY Mon DD, YYYY-MM, YYYY, Mon YYYY
            # Normalize separators
            s_norm = s.replace("/", "-")
            if len(s_norm) >= 10 and s_norm[4] == "-" and s_norm[7] in ("-", " "):
                # YYYY-MM-DD or YYYY-MM DD
                return s_norm[:10].replace(" ", "-")
            # Named month formats
            parts = s.replace(",", "").split()
            month_map = {
                "jan": "01",
                "feb": "02",
                "mar": "03",
                "apr": "04",
                "may": "05",
                "jun": "06",
                "jul": "07",
                "aug": "08",
                "sep": "09",
                "sept": "09",
                "oct": "10",
                "nov": "11",
                "dec": "12",
            }
            if len(parts) == 3 and parts[0].isdigit():
                # YYYY Mon DD
                year, mon, day = parts[0], parts[1].lower(), parts[2]
                mm = month_map.get(mon[:3]) or mon.zfill(2)
                dd = day.zfill(2)
                if len(year) == 4 and mm.isdigit() and dd.isdigit():
                    return f"{year}-{mm}-{dd}"
            if len(parts) == 2:
                # Mon YYYY or YYYY Mon
                if parts[0].isalpha() and parts[1].isdigit():
                    mm = month_map.get(parts[0].lower()[:3])
                    if mm:
                        return f"{parts[1]}-{mm}-01"
                if parts[0].isdigit() and parts[1].isalpha():
                    mm = month_map.get(parts[1].lower()[:3])
                    if mm:
                        return f"{parts[0]}-{mm}-01"
            if len(s) == 7 and s[4] == "-":
                # YYYY-MM
                return f"{s[:4]}-{s[5:7]}-01"
            if len(s) == 4 and s.isdigit():
                # YYYY
                return f"{s}-01-01"
            return None
        except Exception:
            return None

    def _parse_authors(self, author_list) -> List[Dict[str, Any]]:
        """
        Parses author information from Europe PMC response.

        Args:
            author_list: List of author dictionaries from Europe PMC API

        Returns:
            List of standardized author dictionaries
        """
        authors = []

        if not author_list:
            return authors

        # Unwrap container shapes
        if isinstance(author_list, dict):
            author_iter = author_list.get("author") or author_list.get("authors") or []
        else:
            author_iter = author_list

        if not isinstance(author_iter, list):
            author_iter = [author_iter] if author_iter else []

        for author in author_iter:
            if not isinstance(author, dict):
                continue

            # Extract author information
            author_info = {
                "lastname": str(author.get("lastName", "")).strip(),
                "firstname": str(author.get("firstName", "")).strip(),
                "initials": str(author.get("initials", "")).strip(),
                "affiliation": (
                    str(author.get("affiliation", "")).strip()
                    if author.get("affiliation")
                    else (
                        str(author.get("authorAffiliation", "")).strip()
                        if author.get("authorAffiliation")
                        else None
                    )
                ),
                "equal_contrib": False,  # Europe PMC doesn't typically provide this info
            }

            # Clean up empty names
            if author_info["lastname"] or author_info["firstname"]:
                authors.append(author_info)

        return authors

    def _parse_abstract(self, abstract_node) -> str:
        """
        Parses abstract text from Europe PMC response.

        Args:
            abstract_node: Abstract text or structure from Europe PMC API

        Returns:
            Cleaned abstract text
        """
        if not abstract_node:
            return ""
        # Some responses use 'abstractText' with possible list/dict shapes
        try:
            if isinstance(abstract_node, str):
                return abstract_node.strip()
            if isinstance(abstract_node, dict):
                if abstract_node.get("abstractText"):
                    node = abstract_node.get("abstractText")
                    if isinstance(node, list):
                        return " ".join([str(x).strip() for x in node if x])
                    return str(node).strip()
                # Some shapes put it under 'text'
                if abstract_node.get("text"):
                    return str(abstract_node.get("text")).strip()
            if isinstance(abstract_node, list):
                return " ".join([str(x).strip() for x in abstract_node if x])
        except Exception:
            pass
        return str(abstract_node).strip()

    def _parse_keywords(self, keyword_list) -> List[Dict[str, Any]]:
        """
        Parses keywords from Europe PMC response.

        Args:
            keyword_list: List of keyword dictionaries from Europe PMC API

        Returns:
            List of standardized keyword dictionaries
        """
        keywords = []

        if not keyword_list:
            return keywords

        # Unwrap container
        if isinstance(keyword_list, dict):
            kw_iter = keyword_list.get("keyword") or keyword_list.get("keywords") or []
        else:
            kw_iter = keyword_list

        if isinstance(kw_iter, str):
            # Split on common delimiters
            parts = [p.strip() for p in re.split(r"[;,|]", kw_iter) if p and p.strip()]
            for text in parts:
                keywords.append({"text": text, "major_topic": False})
            return keywords

        if not isinstance(kw_iter, list):
            kw_iter = [kw_iter] if kw_iter else []

        for keyword in kw_iter:
            if isinstance(keyword, dict):
                text = str(keyword.get("keyword", "")).strip()
                if text:
                    keywords.append({"text": text, "major_topic": False})
            elif isinstance(keyword, str):
                text = str(keyword).strip()
                if text:
                    keywords.append({"text": text, "major_topic": False})

        return keywords

    def _parse_mesh_headings(self, mesh_list) -> List[Dict[str, Any]]:
        """
        Parses MeSH headings from Europe PMC response.

        Args:
            mesh_list: List of MeSH dictionaries from Europe PMC API

        Returns:
            List of standardized MeSH dictionaries
        """
        mesh_headings = []

        if not mesh_list:
            return mesh_headings

        # Unwrap container
        if isinstance(mesh_list, dict):
            m_iter = mesh_list.get("meshHeading") or mesh_list.get("mesh") or []
        else:
            m_iter = mesh_list

        if not isinstance(m_iter, list):
            m_iter = [m_iter] if m_iter else []

        for mesh in m_iter:
            if isinstance(mesh, dict):
                descriptor_name = str(mesh.get("descriptorName", "")).strip()
                if descriptor_name:
                    mesh_headings.append(
                        {
                            "descriptor_name": descriptor_name,
                            "descriptor_major_topic": False,  # Europe PMC doesn't typically provide this
                            "qualifiers": (
                                [q.strip() for q in mesh.get("qualifierName", [])]
                                if isinstance(mesh.get("qualifierName"), list)
                                else (
                                    [str(mesh.get("qualifierName")).strip()]
                                    if mesh.get("qualifierName")
                                    else None
                                )
                            ),
                        }
                    )

        return mesh_headings

    def _parse_publication_types(self, pub_type_list) -> List[str]:
        """
        Parses publication types from Europe PMC response.

        Args:
            pub_type_list: List of publication type strings from Europe PMC API

        Returns:
            List of publication type strings
        """
        if not pub_type_list:
            return []

        # Accept list, dict, or delimited string
        if isinstance(pub_type_list, dict):
            values = pub_type_list.get("pubType") or pub_type_list.get("types") or []
        else:
            values = pub_type_list

        import re

        cleaned: List[str] = []
        if isinstance(values, str):
            parts = [p.strip() for p in re.split(r"[;,|]", values) if p and p.strip()]
            cleaned.extend(parts)
        else:
            if not isinstance(values, list):
                values = [values] if values else []
            for pt in values:
                if not pt:
                    continue
                if isinstance(pt, str):
                    cleaned.append(pt.strip())
                else:
                    cleaned.append(str(pt).strip())
        # Normalize casing lightly (capitalize each word)
        norm = []
        for x in cleaned:
            words = [w.capitalize() if w.isalpha() else w for w in x.split()]
            norm.append(" ".join(words))
        return norm

    def _parse_article_ids(self, article_ids: List[Dict[str, Any]]) -> Dict[str, str]:
        """
        Parses article IDs from Europe PMC response.

        Args:
            article_ids: List of article ID dictionaries from Europe PMC API

        Returns:
            Dictionary mapping ID types to values
        """
        ids = {}

        if not article_ids:
            return ids

        for article_id in article_ids:
            if isinstance(article_id, dict):
                id_type = str(article_id.get("idType", "")).strip()
                id_value = str(article_id.get("id", "")).strip()
                if id_type and id_value:
                    ids[id_type.lower()] = id_value

        return ids

    def _article_to_dict(self, article_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transforms a raw article record from Europe PMC (as a dict) into the application's standard format.

        This is the core parsing method for the scraper. It navigates the structure
        of the Europe PMC JSON response and extracts all relevant metadata.

        Args:
            article_data: A dictionary representing a single article from Europe PMC API.

        Returns:
            A dictionary containing the article's data in the application's standard format.
        """
        # Extract basic article information
        article_id = str(article_data.get("id", "")).strip()
        article_type = "europe_pmc"

        # Build base article data
        article_dict = {
            "_id": f"europe_pmc_{article_id}",
            "article_type": article_type,
            "europe_pmc_id": article_id,
            "title": str(article_data.get("title", "")).strip(),
            "journal": str(article_data.get("journalTitle", "")).strip(),
            "iso_abbreviation": str(
                article_data.get("isoAbbreviation")
                or (article_data.get("journalInfo", {}) or {})
                .get("journal", {})
                .get("isoAbbreviation", "")
                or (article_data.get("journalInfo", {}) or {})
                .get("journal", {})
                .get("ISOAbbreviation", "")
                or ""
            ).strip(),
            "issn": str(
                article_data.get("issn")
                or (article_data.get("journalInfo", {}) or {})
                .get("journal", {})
                .get("issn", "")
                or (article_data.get("journalInfo", {}) or {})
                .get("journal", {})
                .get("eIssn", "")
                or ""
            ).strip(),
            "publication_date": (
                self._parse_date(
                    article_data.get("firstPublicationDate")
                    or article_data.get("epubDate")
                    or article_data.get("pubDate")
                    or (
                        f"{(article_data.get('journalInfo') or {}).get('yearOfPublication', '')}-"
                        f"{(article_data.get('journalInfo') or {}).get('monthOfPublication', '')}-"
                        f"{(article_data.get('journalInfo') or {}).get('dayOfPublication', '')}"
                    ).strip("-")
                )
            ),
            "doi": str(article_data.get("doi", "")).strip()
            if article_data.get("doi")
            else None,
            "pmc_id": str(article_data.get("pmcid", "")).strip()
            if article_data.get("pmcid")
            else None,
            "abstract": self._parse_abstract(
                article_data.get("abstract")
                or article_data.get("abstractText")
                or article_data.get("coredata", {}).get("dc:description")
            ),
            "structured_abstract": None,
            "authors": self._parse_authors(article_data.get("authorList", [])),
            "keywords": self._parse_keywords(article_data.get("keywordList", [])),
            "publication_types": self._parse_publication_types(
                article_data.get("pubTypeList") or article_data.get("pubType", [])
            ),
            "mesh_headings": self._parse_mesh_headings(
                article_data.get("meshHeadingList", [])
            ),
            "conclusions": None,
            "methods": None,
            "results": None,
            "copyrights": str(article_data.get("copyright", "")).strip()
            if article_data.get("copyright")
            else None,
        }

        # Handle full text links if available
        full_text_links = article_data.get("fullTextUrlList", [])
        if full_text_links:
            # Get the first available full text URL
            for link in full_text_links:
                if isinstance(link, dict) and link.get("url"):
                    article_dict["full_text_url"] = str(link["url"])
                    break

        # Handle article IDs
        article_ids = self._parse_article_ids(article_data.get("articleIdList", []))
        if article_ids:
            # Merge with existing IDs
            for key, value in article_ids.items():
                if not article_dict.get(key):
                    article_dict[key] = value

        return article_dict

    def fetch_articles_by_query(
        self, query: str, max_results: int
    ) -> List[Dict[str, Any]]:
        """
        Fetches and parses a list of articles from Europe PMC based on a search query.

        This method makes RESTful API calls to Europe PMC to search for articles
        and then parses the JSON response into standardized article dictionaries.

        Args:
            query: The search query string to be sent to the Europe PMC API.
            max_results: The maximum number of articles to retrieve.

        Returns:
            A list of dictionaries, where each dictionary is a parsed article. Returns
            an empty list if the API call fails or no articles are found.
        """
        operation_start_time = time.time()
        operation_id = str(uuid.uuid4())[:8]

        log_with_context(
            self.logger,
            logging.INFO,
            "Starting Europe PMC article fetch operation",
            operation="fetch_articles_by_query",
            task_id=operation_id,
            count=max_results,
        )

        self.logger.info(f"Query: '{query}', Max results: {max_results}")

        # Reset pagination pointer if query changes
        if self._last_query != query:
            self._europe_pmc_next_url = None
            self._europe_pmc_page = 1
            self._last_query = query

        # Construct API parameters (used when not following nextPageUrl)
        params = {
            "query": query,
            "resultType": self.result_type,
            "pageSize": str(max_results),
            "page": str(max(self._europe_pmc_page, 1)),
            "format": "json",
        }

        try:
            # Execute API call
            log_with_context(
                self.logger,
                logging.DEBUG,
                "Executing Europe PMC API call",
                operation="api_call",
                task_id=operation_id,
            )

            # Prefer server-provided nextPageUrl for robust pagination.
            if self._europe_pmc_next_url:
                response = self.session.get(self._europe_pmc_next_url, timeout=30)
            else:
                response = self.session.get(
                    self.api_base_url, params=params, timeout=30
                )

            # Check response status
            response.raise_for_status()

            # Parse JSON response
            data = response.json()

            # Extract articles from response

            # Handle different response formats
            if "resultList" in data and "result" in data["resultList"]:
                articles_data = data["resultList"]["result"]
            elif "result" in data:
                articles_data = data["result"]
            else:
                articles_data = []

            # Process articles
            parsed_articles = []

            for i, article_data in enumerate(articles_data):
                if isinstance(article_data, dict):
                    try:
                        parsed_article = self._article_to_dict(article_data)
                        parsed_articles.append(parsed_article)

                        # Log progress
                        if (i + 1) % 10 == 0 or (i + 1) == len(articles_data):
                            log_with_context(
                                self.logger,
                                logging.DEBUG,
                                f"Parsed {i + 1} of {len(articles_data)} articles",
                                operation="parse_articles",
                                task_id=operation_id,
                                count=i + 1,
                            )
                    except Exception as parse_error:
                        log_with_context(
                            self.logger,
                            logging.WARNING,
                            f"Failed to parse article {i + 1}",
                            operation="parse_articles",
                            task_id=operation_id,
                            error_context=str(parse_error),
                        )

            # Advance pagination state
            try:
                # Prefer nextPageUrl if present anywhere in the response
                next_url = None
                if isinstance(data, dict):
                    next_url = data.get("nextPageUrl")
                    if not next_url and isinstance(data.get("resultList"), dict):
                        next_url = data["resultList"].get("nextPageUrl")

                if next_url:
                    self._europe_pmc_next_url = (
                        next_url
                        if next_url.startswith("http")
                        else f"https://www.ebi.ac.uk{next_url}"
                    )
                elif isinstance(articles_data, list) and len(articles_data) > 0:
                    # Fallback to page counter if no nextPageUrl
                    self._europe_pmc_page += 1
                    self._europe_pmc_next_url = None
                else:
                    # No more pages
                    self._europe_pmc_next_url = None
            except Exception:
                # On any parsing issue, fallback to page increment behaviour
                try:
                    if isinstance(articles_data, list) and len(articles_data) > 0:
                        self._europe_pmc_page += 1
                except Exception:
                    pass

            # Optional client-side date filtering based on max_age_months
            try:
                apply_age_filter = (
                    isinstance(getattr(self, "max_age_months", 0), int)
                    and self.max_age_months > 0
                )
            except Exception:
                apply_age_filter = False

            if apply_age_filter:
                earliest_dt = datetime.utcnow() - timedelta(
                    days=30 * self.max_age_months
                )
                earliest_str = earliest_dt.strftime("%Y-%m-%d")
                filtered_articles = []
                for a in parsed_articles:
                    pd = a.get("publication_date")
                    if not pd:
                        filtered_articles.append(a)
                        continue
                    try:
                        ds = str(pd)[:10]
                        if ds >= earliest_str:
                            filtered_articles.append(a)
                    except Exception:
                        filtered_articles.append(a)
                parsed_articles = filtered_articles

            # Log completion
            total_duration = int((time.time() - operation_start_time) * 1000)
            log_with_context(
                self.logger,
                logging.INFO,
                "Europe PMC fetch completed successfully",
                operation="fetch_articles_by_query",
                task_id=operation_id,
                duration=total_duration,
                count=len(parsed_articles),
            )

            # Log API call
            self.log_api_call(
                query_key=query,
                request_params=params,
                response_data={
                    "count": len(parsed_articles),
                    "articles_summary": [
                        {
                            "europe_pmc_id": a.get("europe_pmc_id"),
                            "title": a.get("title"),
                        }
                        for a in parsed_articles
                    ],
                },
                successful=True,
            )

            return parsed_articles

        except requests.exceptions.RequestException as e:
            total_duration = int((time.time() - operation_start_time) * 1000)

            log_with_context(
                self.logger,
                logging.ERROR,
                "Europe PMC API call failed",
                operation="fetch_articles_by_query",
                task_id=operation_id,
                duration=total_duration,
                error_context=f"Query: '{query}', Error: {str(e)}",
            )

            self.log_api_call(
                query_key=query,
                request_params=params,
                response_data={"error": str(e), "step": "api_call"},
                successful=False,
            )

            return []
        except json.JSONDecodeError as e:
            total_duration = int((time.time() - operation_start_time) * 1000)

            log_with_context(
                self.logger,
                logging.ERROR,
                "Europe PMC API response parsing failed",
                operation="fetch_articles_by_query",
                task_id=operation_id,
                duration=total_duration,
                error_context=f"Query: '{query}', Error: {str(e)}",
            )

            self.log_api_call(
                query_key=query,
                request_params=params,
                response_data={"error": str(e), "step": "json_parse"},
                successful=False,
            )

            return []
        except Exception as e:
            total_duration = int((time.time() - operation_start_time) * 1000)

            log_with_context(
                self.logger,
                logging.ERROR,
                "Europe PMC search operation failed",
                operation="fetch_articles_by_query",
                task_id=operation_id,
                duration=total_duration,
                error_context=f"Query: '{query}', Error: {str(e)}",
            )

            self.log_api_call(
                query_key=query,
                request_params=params,
                response_data={"error": str(e), "step": "general"},
                successful=False,
            )

            return []

    def fetch_and_store_publications(self) -> Dict[str, Any]:
        """
        The main entry point for the scraper, orchestrating the full fetch-and-store process.

        This method constructs the final search query, including a date range filter
        based on the `max_age_months` configuration. It then calls `fetch_articles_by_query`
        and processes the results, storing each article and updating the associated
        author records in the database.

        Returns:
            A dictionary containing statistics about the completed scraping session.
        """
        # Fetch articles from Europe PMC
        articles = self.fetch_articles_by_query(
            self.europe_pmc_query_keyword,
            self.max_results
        )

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
          publications.
        - If the author does not exist, it creates a new author document, including
          all parsed author details (name, affiliation, etc.) and the article reference.

        Args:
            article_data: The standardized dictionary of the article being processed.

        Returns:
            The number of author records that were either created or updated.
        """
        authors_updated = 0

        for author_info in article_data.get("authors", []):
            # Use combined name format for Europe PMC authors
            author_name = f"{author_info.get('lastname', '')}, {author_info.get('firstname', '')}".strip()
            if not author_name or author_name == ",":
                continue

            try:
                article_ref = {
                    "article_mongo_id": article_data["_id"],
                    "europe_pmc_id": article_data.get("europe_pmc_id"),
                    "pubmed_id": None,  # Europe PMC doesn't have PubMed IDs
                    "arxiv_id": None,  # Europe PMC doesn't have ArXiv IDs
                    "title": article_data.get("title"),
                    "type": "europe_pmc",
                    "publication_date": article_data.get("publication_date"),
                }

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
                            {"$push": {"publications": article_ref}},
                        )
                        authors_updated += 1
                else:
                    # Create new author document with Europe PMC-specific details
                    author_doc = {
                        "name": author_name,
                        **author_info,  # Include lastname, firstname, initials, affiliation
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

        This method is not implemented for the `EuropePMCScraper` because its primary
        function is to fetch new articles based on a query, rather than updating
        existing ones.

        Args:
            entry: A document entry from the database.

        Returns:
            Always returns False as this functionality is not supported.
        """
        self.logger.debug(
            f"scrape_entry called for {entry.get('_id')} but not implemented for Europe PMC scraper"
        )
        return False


if __name__ == "__main__":
    """Standalone execution for testing."""
    logging_setup.setup_logging(level=logging.INFO)

    logger.info("Starting Europe PMC scraper in standalone mode")
    scraper = EuropePMCScraper()

    result = scraper.fetch_and_store_publications()
    logger.info(f"Scraping completed with result: {result}")
