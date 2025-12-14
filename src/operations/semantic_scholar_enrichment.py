"""
Semantic Scholar enrichment operations.

This module provides functions to enrich paper metadata using the Semantic Scholar API.
Papers discovered via SearXNG (OpenAlex, PubMed, ArXiv) can be enriched with
comprehensive metadata including authors, affiliations, citations, and references.
"""

import re
import logging
import time
from typing import Dict, List, Any, Optional, Callable, TypeVar
from urllib.parse import urlparse
from functools import wraps

from semanticscholar import SemanticScholar
from semanticscholar.SemanticScholarException import (
    ObjectNotFoundException,
    BadQueryParametersException,
)
from fuzzywuzzy import fuzz

logger = logging.getLogger(__name__)

T = TypeVar('T')


def retry_with_backoff(
    max_retries: int = 5,
    initial_delay: float = 1.0,
    backoff_factor: float = 2.0,
    max_delay: float = 60.0,
) -> Callable:
    """
    Decorator to retry a function with exponential backoff on rate limit errors.

    Args:
        max_retries: Maximum number of retry attempts
        initial_delay: Initial delay in seconds before first retry
        backoff_factor: Multiplier for delay after each retry
        max_delay: Maximum delay between retries

    Returns:
        Decorated function with retry logic
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            delay = initial_delay
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    error_str = str(e).lower()

                    # Check if it's a rate limit error (429)
                    is_rate_limit = (
                        '429' in error_str or
                        'rate limit' in error_str or
                        'too many requests' in error_str
                    )

                    # Don't retry on non-rate-limit errors
                    if not is_rate_limit:
                        raise

                    # Don't retry if we've exhausted attempts
                    if attempt >= max_retries:
                        logger.error(f"Max retries ({max_retries}) exceeded for {func.__name__}")
                        raise

                    # Calculate delay with jitter
                    import random
                    jittered_delay = delay * (0.5 + random.random())
                    actual_delay = min(jittered_delay, max_delay)

                    logger.warning(
                        f"Rate limit hit in {func.__name__}, "
                        f"retrying in {actual_delay:.2f}s (attempt {attempt + 1}/{max_retries})"
                    )
                    time.sleep(actual_delay)

                    # Exponential backoff
                    delay *= backoff_factor

            # Should never reach here, but just in case
            raise last_exception

        return wrapper
    return decorator


def normalize_title(title: str) -> str:
    """
    Normalize a paper title for comparison.

    Args:
        title: Paper title

    Returns:
        Normalized title (lowercase, stripped)
    """
    if not title:
        return ""
    return title.lower().strip()


def titles_match(title1: str, title2: str, threshold: int = 95) -> bool:
    """
    Check if two paper titles match using fuzzy string matching.

    Args:
        title1: First title
        title2: Second title
        threshold: Similarity threshold (0-100), default 95%

    Returns:
        True if titles are similar enough to be considered a match

    Example:
        >>> titles_match("Deep Learning for NLP", "deep learning for nlp")
        True
        >>> titles_match("Deep Learning", "Machine Learning")
        False
    """
    if not title1 or not title2:
        return False

    # Normalize both titles
    norm1 = normalize_title(title1)
    norm2 = normalize_title(title2)

    # Use fuzzywuzzy ratio (Levenshtein-based)
    similarity = fuzz.ratio(norm1, norm2)

    logger.debug(f"Title similarity: {similarity}% between '{title1[:50]}...' and '{title2[:50]}...'")

    return similarity >= threshold


# Fields to retrieve from Semantic Scholar
# Full list: https://api.semanticscholar.org/api-docs/graph#tag/Paper-Data
DEFAULT_PAPER_FIELDS = [
    "paperId",
    "corpusId",  # Secondary unique identifier
    "externalIds",  # DOI, ArXiv, PubMed, Medline, PubMedCentral, DBLP, MAG, ACL
    "url",
    "title",
    "abstract",
    "venue",
    "publicationVenue",  # Detailed venue info (id, name, type, alternate_names, url)
    "year",
    "publicationDate",
    "authors",  # Author IDs, names, affiliations
    "citationCount",
    "referenceCount",
    "influentialCitationCount",
    "isOpenAccess",  # Boolean flag
    "openAccessPdf",  # Object with url, status, license
    "fieldsOfStudy",  # External source categories
    "s2FieldsOfStudy",  # S2-classified categories with source
    "publicationTypes",
    "journal",  # Object with name, volume, pages
    "tldr",  # AI-generated summary
    "textAvailability",  # fulltext, abstract, or none
]


def extract_paper_identifiers(searxng_result: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """
    Extract paper identifiers from a SearXNG search result.

    Supports extraction from:
    - OpenAlex results (DOI from URL)
    - ArXiv results (ArXiv ID from URL)
    - PubMed results (PMID from URL)
    - Direct DOI links

    Args:
        searxng_result: A single search result dict with keys: link, title, snippet

    Returns:
        Dict with keys: doi, arxiv, pmid, pmcid, url
        Values are None if not found

    Example:
        >>> result = {"link": "https://doi.org/10.1038/s41586-021-03819-2", "title": "..."}
        >>> extract_paper_identifiers(result)
        {'doi': '10.1038/s41586-021-03819-2', 'arxiv': None, 'pmid': None, ...}
    """
    url = searxng_result.get("link", "")
    identifiers = {
        "doi": None,
        "arxiv": None,
        "pmid": None,
        "pmcid": None,
        "url": url,
    }

    if not url:
        return identifiers

    # Extract DOI
    # Patterns: https://doi.org/10.1234/... or https://openalex.org/W... (contains DOI)
    doi_match = re.search(r"10\.\d{4,9}/[-._;()/:a-zA-Z0-9]+", url)
    if doi_match:
        identifiers["doi"] = doi_match.group(0)

    # Extract ArXiv ID
    # Patterns:
    # - https://arxiv.org/abs/2103.12345
    # - https://arxiv.org/abs/2103.12345v1 (with version - will be stripped)
    # - http://arxiv.org/abs/nlin/0208039v1
    # - https://arxiv.org/pdf/2103.12345.pdf
    arxiv_match = re.search(r"arxiv\.org/(?:abs|pdf)/([a-zA-Z-]+/)?(\d{4}\.\d{4,5}(?:v\d+)?)", url)
    if not arxiv_match:
        # Try old format: nlin/0208039v1
        arxiv_match = re.search(r"arxiv\.org/(?:abs|pdf)/([a-z-]+/\d{7}v?\d*)", url)
        if arxiv_match:
            identifiers["arxiv"] = arxiv_match.group(1)
    else:
        # New format: just the number
        identifiers["arxiv"] = arxiv_match.group(2)

    # Strip version number if present (e.g., v1, v2)
    # Semantic Scholar expects arXiv IDs WITHOUT version numbers
    if identifiers["arxiv"]:
        identifiers["arxiv"] = re.sub(r'v\d+$', '', identifiers["arxiv"])

    # Extract PubMed ID (PMID)
    # Patterns:
    # - https://pubmed.ncbi.nlm.nih.gov/12345678/
    # - https://www.ncbi.nlm.nih.gov/pubmed/12345678
    pmid_match = re.search(r"(?:pubmed\.ncbi\.nlm\.nih\.gov|ncbi\.nlm\.nih\.gov/pubmed)/(\d+)", url)
    if pmid_match:
        identifiers["pmid"] = pmid_match.group(1)

    # Extract PMC ID
    # Pattern: https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12345678/
    pmcid_match = re.search(r"pmc/articles/(PMC\d+)", url)
    if pmcid_match:
        identifiers["pmcid"] = pmcid_match.group(1)

    # Check OpenAlex URL for works
    # Pattern: https://openalex.org/W1234567890
    if "openalex.org/W" in url:
        # OpenAlex ID - we might be able to use the DOI if present in the result
        # For now, just store the URL
        pass

    # Log what we found
    found = [k for k, v in identifiers.items() if v and k != "url"]
    if found:
        logger.debug(f"Extracted identifiers from {url}: {', '.join(found)}")

    return identifiers


def get_paper_by_identifiers(
    identifiers: Dict[str, Optional[str]],
    sch: Optional[SemanticScholar] = None,
    fields: Optional[List[str]] = None,
    title: Optional[str] = None,
    title_similarity_threshold: int = 95,
) -> Optional[Dict[str, Any]]:
    """
    Fetch paper metadata from Semantic Scholar using available identifiers.

    Tries identifiers in priority order: DOI > ArXiv > PMID > PMC ID
    If all fail and a title is provided, falls back to title search with fuzzy matching.

    Args:
        identifiers: Dict with keys: doi, arxiv, pmid, pmcid
        sch: SemanticScholar client instance (creates new if None)
        fields: List of fields to retrieve (uses DEFAULT_PAPER_FIELDS if None)
        title: Optional paper title for fallback search
        title_similarity_threshold: Minimum similarity (0-100) for title match, default 95%

    Returns:
        Paper data dict or None if not found

    Example:
        >>> ids = {"doi": "10.1038/s41586-021-03819-2", "arxiv": None}
        >>> paper = get_paper_by_identifiers(ids, title="Optogenetics in Neural Circuits")
        >>> print(paper['title'])
    """
    if sch is None:
        sch = SemanticScholar()

    if fields is None:
        fields = DEFAULT_PAPER_FIELDS

    # Try identifiers in priority order
    # DOI is most reliable, then ArXiv, then PubMed IDs
    for id_type, id_value in [
        ("DOI", identifiers.get("doi")),
        ("ARXIV", identifiers.get("arxiv")),
        ("PMID", identifiers.get("pmid")),
        ("PMCID", identifiers.get("pmcid")),
    ]:
        if not id_value:
            continue

        try:
            # Semantic Scholar API format: TYPE:value
            # Supported: DOI:, ARXIV:, PMID:, PMCID:, CorpusId:, MAG:, ACL:, URL:
            paper_id = f"{id_type}:{id_value}"

            logger.debug(f"Fetching paper from Semantic Scholar: {paper_id}")

            # Wrap the API call with retry logic
            @retry_with_backoff(max_retries=3, initial_delay=1.0, backoff_factor=2.0)
            def fetch_paper():
                return sch.get_paper(paper_id, fields=fields)

            paper = fetch_paper()

            if paper:
                logger.info(f"Found paper via {id_type}: {id_value}")
                return paper.raw_data  # Return raw dict for consistency

        except ObjectNotFoundException:
            logger.debug(f"Paper not found with {id_type}: {id_value}")
            continue
        except BadQueryParametersException as e:
            logger.warning(f"Invalid query for {id_type} {id_value}: {e}")
            continue
        except Exception as e:
            logger.error(f"Error fetching paper with {id_type} {id_value}: {e}")
            continue

    # Fallback: Search by title if provided
    # NOTE: Title search can be slow and hit rate limits easily
    # Consider disabling if experiencing issues
    if title:
        logger.info(f"Falling back to title search for: {title[:50]}...")
        try:
            # Search for papers with this title with timeout protection
            import signal

            class TimeoutException(Exception):
                pass

            def timeout_handler(signum, frame):
                raise TimeoutException("Title search timed out")

            # Set 30 second timeout for title search
            signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(30)

            try:
                results_iterator = sch.search_paper(title, limit=5, fields=fields)
                # Manually iterate with limit to avoid hanging
                results = []
                for i, result in enumerate(results_iterator):
                    if i >= 5:  # Safety limit
                        break
                    results.append(result)

                signal.alarm(0)  # Cancel timeout

            except TimeoutException:
                logger.warning(f"Title search timed out after 30s for: {title[:50]}...")
                signal.alarm(0)
                return None
            except Exception as e:
                signal.alarm(0)
                # Check if it's a rate limit error
                if '429' in str(e) or 'rate limit' in str(e).lower():
                    logger.warning(f"Rate limit hit during title search, skipping: {title[:50]}...")
                    return None
                raise

            if not results:
                logger.debug(f"No results found for title search: {title[:50]}...")
                return None

            # Check each result for title match
            for result in results:
                paper_data = result.raw_data
                found_title = paper_data.get("title", "")

                if titles_match(title, found_title, threshold=title_similarity_threshold):
                    logger.info(f"Found paper via title search (similarity >= {title_similarity_threshold}%)")
                    logger.info(f"  Original: {title[:60]}")
                    logger.info(f"  Found: {found_title[:60]}")
                    return paper_data

            logger.debug(f"No title matches found with >= {title_similarity_threshold}% similarity")

        except Exception as e:
            logger.warning(f"Title search failed for '{title[:50]}...': {type(e).__name__}: {e}")
            # Don't fail the entire enrichment just because title search failed
            return None

    # Only warn if we actually had identifiers to try
    if any(identifiers.get(k) for k in ["doi", "arxiv", "pmid", "pmcid"]):
        logger.warning(f"Could not find paper with identifiers: {identifiers}")
    else:
        logger.debug(f"No extractable identifiers from URL: {identifiers['url']}")

    return None


def enrich_searxng_results(
    searxng_results: List[Dict[str, Any]],
    api_key: Optional[str] = None,
    fields: Optional[List[str]] = None,
    batch_size: int = 500,
) -> List[Dict[str, Any]]:
    """
    Enrich SearXNG search results with metadata from Semantic Scholar.

    This function:
    1. Extracts identifiers (DOI, ArXiv ID, PMID) from each SearXNG result
    2. Batches the identifiers for efficient API calls
    3. Fetches rich metadata from Semantic Scholar
    4. Merges the metadata with the original SearXNG results

    Args:
        searxng_results: List of SearXNG search results (dicts with link, title, snippet)
        api_key: Optional Semantic Scholar API key for higher rate limits
        fields: List of fields to retrieve (uses DEFAULT_PAPER_FIELDS if None)
        batch_size: Max papers to fetch in one batch (max 1000, default 500)

    Returns:
        List of enriched results with both SearXNG and Semantic Scholar data

    Example:
        >>> searxng_results = search_academic_papers_searxng("optogenetics")
        >>> enriched = enrich_searxng_results(searxng_results)
        >>> for paper in enriched:
        ...     print(f"{paper['title']}: {len(paper.get('authors', []))} authors")
    """
    if not searxng_results:
        return []

    if fields is None:
        fields = DEFAULT_PAPER_FIELDS

    # Initialize Semantic Scholar client
    sch = SemanticScholar(api_key=api_key) if api_key else SemanticScholar()

    # Extract identifiers from all results
    logger.info(f"Extracting identifiers from {len(searxng_results)} SearXNG results")
    results_with_ids = []
    for result in searxng_results:
        identifiers = extract_paper_identifiers(result)
        results_with_ids.append({
            "searxng": result,
            "identifiers": identifiers,
            "s2_data": None,  # Will be filled with Semantic Scholar data
        })

    # Try to fetch papers individually (since we have mixed identifier types)
    # For better performance with uniform IDs, could use batch fetching
    enriched_count = 0
    for i, item in enumerate(results_with_ids):
        # Add delay between requests to avoid rate limiting (except for first request)
        if i > 0:
            time.sleep(0.5)  # 500ms delay between requests

        s2_paper = get_paper_by_identifiers(
            item["identifiers"],
            sch=sch,
            fields=fields,
            title=item["searxng"].get("title"),  # Pass title for fallback search
            title_similarity_threshold=95
        )
        if s2_paper:
            item["s2_data"] = s2_paper
            enriched_count += 1

    logger.info(f"Successfully enriched {enriched_count}/{len(searxng_results)} papers")

    return results_with_ids


@retry_with_backoff(max_retries=5, initial_delay=1.0, backoff_factor=2.0)
def get_paper_authors_detailed(
    paper_id: str,
    sch: Optional[SemanticScholar] = None,
    limit: int = 500,
) -> List[Dict[str, Any]]:
    """
    Get detailed author information for a paper.

    Args:
        paper_id: Semantic Scholar paper ID or external ID (DOI, ArXiv, etc.)
        sch: SemanticScholar client instance (creates new if None)
        limit: Max authors to retrieve

    Returns:
        List of author dicts with affiliations and h-index

    Example:
        >>> authors = get_paper_authors_detailed("10.1038/s41586-021-03819-2")
        >>> for author in authors:
        ...     print(f"{author['name']}: {author.get('affiliations', [])}")
    """
    if sch is None:
        sch = SemanticScholar()

    try:
        # Get authors with detailed fields
        authors = sch.get_paper_authors(
            paper_id,
            fields=["authorId", "name", "affiliations", "hIndex", "paperCount", "citationCount"],
            limit=limit
        )
        return [author.raw_data for author in authors]
    except Exception as e:
        logger.error(f"Error fetching authors for {paper_id}: {e}")
        return []


@retry_with_backoff(max_retries=5, initial_delay=1.0, backoff_factor=2.0)
def get_paper_citations(
    paper_id: str,
    sch: Optional[SemanticScholar] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """
    Get citations for a paper.

    Args:
        paper_id: Semantic Scholar paper ID or external ID
        sch: SemanticScholar client instance
        limit: Max citations to retrieve

    Returns:
        List of citing paper dicts
    """
    if sch is None:
        sch = SemanticScholar()

    try:
        citations = sch.get_paper_citations(
            paper_id,
            fields=["paperId", "title", "authors", "year", "citationCount"],
            limit=limit
        )
        return [citation.raw_data for citation in citations]
    except Exception as e:
        logger.error(f"Error fetching citations for {paper_id}: {e}")
        return []


@retry_with_backoff(max_retries=5, initial_delay=1.0, backoff_factor=2.0)
def get_paper_references(
    paper_id: str,
    sch: Optional[SemanticScholar] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """
    Get references cited by a paper.

    Args:
        paper_id: Semantic Scholar paper ID or external ID
        sch: SemanticScholar client instance
        limit: Max references to retrieve

    Returns:
        List of referenced paper dicts
    """
    if sch is None:
        sch = SemanticScholar()

    try:
        references = sch.get_paper_references(
            paper_id,
            fields=["paperId", "title", "authors", "year", "citationCount"],
            limit=limit
        )
        return [ref.raw_data for ref in references]
    except Exception as e:
        logger.error(f"Error fetching references for {paper_id}: {e}")
        return []


@retry_with_backoff(max_retries=5, initial_delay=1.0, backoff_factor=2.0)
def batch_enrich_papers(
    paper_ids: List[str],
    api_key: Optional[str] = None,
    fields: Optional[List[str]] = None,
) -> List[Optional[Dict[str, Any]]]:
    """
    Batch fetch papers from Semantic Scholar (up to 1000 at once).

    Args:
        paper_ids: List of paper IDs (DOIs, ArXiv IDs, etc.)
        api_key: Optional API key for higher limits
        fields: Fields to retrieve

    Returns:
        List of paper dicts (None for papers not found)

    Example:
        >>> dois = ["10.1038/nature12345", "10.1126/science.abc1234"]
        >>> papers = batch_enrich_papers(dois)
    """
    if not paper_ids:
        return []

    if len(paper_ids) > 1000:
        logger.warning(f"Batch size {len(paper_ids)} exceeds limit of 1000, truncating")
        paper_ids = paper_ids[:1000]

    if fields is None:
        fields = DEFAULT_PAPER_FIELDS

    sch = SemanticScholar(api_key=api_key) if api_key else SemanticScholar()

    try:
        papers = sch.get_papers(paper_ids, fields=fields)
        return [paper.raw_data if paper else None for paper in papers]
    except Exception as e:
        logger.error(f"Error batch fetching papers: {e}")
        return [None] * len(paper_ids)
