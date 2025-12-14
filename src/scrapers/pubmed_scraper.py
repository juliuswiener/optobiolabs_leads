"""
A scraper for fetching and processing biomedical research articles from PubMed.

This module provides the `PubMedScraper` class, which is a specialized implementation
of the `ScraperBase`. It is designed to interact with the NCBI Entrez API, which is
the official gateway for accessing PubMed data. The scraper handles the two-step
process required by Entrez: first, using `ESearch` to find PubMed IDs (PMIDs) that
match a query, and second, using `EFetch` to retrieve the full data for those PMIDs.

The class includes detailed parsing logic to transform the complex XML structure of
PubMed records into the application's standardized article format. It extracts a
wide range of metadata, including authors, affiliations, abstracts (both plain and
structured), MeSH headings, keywords, and publication types.
"""

import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from Bio import Entrez
from Bio.Entrez.Parser import StringElement
from bson import ObjectId

from scrapers.scraper_base import ScraperBase, ScraperConfigError
from shared import logging_setup
from shared.logging_setup import (
    log_with_context,
)
from shared.relationship_handler import create_coauthor_relationships

logger = logging.getLogger(__name__)


class PubMedScraper(ScraperBase):
    """
    Implements a scraper for fetching and storing publication data from PubMed.

    This class uses the `Bio.Entrez` library to communicate with the NCBI API.
    It manages the entire workflow, from constructing search queries to parsing
    the resulting XML and storing the data in a standardized format.
    """

    def __init__(self, runtime_params: Dict[str, Any] = None):
        """
        Initializes the PubMedScraper.

        This sets up the scraper by calling the base class constructor, applying
        runtime parameters, loading PubMed-specific configuration, and configuring
        the `Bio.Entrez` library with the required email and API key.

        Args:
            runtime_params: An optional dictionary of parameters that can override
                the default configuration at runtime (e.g., `maxResult`, `query`).
        """
        # Initialize base class
        super().__init__(scraper_name="PubMedScraper", config_section="pubmed")

        # Apply runtime parameters if provided
        if runtime_params:
            self.config = self.validate_and_apply_runtime_params(runtime_params)

        # Setup PubMed-specific configuration
        self._setup_pubmed_config()

        # Configure Entrez
        self._configure_entrez()

        # Log final configuration
        self._log_configuration_summary()

        # Pagination state: retstart offset between batches
        self._pubmed_retstart = 0

    def _setup_pubmed_config(self):
        """
        Loads and validates the PubMed-specific configuration from the loaded settings.

        This method extracts parameters like the search query, max results, and article
        age limits from the main config dictionary. It also retrieves the necessary
        Entrez credentials (email and API key).

        Raises:
            ScraperConfigError: If the configuration setup fails.
        """
        try:
            # Extract configuration values
            self.pubmed_query_keyword = self.config.get("query", "optogenetics")
            self.max_results = self.config.get("max_results", 10)
            self.max_age_months = self.config.get("max_age_months", 12)

            # Get email and API key from config/environment
            # The ConfigManager flattens PUBMED_API_KEY into config["pubmed_api_key"].
            # Fall back to legacy nested location and to environment variables.
            import os

            self.email = self.config.get("email", "your_email@example.com")
            self.api_key = (
                self.config.get("pubmed_api_key")
                or self.config.get("env", {}).get("pubmed_api_key")
                or os.getenv("PUBMED_API_KEY")
            )

        except Exception as e:
            raise ScraperConfigError(
                f"Failed to setup PubMed configuration: {e}", self.scraper_name
            )

    def _configure_entrez(self):
        """
        Configures the global `Bio.Entrez` settings with an email and API key.

        NCBI requires an email address for all API users. An API key is optional but
        highly recommended as it provides a higher rate limit. This method sets these
        values and logs warnings if they are missing or using default placeholders.
        """
        Entrez.email = self.email
        Entrez.api_key = self.api_key

        # Validate configuration
        if self.email == "your_email@example.com":
            self.logger.warning(
                "Using default placeholder email for PubMed. "
                "Please update email in config. Required by Entrez."
            )

        if self.api_key:
            self.logger.info(
                f"Using PubMed API Key: {self.api_key[:4]}...{self.api_key[-4:]}"
            )
        else:
            self.logger.warning(
                "No PubMed API Key provided. Rate limits will be lower."
            )

    def _validate_runtime_parameters(
        self, runtime_params: Dict[str, Any], config: Dict[str, Any]
    ) -> List[str]:
        """
        Validates runtime parameters specific to the PubMedScraper.

        This method checks for parameters like `max_results`, `max_age_months`, and `query`,
        validates their types and values, and applies them to the scraper's
        configuration if they are valid. Also supports legacy parameter names
        (`maxResult`, `maxAgeMonth`) for backward compatibility.

        Args:
            runtime_params: The dictionary of runtime parameters to validate.
            config: The scraper's configuration dictionary, which will be updated.

        Returns:
            A list of strings summarizing the validation results for logging.
        """
        results = []

        # Validate max_results parameter (preferred) or maxResult (legacy)
        max_result_value = None
        max_result_param_name = None

        if "max_results" in runtime_params:
            max_result_value = runtime_params["max_results"]
            max_result_param_name = "max_results"
        elif "maxResult" in runtime_params:
            max_result_value = runtime_params["maxResult"]
            max_result_param_name = "maxResult"

        if max_result_value is not None:
            try:
                max_result_int = int(max_result_value)
                if 1 <= max_result_int <= 10000:
                    config["max_results"] = max_result_int
                    results.append(
                        f"✓ {max_result_param_name}: {max_result_int} (valid, applied)"
                    )
                else:
                    results.append(
                        f"✗ {max_result_param_name}: {max_result_value} (invalid - must be integer 1-10000)"
                    )
            except (ValueError, TypeError):
                results.append(
                    f"✗ {max_result_param_name}: {max_result_value} (invalid - must be integer 1-10000)"
                )

        # Validate max_age_months parameter (preferred) or maxAgeMonth (legacy)
        max_age_value = None
        max_age_param_name = None

        if "max_age_months" in runtime_params:
            max_age_value = runtime_params["max_age_months"]
            max_age_param_name = "max_age_months"
        elif "maxAgeMonth" in runtime_params:
            max_age_value = runtime_params["maxAgeMonth"]
            max_age_param_name = "maxAgeMonth"

        if max_age_value is not None:
            try:
                max_age_int = int(max_age_value)
                if 1 <= max_age_int <= 120:
                    config["max_age_months"] = max_age_int
                    results.append(
                        f"✓ {max_age_param_name}: {max_age_int} (valid, applied)"
                    )
                else:
                    results.append(
                        f"✗ {max_age_param_name}: {max_age_value} (invalid - must be integer 1-120)"
                    )
            except (ValueError, TypeError):
                results.append(
                    f"✗ {max_age_param_name}: {max_age_value} (invalid - must be integer 1-120)"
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

        # Accept optional date_range parameter (e.g., '2020:2023' or '2020-01:2023-12')
        if "date_range" in runtime_params:
            dr = runtime_params.get("date_range")
            if isinstance(dr, str) and dr.strip():
                config["date_range"] = dr.strip()
                results.append(f"✓ date_range: '{dr.strip()}' (accepted)")
            elif dr is None:
                # Allow clearing it
                config.pop("date_range", None)
                results.append("✓ date_range: cleared")
            else:
                results.append(
                    f"✗ date_range: '{dr}' (ignored - must be string like 'YYYY:YYYY')"
                )

        return results

    def _log_configuration_summary(self):
        """Logs a summary of the scraper's final configuration after initialization."""
        self.logger.debug("=== PUBMED SCRAPER READY ===")
        self.logger.debug(
            f"Configuration: maxResult={self.max_results}, maxAgeMonth={self.max_age_months}, "
            f"query='{self.pubmed_query_keyword}'"
        )

        if self.api_key:
            self.logger.debug(
                f"API key configured: {self.api_key[:4]}...{self.api_key[-4:]}"
            )
        else:
            self.logger.warning(
                "No PubMed API Key provided. Rate limits will be lower."
            )

    def _parse_pubdate(self, pubdate_node: Dict[str, Any]) -> Optional[str]:
        """
        Parses the complex `PubDate` node from a PubMed record into an ISO date string.

        The `PubDate` can come in several formats (e.g., with month names, just a year).
        This helper method attempts to robustly parse these variations into a
        standard "YYYY-MM-DD" format.

        Args:
            pubdate_node: The `PubDate` dictionary from the parsed PubMed XML.

        Returns:
            A date string in "YYYY-MM-DD" format, or None if parsing is not possible.
        """
        if not isinstance(pubdate_node, dict):
            return None

        try:
            year = str(pubdate_node.get("Year", ""))
            if not year:
                # Try to parse from MedlineDate
                medline_date = str(pubdate_node.get("MedlineDate", ""))
                if medline_date:
                    year_match = medline_date.split(" ")[0][:4]
                    if len(year_match) == 4 and year_match.isdigit():
                        return f"{year_match}-01-01"
                return None

            month_str = str(pubdate_node.get("Month", "01"))
            day_str = str(pubdate_node.get("Day", "01"))

            # Map month names to numbers
            month_map = {
                "Jan": "01",
                "Feb": "02",
                "Mar": "03",
                "Apr": "04",
                "May": "05",
                "Jun": "06",
                "Jul": "07",
                "Aug": "08",
                "Sep": "09",
                "Oct": "10",
                "Nov": "11",
                "Dec": "12",
            }
            month = month_map.get(month_str, month_str)

            return f"{year}-{month.zfill(2)}-{day_str.zfill(2)}"

        except Exception:
            return None

    def _article_to_dict(self, article_xml_dict: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transforms a raw article record from PubMed (as a dict) into the application's standard format.

        This is the core parsing method for the scraper. It navigates the complex,
        nested structure of the parsed XML from PubMed and extracts all relevant
        metadata. It calls several helper methods (`_process_abstract`, `_process_authors`, etc.)
        to handle specific parts of the record.

        Args:
            article_xml_dict: A dictionary representing a single article, parsed from
                the Entrez API's XML response.

        Returns:
            A dictionary containing the article's data in the application's standard format.
        """
        medline_citation = article_xml_dict.get("MedlineCitation", {})
        pubmed_data = article_xml_dict.get("PubmedData", {})

        # Extract article information
        article_node = medline_citation.get("Article")
        if isinstance(article_node, list) and article_node:
            article_info = article_node[0]
        elif isinstance(article_node, dict):
            article_info = article_node
        else:
            article_info = {}

        # Extract journal and publication info
        journal_info = article_info.get("Journal", {}) if article_info else {}
        journal_issue = journal_info.get("JournalIssue", {}) if journal_info else {}
        pub_date_node = journal_issue.get("PubDate", {}) if journal_issue else {}
        abstract_node = article_info.get("Abstract", {}) if article_info else {}

        # Build base article data
        article_data = {
            "_id": f"pubmed_{str(medline_citation.get('PMID', ''))}",
            "article_type": "pubmed",
            "pubmed_id": str(medline_citation.get("PMID", "")),
            "title": (
                str(article_info.get("ArticleTitle", "")).strip()
                if article_info
                else ""
            ),
            "journal": str(journal_info.get("Title", "")),
            "iso_abbreviation": str(journal_info.get("ISOAbbreviation", "")),
            "issn": str(journal_info.get("ISSN", "")),
            "publication_date": self._parse_pubdate(pub_date_node),
            "doi": None,
            "pmc_id": None,
            "abstract": None,
            "structured_abstract": {},
            "authors": [],
            "keywords": [],
            "publication_types": [],
            "mesh_headings": [],
            "conclusions": None,
            "methods": None,
            "results": None,
            "copyrights": (
                str(abstract_node.get("CopyrightInformation", ""))
                if abstract_node
                else None
            ),
        }

        # Process abstract
        self._process_abstract(abstract_node, article_data)

        # Process authors
        self._process_authors(article_info, article_data)

        # Process keywords
        self._process_keywords(medline_citation, article_data)

        # Process article IDs (DOI, PMC)
        self._process_article_ids(pubmed_data, article_data)

        # Process publication types
        self._process_publication_types(article_info, article_data)

        # Process MeSH headings
        self._process_mesh_headings(medline_citation, article_data)

        return article_data

    def _parse_date_range(self, date_range: str) -> Optional[Dict[str, str]]:
        """
        Parse a date_range string like 'YYYY:YYYY', 'YYYY-MM:YYYY-MM', or
        'YYYY-MM-DD:YYYY-MM-DD' into ESearch mindate/maxdate strings.
        """
        if not date_range or not isinstance(date_range, str):
            return None
        s = date_range.strip()
        if ":" not in s:
            return None
        start, end = [p.strip() for p in s.split(":", 1)]

        def to_full(d: str, is_start: bool) -> Optional[str]:
            if not d:
                return None
            parts = d.split("-")
            try:
                if len(parts) == 1 and len(parts[0]) == 4:
                    return f"{parts[0]}/01/01" if is_start else f"{parts[0]}/12/31"
                if len(parts) == 2:
                    y, m = parts[0], parts[1].zfill(2)
                    return f"{y}/{m}/01" if is_start else f"{y}/{m}/31"
                if len(parts) == 3:
                    y, m, d2 = parts[0], parts[1].zfill(2), parts[2].zfill(2)
                    return f"{y}/{m}/{d2}"
            except Exception:
                return None
            return None

        mindate = to_full(start, True)
        maxdate = to_full(end, False)
        if mindate and maxdate:
            return {"mindate": mindate, "maxdate": maxdate}
        return None

    def _process_abstract(
        self, abstract_node: Dict[str, Any], article_data: Dict[str, Any]
    ):
        """
        Parses the abstract from a PubMed record, handling both plain and structured formats.

        It extracts the full abstract text and also identifies labeled sections
        (e.g., OBJECTIVE, METHODS, RESULTS, CONCLUSIONS) to populate the
        `structured_abstract` field.

        Args:
            abstract_node: The 'Abstract' dictionary from the parsed article XML.
            article_data: The standardized article dictionary to be populated.
        """
        if not isinstance(abstract_node, dict) or "AbstractText" not in abstract_node:
            return

        abstract_texts = abstract_node["AbstractText"]
        if not isinstance(abstract_texts, list):
            abstract_texts = [abstract_texts]

        full_abstract_parts = []

        for text_node in abstract_texts:
            # Extract text content
            if isinstance(text_node, (StringElement, str)):
                text_content = str(text_node).strip()
            elif isinstance(text_node, dict) and "#text" in text_node:
                text_content = str(text_node["#text"]).strip()
            else:
                continue

            if text_content:
                full_abstract_parts.append(text_content)

            # Extract labels for structured abstract
            label = ""
            nlm_category = ""
            try:
                if hasattr(text_node, "attributes") and hasattr(
                    text_node.attributes, "get"
                ):
                    label_raw = text_node.attributes.get("Label", "")
                    nlm_category_raw = text_node.attributes.get("NlmCategory", "")
                    label = str(label_raw).lower() if label_raw else ""
                    nlm_category = str(nlm_category_raw).lower() if nlm_category_raw else ""
                elif isinstance(text_node, dict):
                    label_raw = text_node.get("Label", "")
                    nlm_category_raw = text_node.get("NlmCategory", "")
                    label = str(label_raw).lower() if label_raw else ""
                    nlm_category = str(nlm_category_raw).lower() if nlm_category_raw else ""
            except (AttributeError, TypeError):
                # Fallback for unexpected Bio.Entrez types
                pass

            target_label = label if label else nlm_category

            # Map to structured sections
            if target_label in ["objective", "background"]:
                article_data["structured_abstract"]["objective"] = text_content
            elif target_label in ["method", "methods"]:
                article_data["structured_abstract"]["method"] = text_content
                article_data["methods"] = text_content
            elif target_label in ["result", "results"]:
                article_data["structured_abstract"]["result"] = text_content
                article_data["results"] = text_content
            elif target_label in ["conclusion", "conclusions"]:
                article_data["structured_abstract"]["conclusion"] = text_content
                article_data["conclusions"] = text_content

        # Set full abstract
        if full_abstract_parts:
            article_data["abstract"] = " ".join(full_abstract_parts)
        if not article_data["structured_abstract"]:
            article_data["structured_abstract"] = None

    def _process_authors(
        self, article_info: Dict[str, Any], article_data: Dict[str, Any]
    ):
        """
        Parses the author list from a PubMed record.

        It iterates through the `AuthorList`, extracting each author's name, initials,
        and affiliations.

        Args:
            article_info: The 'Article' dictionary from the parsed article XML.
            article_data: The standardized article dictionary to be populated.
        """
        if not article_info:
            return

        author_nodes = article_info.get("AuthorList", [])
        if not isinstance(author_nodes, list):
            author_nodes = [author_nodes] if author_nodes else []

        for author_node in author_nodes:
            if not isinstance(author_node, dict):
                continue

            # Extract affiliations
            affiliations = []
            affiliation_info_list = author_node.get("AffiliationInfo", [])
            if not isinstance(affiliation_info_list, list):
                affiliation_info_list = [affiliation_info_list]

            for aff_info in affiliation_info_list:
                if isinstance(aff_info, dict):
                    aff_text = str(aff_info.get("Affiliation", "")).strip()
                    if aff_text:
                        affiliations.append(aff_text)

            article_data["authors"].append(
                {
                    "lastname": str(author_node.get("LastName", "")),
                    "firstname": str(author_node.get("ForeName", "")),
                    "initials": str(author_node.get("Initials", "")),
                    "affiliation": "\n".join(affiliations) if affiliations else None,
                    "equal_contrib": (
                        author_node.attributes.get("EqualContrib", "N") == "Y"
                        if hasattr(author_node, "attributes")
                        else False
                    ),
                }
            )

    def _process_keywords(
        self, medline_citation: Dict[str, Any], article_data: Dict[str, Any]
    ):
        """
        Parses the keyword list from a PubMed record.

        It extracts all keywords and notes whether they are marked as a "MajorTopic".

        Args:
            medline_citation: The 'MedlineCitation' dictionary from the parsed article XML.
            article_data: The standardized article dictionary to be populated.
        """
        keyword_list_container = medline_citation.get("KeywordList", {})
        keyword_nodes = []

        if isinstance(keyword_list_container, dict):
            keyword_nodes = keyword_list_container.get("Keyword", [])
        elif isinstance(keyword_list_container, list):
            for item in keyword_list_container:
                if isinstance(item, dict) and "Keyword" in item:
                    k_nodes = item.get("Keyword", [])
                    if not isinstance(k_nodes, list):
                        k_nodes = [k_nodes]
                    keyword_nodes.extend(k_nodes)
                elif isinstance(item, (StringElement, str)):
                    keyword_nodes.append(item)

        if not isinstance(keyword_nodes, list):
            keyword_nodes = [keyword_nodes] if keyword_nodes else []

        for keyword_node in keyword_nodes:
            text = str(keyword_node).strip()
            major_topic = False
            if hasattr(keyword_node, "attributes"):
                major_topic = keyword_node.attributes.get("MajorTopicYN", "N") == "Y"
            if text:
                article_data["keywords"].append(
                    {"text": text, "major_topic": major_topic}
                )

    def _process_article_ids(
        self, pubmed_data: Dict[str, Any], article_data: Dict[str, Any]
    ):
        """
        Parses the list of external article identifiers (e.g., DOI, PMC ID).

        Args:
            pubmed_data: The 'PubmedData' dictionary from the parsed article XML.
            article_data: The standardized article dictionary to be populated.
        """
        article_id_list = pubmed_data.get("ArticleIdList", {})
        actual_article_ids = []

        if isinstance(article_id_list, dict):
            actual_article_ids = article_id_list.get("ArticleId", [])

        if not isinstance(actual_article_ids, list):
            actual_article_ids = [actual_article_ids] if actual_article_ids else []

        for aid_node in actual_article_ids:
            id_value = str(aid_node).strip()
            id_type = None
            if hasattr(aid_node, "attributes") and isinstance(aid_node, StringElement):
                id_type = aid_node.attributes.get("IdType", "")

            if id_type == "doi" and not article_data["doi"]:
                article_data["doi"] = id_value
            elif id_type == "pmc" and not article_data["pmc_id"]:
                article_data["pmc_id"] = id_value

    def _process_publication_types(
        self, article_info: Dict[str, Any], article_data: Dict[str, Any]
    ):
        """
        Parses the list of publication types (e.g., "Journal Article", "Review").

        Args:
            article_info: The 'Article' dictionary from the parsed article XML.
            article_data: The standardized article dictionary to be populated.
        """
        if not article_info:
            return

        pub_type_list = article_info.get("PublicationTypeList", {})
        pub_type_nodes = []

        if isinstance(pub_type_list, dict):
            pub_type_nodes = pub_type_list.get("PublicationType", [])

        if not isinstance(pub_type_nodes, list):
            pub_type_nodes = [pub_type_nodes] if pub_type_nodes else []

        for pub_type_node in pub_type_nodes:
            article_data["publication_types"].append(str(pub_type_node).strip())

    def _process_mesh_headings(
        self, medline_citation: Dict[str, Any], article_data: Dict[str, Any]
    ):
        """
        Parses the list of Medical Subject Headings (MeSH) from a PubMed record.

        MeSH headings are a controlled vocabulary used for indexing articles. This method
        extracts the descriptor and any associated qualifiers, noting which are major topics.

        Args:
            medline_citation: The 'MedlineCitation' dictionary from the parsed article XML.
            article_data: The standardized article dictionary to be populated.
        """
        mesh_heading_list = medline_citation.get("MeshHeadingList", {})
        mesh_heading_nodes = []

        if isinstance(mesh_heading_list, dict):
            mesh_heading_nodes = mesh_heading_list.get("MeshHeading", [])

        if not isinstance(mesh_heading_nodes, list):
            mesh_heading_nodes = [mesh_heading_nodes] if mesh_heading_nodes else []

        for mesh_node in mesh_heading_nodes:
            if not isinstance(mesh_node, dict):
                continue

            desc_node = mesh_node.get("DescriptorName")
            if not desc_node:
                continue

            # Process qualifiers
            qualifier_list = []
            qualifier_nodes = mesh_node.get("QualifierName", [])
            if not isinstance(qualifier_nodes, list):
                qualifier_nodes = [qualifier_nodes] if qualifier_nodes else []

            for qual_node in qualifier_nodes:
                if hasattr(qual_node, "attributes"):
                    qualifier_list.append(
                        {
                            "text": str(qual_node).strip(),
                            "major_topic": qual_node.attributes.get("MajorTopicYN", "N")
                            == "Y",
                        }
                    )

            article_data["mesh_headings"].append(
                {
                    "descriptor_name": str(desc_node).strip(),
                    "descriptor_major_topic": (
                        desc_node.attributes.get("MajorTopicYN", "N") == "Y"
                        if hasattr(desc_node, "attributes")
                        else False
                    ),
                    "qualifiers": qualifier_list if qualifier_list else None,
                }
            )

    def fetch_articles_by_query(
        self, query: str, max_results: int
    ) -> List[Dict[str, Any]]:
        """
        Fetches and parses a list of articles from PubMed based on a search query.

        This method implements the two-step Entrez workflow:
        1.  **ESearch**: Sends the query to get a list of matching PubMed IDs (PMIDs).
        2.  **EFetch**: Uses the list of PMIDs to retrieve the full XML records for each article.
        It then parses the XML and returns a list of standardized article dictionaries.

        Args:
            query: The search query string to be sent to the PubMed API.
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
            "Starting PubMed article fetch operation",
            operation="fetch_articles_by_query",
            task_id=operation_id,
            count=max_results,
        )

        self.logger.info(f"Query: '{query}', Max results: {max_results}")

        request_params_esearch = {
            "db": "pubmed",
            "term": query,
            "retmax": str(max_results),
            "retstart": str(max(self._pubmed_retstart, 0)),
            "sort": "pub+date",
            "idtype": "acc",
        }

        # Apply optional date range
        date_range = self.config.get("date_range")
        if isinstance(date_range, str) and date_range.strip():
            dr = self._parse_date_range(date_range)
            if dr:
                request_params_esearch.update(
                    {
                        "datetype": "pdat",
                        "mindate": dr["mindate"],
                        "maxdate": dr["maxdate"],
                    }
                )

        try:
            # Execute ESearch to get PMIDs
            log_with_context(
                self.logger,
                logging.DEBUG,
                "Executing PubMed ESearch API call",
                operation="esearch",
                task_id=operation_id,
            )

            handle_esearch = Entrez.esearch(**request_params_esearch)
            record_esearch = Entrez.read(handle_esearch)
            handle_esearch.close()

            # Extract PMIDs
            pmids_to_fetch = []
            if hasattr(record_esearch, "get"):
                pmids_to_fetch = record_esearch.get("IdList", [])
            elif isinstance(record_esearch, dict):
                pmids_to_fetch = record_esearch.get("IdList", [])
            else:
                pmids_to_fetch = getattr(record_esearch, "IdList", [])

            if not pmids_to_fetch:
                self.logger.info("No PMIDs found for query")
                self.log_api_call(
                    query_key=query,
                    request_params=request_params_esearch,
                    response_data={"count": 0, "articles_summary": []},
                    successful=True,
                )
                return []

            # Advance pagination offset for the next batch
            try:
                self._pubmed_retstart += len(pmids_to_fetch)
            except Exception:
                # Best-effort; don't break on unexpected types
                pass

            # Execute EFetch to get full article data
            log_with_context(
                self.logger,
                logging.INFO,
                f"Starting EFetch for {len(pmids_to_fetch)} PMIDs",
                operation="efetch",
                task_id=operation_id,
                count=len(pmids_to_fetch),
            )

            request_params_efetch = {
                "db": "pubmed",
                "id": pmids_to_fetch,
                "retmode": "xml",
            }

            handle_efetch = Entrez.efetch(**request_params_efetch)
            raw_efetch_result = Entrez.read(handle_efetch)
            handle_efetch.close()

            # Parse articles
            articles_to_process = self._extract_articles_from_efetch(raw_efetch_result)
            parsed_articles = []

            for i, article_xml in enumerate(articles_to_process):
                if isinstance(article_xml, dict):
                    try:
                        parsed_article = self._article_to_dict(article_xml)
                        parsed_articles.append(parsed_article)

                        # Log progress
                        if (i + 1) % 10 == 0 or (i + 1) == len(articles_to_process):
                            log_with_context(
                                self.logger,
                                logging.DEBUG,
                                f"Parsed {i + 1} of {len(articles_to_process)} articles",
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

            # Log completion
            total_duration = int((time.time() - operation_start_time) * 1000)
            log_with_context(
                self.logger,
                logging.INFO,
                "PubMed fetch completed successfully",
                operation="fetch_articles_by_query",
                task_id=operation_id,
                duration=total_duration,
                count=len(parsed_articles),
            )

            # Log API call
            self.log_api_call(
                query_key=query,
                request_params=request_params_esearch,
                response_data={
                    "count": len(parsed_articles),
                    "articles_summary": [
                        {"pmid": a.get("pubmed_id"), "title": a.get("title")}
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
                "PubMed search operation failed",
                operation="fetch_articles_by_query",
                task_id=operation_id,
                duration=total_duration,
                error_context=f"Query: '{query}', Error: {str(e)}",
            )

            self.log_api_call(
                query_key=query,
                request_params=request_params_esearch,
                response_data={"error": str(e), "step": "esearch/efetch/parsing"},
                successful=False,
            )

            return []

    def _extract_articles_from_efetch(
        self, raw_efetch_result: Any
    ) -> List[Dict[str, Any]]:
        """
        Safely extracts the list of article dictionaries from a raw EFetch result.

        The structure of the `Entrez.read` output can vary. This helper method
        navigates the potential structures to reliably find and return the list
        of `PubmedArticle` dictionaries.

        Args:
            raw_efetch_result: The direct output from `Entrez.read()` after an efetch call.

        Returns:
            A list of article dictionaries ready for parsing.
        """
        articles = []

        if isinstance(raw_efetch_result, list):
            articles = raw_efetch_result
        elif isinstance(raw_efetch_result, dict):
            pubmed_article_set = raw_efetch_result.get("PubmedArticleSet")
            if isinstance(pubmed_article_set, list):
                for item in pubmed_article_set:
                    if isinstance(item, dict) and "PubmedArticle" in item:
                        article_node = item.get("PubmedArticle")
                        if isinstance(article_node, list):
                            articles.extend(article_node)
                        elif isinstance(article_node, dict):
                            articles.append(article_node)
                    elif isinstance(item, dict):
                        articles.append(item)
            elif (
                isinstance(pubmed_article_set, dict)
                and "PubmedArticle" in pubmed_article_set
            ):
                article_node = pubmed_article_set.get("PubmedArticle")
                if isinstance(article_node, list):
                    articles.extend(article_node)
                elif isinstance(article_node, dict):
                    articles.append(article_node)
            elif "PubmedArticle" in raw_efetch_result:
                article_node = raw_efetch_result.get("PubmedArticle")
                if isinstance(article_node, list):
                    articles.extend(article_node)
                elif isinstance(article_node, dict):
                    articles.append(article_node)

        return articles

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
        # Fetch articles from PubMed
        articles = self.fetch_articles_by_query(
            self.pubmed_query_keyword,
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
            # Use combined name format for PubMed authors
            author_name = f"{author_info.get('lastname', '')}, {author_info.get('firstname', '')}".strip()
            if not author_name or author_name == ",":
                continue

            try:
                article_ref = {
                    "article_mongo_id": article_data["_id"],
                    "arxiv_id": None,
                    "pubmed_id": article_data.get("pubmed_id"),
                    "title": article_data.get("title"),
                    "type": "pubmed",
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
                    # Create new author document with PubMed-specific details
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

        This method is not implemented for the `PubMedScraper` because its primary
        function is to fetch new articles based on a query, rather than updating
        existing ones.

        Args:
            entry: A document entry from the database.

        Returns:
            Always returns False as this functionality is not supported.
        """
        self.logger.debug(
            f"scrape_entry called for {entry.get('_id')} but not implemented for PubMed scraper"
        )
        return False


if __name__ == "__main__":
    """Standalone execution for testing."""
    logging_setup.setup_logging(level=logging.INFO)

    logger.info("Starting PubMed scraper in standalone mode")
    scraper = PubMedScraper()

    result = scraper.fetch_and_store_publications()
    logger.info(f"Scraping completed with result: {result}")
