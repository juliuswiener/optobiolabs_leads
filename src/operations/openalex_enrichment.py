"""
OpenAlex enrichment for papers and authors.

Uses OpenAlex API to fetch comprehensive metadata including:

For Papers (Works):
- Topics (AI-generated, hierarchical classification)
- Primary topic (main research area)
- Concepts (legacy classification, being deprecated)
- Keywords (author-provided)
- MeSH terms (Medical Subject Headings for biomedical papers)
- Authorships with institutional affiliations (ROR IDs)
- Funding/grants information
- Citation counts and contexts
- Open access status and PDF availability
- Abstract inverted index
- Sustainable Development Goals (SDGs)
- Related works

For Authors:
- ORCID identifiers
- Institutional affiliations (with ROR IDs)
- Publication metrics (h-index, i10-index, citation counts)
- Works count
- Last known institution

All data is stored in separate namespaces to preserve conflicts.
LLM handles deduplication later.
"""

import logging
import time
from typing import Dict, List, Any, Optional
import requests

logger = logging.getLogger(__name__)


class OpenAlexEnricher:
    """Enrich papers and authors with OpenAlex data."""

    BASE_URL = "https://api.openalex.org"

    def __init__(self, email: Optional[str] = None, api_key: Optional[str] = None):
        """
        Initialize OpenAlex enricher.

        Args:
            email: Your email (gets you into polite pool with 10 req/sec)
            api_key: Your OpenAlex API key (for premium/higher rate limits)
        """
        self.email = email
        self.api_key = api_key
        self.session = requests.Session()

        # Rate limits:
        # - With API key: Higher rate limits (depends on your plan)
        # - Polite pool (email): 10 req/sec
        # - Without email: 1 req/sec
        if api_key:
            self.rate_limit = 0.05  # ~20 req/sec with API key
        elif email:
            self.rate_limit = 0.1   # 10 req/sec
        else:
            self.rate_limit = 1.0   # 1 req/sec

    def _make_request(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Make request to OpenAlex API with rate limiting.

        Args:
            endpoint: API endpoint path
            params: Query parameters

        Returns:
            JSON response dict
        """
        if params is None:
            params = {}

        # Prepare headers
        headers = {}

        # Add API key in header (not query param) for premium access
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        # Add email to get polite pool access
        elif self.email:
            params["mailto"] = self.email

        url = f"{self.BASE_URL}/{endpoint}"

        # Rate limiting
        time.sleep(self.rate_limit)

        try:
            response = self.session.get(url, params=params, headers=headers, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            # Handle 401 Unauthorized - likely invalid API key
            if e.response.status_code == 401 and self.api_key:
                logger.warning(f"OpenAlex API key rejected (401), falling back to email-only access")
                # Disable API key and retry with email
                self.api_key = None
                if self.email:
                    params["mailto"] = self.email
                    headers = {}  # Clear authorization header
                    # Update rate limit for email-only
                    self.rate_limit = 0.1
                    # Retry the request
                    time.sleep(self.rate_limit)
                    response = self.session.get(url, params=params, headers=headers, timeout=30)
                    response.raise_for_status()
                    return response.json()
                else:
                    logger.error(f"OpenAlex API error: {e}")
                    raise
            else:
                logger.error(f"OpenAlex API error: {e}")
                raise
        except Exception as e:
            logger.error(f"OpenAlex API error: {e}")
            raise

    def get_work_by_doi(self, doi: str) -> Optional[Dict[str, Any]]:
        """
        Fetch work from OpenAlex by DOI with comprehensive metadata.

        Retrieves rich metadata including:
        - Topics (AI-generated, hierarchical)
        - Primary topic
        - Concepts (deprecated but still available)
        - Keywords (author-provided)
        - MeSH terms (for biomedical papers)
        - Authorships with institutional affiliations (ROR IDs)
        - Funding/grants information
        - Citation data
        - Open access status

        Args:
            doi: Digital Object Identifier

        Returns:
            Work data dict with all metadata or None
        """
        try:
            # OpenAlex accepts DOIs with or without https://doi.org/ prefix
            if not doi.startswith("https://doi.org/"):
                doi = f"https://doi.org/{doi}"

            # Request comprehensive metadata
            # By default, OpenAlex returns all fields, but we can be explicit
            # See: https://docs.openalex.org/api-entities/works
            data = self._make_request(f"works/{doi}")

            # Log what we got
            metadata_types = []
            if data.get("topics"):
                metadata_types.append(f"{len(data['topics'])} topics")
            if data.get("primary_topic"):
                metadata_types.append("primary_topic")
            if data.get("concepts"):
                metadata_types.append(f"{len(data['concepts'])} concepts")
            if data.get("keywords"):
                metadata_types.append(f"{len(data['keywords'])} keywords")
            if data.get("mesh"):
                metadata_types.append(f"{len(data['mesh'])} MeSH terms")
            if data.get("grants"):
                metadata_types.append(f"{len(data['grants'])} grants")

            if metadata_types:
                logger.debug(f"OpenAlex work {data.get('id')}: {', '.join(metadata_types)}")
            else:
                logger.debug(f"Found OpenAlex work: {data.get('id')}")

            return data
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                logger.debug(f"Work not found in OpenAlex: {doi}")
                return None
            raise
        except Exception as e:
            logger.error(f"Error fetching work {doi}: {e}")
            return None

    def get_work_by_pmid(self, pmid: str) -> Optional[Dict[str, Any]]:
        """
        Fetch work from OpenAlex by PubMed ID with comprehensive metadata.

        Retrieves the same rich metadata as get_work_by_doi:
        - Topics, primary topic, concepts, keywords, MeSH terms
        - Authorships with ROR IDs
        - Funding/grants
        - Citation data
        - Open access status

        Args:
            pmid: PubMed ID

        Returns:
            Work data dict with all metadata or None
        """
        try:
            # Search by PMID in external IDs
            data = self._make_request(
                "works",
                {"filter": f"pmid:{pmid}", "per-page": 1}
            )

            results = data.get("results", [])
            if results:
                work = results[0]

                # Log what we got (same as get_work_by_doi)
                metadata_types = []
                if work.get("topics"):
                    metadata_types.append(f"{len(work['topics'])} topics")
                if work.get("primary_topic"):
                    metadata_types.append("primary_topic")
                if work.get("concepts"):
                    metadata_types.append(f"{len(work['concepts'])} concepts")
                if work.get("keywords"):
                    metadata_types.append(f"{len(work['keywords'])} keywords")
                if work.get("mesh"):
                    metadata_types.append(f"{len(work['mesh'])} MeSH terms")
                if work.get("grants"):
                    metadata_types.append(f"{len(work['grants'])} grants")

                if metadata_types:
                    logger.debug(f"OpenAlex work via PMID {work.get('id')}: {', '.join(metadata_types)}")
                else:
                    logger.debug(f"Found OpenAlex work via PMID: {work.get('id')}")

                return work

            logger.debug(f"Work not found in OpenAlex via PMID: {pmid}")
            return None

        except Exception as e:
            logger.error(f"Error fetching work by PMID {pmid}: {e}")
            return None

    def get_author_by_id(self, author_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch author from OpenAlex by author ID with comprehensive metadata.

        Retrieves rich author metadata including:
        - Last known institution (current affiliation with ROR ID)
        - Affiliations: Complete affiliation history with years active at each institution
        - Topics: Research topics the author has published on (with counts)
        - Concepts: Legacy concept tags (being deprecated, but still useful)
        - Publication metrics: h-index, i10-index, works count, citation count
        - Summary stats: Year-by-year publication and citation statistics
        - External IDs: ORCID, other identifiers

        Args:
            author_id: OpenAlex author ID (e.g., 'A5068471552' or 'https://openalex.org/A5068471552')

        Returns:
            Author data dict with all metadata or None
        """
        try:
            # Extract ID if full URL was provided
            if author_id.startswith("https://openalex.org/"):
                author_id = author_id.replace("https://openalex.org/", "")

            # Request comprehensive author data
            data = self._make_request(f"authors/{author_id}")

            # Log what we got
            metadata_types = []
            if data.get("affiliations"):
                metadata_types.append(f"{len(data['affiliations'])} affiliations")
            if data.get("topics"):
                metadata_types.append(f"{len(data['topics'])} topics")
            if data.get("x_concepts"):
                metadata_types.append(f"{len(data['x_concepts'])} concepts")
            if data.get("last_known_institution"):
                metadata_types.append("current_institution")
            if data.get("summary_stats"):
                years = len(data["summary_stats"].get("years", []))
                if years > 0:
                    metadata_types.append(f"{years} years_stats")

            if metadata_types:
                logger.debug(f"OpenAlex author {data.get('id')}: {', '.join(metadata_types)}")
            else:
                logger.debug(f"Found OpenAlex author: {data.get('id')}")

            return data
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                logger.debug(f"Author not found in OpenAlex: {author_id}")
            else:
                logger.error(f"HTTP error fetching author by ID {author_id}: {e}")
            return None
        except Exception as e:
            logger.error(f"Error fetching author by ID {author_id}: {e}")
            return None

    def get_author_by_orcid(self, orcid: str) -> Optional[Dict[str, Any]]:
        """
        Fetch author from OpenAlex by ORCID with comprehensive metadata.

        Retrieves rich author metadata including:
        - Last known institution (current affiliation with ROR ID)
        - Affiliations: Complete affiliation history with years active at each institution
        - Topics: Research topics the author has published on (with counts)
        - Concepts: Legacy concept tags (being deprecated, but still useful)
        - Publication metrics: h-index, i10-index, works count, citation count
        - Summary stats: Year-by-year publication and citation statistics
        - External IDs: ORCID, other identifiers

        Args:
            orcid: ORCID identifier

        Returns:
            Author data dict with all metadata or None
        """
        try:
            # OpenAlex accepts ORCIDs with or without https://orcid.org/ prefix
            if not orcid.startswith("https://orcid.org/"):
                orcid = f"https://orcid.org/{orcid}"

            # Request comprehensive author data
            # By default gets all fields, but we can be explicit if needed
            data = self._make_request(f"authors/{orcid}")

            # Log what we got
            metadata_types = []
            if data.get("affiliations"):
                # Affiliations include years_active field
                metadata_types.append(f"{len(data['affiliations'])} affiliations")
            if data.get("topics"):
                metadata_types.append(f"{len(data['topics'])} topics")
            if data.get("x_concepts"):
                metadata_types.append(f"{len(data['x_concepts'])} concepts")
            if data.get("last_known_institution"):
                metadata_types.append("current_institution")
            if data.get("summary_stats"):
                years = len(data["summary_stats"].get("years", []))
                if years > 0:
                    metadata_types.append(f"{years} years_stats")

            if metadata_types:
                logger.debug(f"OpenAlex author {data.get('id')}: {', '.join(metadata_types)}")
            else:
                logger.debug(f"Found OpenAlex author: {data.get('id')}")

            return data
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                logger.debug(f"Author not found in OpenAlex: {orcid}")
                return None
            raise
        except Exception as e:
            logger.error(f"Error fetching author {orcid}: {e}")
            return None

    def search_author_by_name(self, name: str, limit: int = 5) -> List[Dict[str, Any]]:
        """
        Search for authors by name.

        Args:
            name: Author name
            limit: Max results to return

        Returns:
            List of author dicts
        """
        try:
            data = self._make_request(
                "authors",
                {"search": name, "per-page": limit}
            )
            return data.get("results", [])
        except Exception as e:
            logger.error(f"Error searching for author {name}: {e}")
            return []

    def search_work_by_title(self, title: str, limit: int = 5) -> Optional[Dict[str, Any]]:
        """
        Search for a work by title with fuzzy matching.

        Args:
            title: Paper title to search for
            limit: Maximum results to check

        Returns:
            Best matching work or None
        """
        if not title:
            return None

        try:
            # Search by title
            data = self._make_request(
                "works",
                {"search": title, "per-page": limit}
            )

            results = data.get("results", [])
            if not results:
                logger.debug(f"No OpenAlex results for title: {title[:50]}...")
                return None

            # Return first result (best match by OpenAlex's relevance scoring)
            # Could add fuzzy title matching here like Semantic Scholar if needed
            best_match = results[0]
            logger.debug(f"Found OpenAlex work via title search: {best_match.get('id')}")
            return best_match

        except Exception as e:
            logger.warning(f"Title search failed for '{title[:50]}...': {e}")
            return None

    def enrich_paper(self, paper: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enrich a paper with comprehensive OpenAlex metadata.

        Stores complete OpenAlex data separately without merging.
        LLM will handle deduplication later.

        Tries to match by: DOI → PMID → Title search

        OpenAlex enrichment includes:
        - Topics: AI-generated hierarchical classification (e.g., "Neuroscience", "Optogenetics")
        - Primary topic: Main research area with confidence score
        - Concepts: Legacy classification system (being deprecated)
        - Keywords: Author-provided keywords
        - MeSH terms: Medical Subject Headings (for biomedical papers)
        - Authorships: Authors with institutional affiliations (ROR IDs)
        - Grants/funding: Funding sources with funder details
        - Citation counts: Total citations, influential citations
        - Open access: Status, PDF URL, license
        - SDGs: Sustainable Development Goals tags
        - Abstract: Inverted index for full abstract
        - Related works: Similar papers

        Args:
            paper: Paper dict

        Returns:
            Enriched paper dict with separate 'openalex' namespace
            Example: paper["openalex"]["topics"], paper["openalex"]["mesh"], etc.
        """
        openalex_work = None

        # Try DOI first
        doi = None
        if "externalIds" in paper and paper["externalIds"]:
            doi = paper["externalIds"].get("DOI")
        elif "doi" in paper:
            doi = paper["doi"]
        elif "identifiers" in paper:
            doi = paper["identifiers"].get("doi")

        if doi:
            openalex_work = self.get_work_by_doi(doi)

        # Try PMID if DOI didn't work
        if not openalex_work:
            pmid = None
            if "externalIds" in paper and paper["externalIds"]:
                pmid = paper["externalIds"].get("PubMed")
            elif "pmid" in paper:
                pmid = paper["pmid"]
            elif "identifiers" in paper:
                pmid = paper["identifiers"].get("pmid")

            if pmid:
                openalex_work = self.get_work_by_pmid(str(pmid))

        # Fallback: Try title search if we have a title
        if not openalex_work:
            title = None
            if "title" in paper:
                title = paper["title"]
            elif "searxng_title" in paper:
                title = paper["searxng_title"]
            elif "semantic_scholar" in paper:
                title = paper["semantic_scholar"].get("title")

            if title:
                logger.info(f"Falling back to OpenAlex title search for: {title[:50]}...")
                openalex_work = self.search_work_by_title(title)

        if not openalex_work:
            logger.debug("No OpenAlex match found for paper")
            return paper

        # Store complete OpenAlex data in separate namespace
        # DO NOT merge - preserve all data for LLM deduplication
        enriched = paper.copy()
        enriched["openalex"] = openalex_work
        enriched["enrichment_sources"] = enriched.get("enrichment_sources", [])
        if "openalex" not in enriched["enrichment_sources"]:
            enriched["enrichment_sources"].append("openalex")

        return enriched

    def enrich_author(self, author: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enrich an author with comprehensive OpenAlex metadata.

        Stores complete OpenAlex data separately without merging.
        LLM will handle deduplication later.

        OpenAlex author enrichment includes:
        - Last known institution: Current affiliation with ROR ID, name, country
        - Affiliations history: List of institutions with years_active (start-end years)
        - Topics: Research topics with counts (e.g., "Neuroscience": 45 papers)
        - Concepts: Legacy concept classification (e.g., "Optogenetics", "Channelrhodopsin")
        - Publication metrics: h-index, i10-index, total works count, citation count
        - Summary stats: Year-by-year breakdown of publications, citations, h-index
        - ORCID and other external identifiers
        - Homepage URL

        Example affiliation history:
        [
            {
                "institution": {"ror": "...", "display_name": "MIT", "country_code": "US"},
                "years": [2015, 2016, 2017, 2018, 2019, 2020]
            },
            {
                "institution": {"ror": "...", "display_name": "Stanford", "country_code": "US"},
                "years": [2010, 2011, 2012, 2013, 2014]
            }
        ]

        IMPORTANT: Only enriches via ORCID. Does NOT use name-based search as fallback
        because name matching is unreliable (especially with common surnames and abbreviated names).
        Use positional matching from papers instead.

        Args:
            author: Author dict (must have ORCID)

        Returns:
            Enriched author dict with separate 'openalex' namespace
            Example: author["openalex"]["affiliations"], author["openalex"]["topics"], etc.
        """
        openalex_author = None

        # Only use ORCID - no name-based search fallback
        orcid = author.get("orcid") or author.get("openalex_orcid")
        if orcid:
            openalex_author = self.get_author_by_orcid(orcid)
        else:
            logger.debug(
                f"No ORCID for author {author.get('name')} - skipping OpenAlex enrichment "
                f"(name-based search disabled to prevent incorrect matches)"
            )

        if not openalex_author:
            logger.debug(f"No OpenAlex match found for author: {author.get('name')}")
            return author

        # Store complete OpenAlex data in separate namespace
        # DO NOT merge - preserve all data for LLM deduplication
        enriched = author.copy()
        enriched["openalex"] = openalex_author
        enriched["enrichment_sources"] = enriched.get("enrichment_sources", [])
        if "openalex" not in enriched["enrichment_sources"]:
            enriched["enrichment_sources"].append("openalex")

        return enriched


def enrich_papers_with_openalex(
    papers: List[Dict[str, Any]],
    email: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Enrich a list of papers with OpenAlex data.

    Args:
        papers: List of paper dicts
        email: Your email (for polite pool access)

    Returns:
        List of enriched papers
    """
    enricher = OpenAlexEnricher(email)
    enriched_papers = []

    logger.info(f"Enriching {len(papers)} papers with OpenAlex data...")

    for i, paper in enumerate(papers, 1):
        try:
            enriched = enricher.enrich_paper(paper)
            enriched_papers.append(enriched)

            if enriched.get("openalex_enriched"):
                logger.info(f"[{i}/{len(papers)}] Enriched paper with OpenAlex data")
            else:
                logger.debug(f"[{i}/{len(papers)}] No OpenAlex enrichment available")

        except Exception as e:
            logger.error(f"Error enriching paper {i}: {e}")
            enriched_papers.append(paper)  # Keep original on error

    enriched_count = sum(1 for p in enriched_papers if p.get("openalex_enriched"))
    logger.info(f"OpenAlex enrichment complete: {enriched_count}/{len(papers)} papers enriched")

    return enriched_papers


def enrich_authors_with_openalex(
    authors: List[Dict[str, Any]],
    email: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Enrich a list of authors with OpenAlex data.

    Args:
        authors: List of author dicts
        email: Your email (for polite pool access)

    Returns:
        List of enriched authors
    """
    enricher = OpenAlexEnricher(email)
    enriched_authors = []

    logger.info(f"Enriching {len(authors)} authors with OpenAlex data...")

    for i, author in enumerate(authors, 1):
        try:
            enriched = enricher.enrich_author(author)
            enriched_authors.append(enriched)

            if enriched.get("openalex_author_enriched"):
                logger.info(f"[{i}/{len(authors)}] Enriched author with OpenAlex data")
            else:
                logger.debug(f"[{i}/{len(authors)}] No OpenAlex enrichment available")

        except Exception as e:
            logger.error(f"Error enriching author {i}: {e}")
            enriched_authors.append(author)  # Keep original on error

    enriched_count = sum(1 for a in enriched_authors if a.get("openalex_author_enriched"))
    logger.info(f"OpenAlex enrichment complete: {enriched_count}/{len(authors)} authors enriched")

    return enriched_authors
