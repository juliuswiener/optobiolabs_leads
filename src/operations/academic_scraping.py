"""
Academic paper fetching via Semantic Scholar + Multi-source enrichment.

Replaces the old SearXNG/ArXiv/PubMed/EuropePMC scrapers with a unified approach:
1. Search via Semantic Scholar (gets comprehensive paper data immediately)
2. Enrich papers with PubMed (affiliations, contact info)
3. Enrich papers with OpenAlex (ROR IDs, funding, topics)
4. Enrich authors with Semantic Scholar, PubMed, and OpenAlex
5. Store in MongoDB with separate namespaces for each source
"""

import logging
import os
import requests
import time
from typing import Dict, Any, List, Optional
from datetime import datetime
from difflib import SequenceMatcher

from operations.semantic_scholar_enrichment import (
    get_paper_authors_detailed,
    retry_with_backoff,
)
from operations.pubmed_enrichment import PubMedEnricher
from operations.openalex_enrichment import OpenAlexEnricher
from operations.orcid_enrichment import ORCIDEnricher
from operations.relationship_building import build_relationships_from_papers
from operations.document_canonicalization import canonicalize_papers
from operations.paper_downloader import PaperDownloader
from operations.email_extraction import process_pdf_for_email_extraction
from operations.researcher_publication_linking import link_article_to_researchers
from semanticscholar import SemanticScholar
from db.connection import get_db

logger = logging.getLogger(__name__)


def search_semantic_scholar_papers(
    query: str,
    max_results: int = 100,
    api_key: Optional[str] = None,
    year_range: Optional[str] = None,
    open_access_only: bool = False,
    fields_of_study: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Search for papers using Semantic Scholar's relevance search API.

    Returns comprehensive paper data in a single API call, eliminating the need
    for separate enrichment.

    Args:
        query: Plain-text search query
        max_results: Maximum number of results (up to 1000, will batch if needed)
        api_key: Optional S2 API key for higher rate limits
        year_range: Optional year range (e.g., "2020-2023" or "2020-")
        open_access_only: Only return papers with open access PDFs
        fields_of_study: Optional list of fields to filter by

    Returns:
        List of paper dicts with comprehensive S2 data

    Example:
        >>> papers = search_semantic_scholar_papers(
        ...     "optogenetics channelrhodopsin",
        ...     max_results=50,
        ...     year_range="2020-",
        ...     open_access_only=True
        ... )
    """
    BASE_URL = "https://api.semanticscholar.org/graph/v1/paper/search"

    # Request comprehensive fields to avoid second enrichment call
    fields = [
        "paperId",
        "corpusId",
        "externalIds",
        "url",
        "title",
        "abstract",
        "venue",
        "publicationVenue",
        "year",
        "publicationDate",
        "publicationTypes",
        "referenceCount",
        "citationCount",
        "influentialCitationCount",
        "isOpenAccess",
        "openAccessPdf",
        "fieldsOfStudy",
        "s2FieldsOfStudy",
        "journal",
        "authors",  # Returns authorId and name by default
    ]

    # Build query parameters
    params = {
        "query": query,
        "fields": ",".join(fields),
        "limit": min(100, max_results),  # S2 allows max 100 per request
        "offset": 0,
    }

    if year_range:
        params["year"] = year_range

    if open_access_only:
        params["openAccessPdf"] = ""  # Parameter presence triggers filter

    if fields_of_study:
        params["fieldsOfStudy"] = ",".join(fields_of_study)

    # Add API key to headers if provided
    headers = {}
    if api_key:
        headers["x-api-key"] = api_key

    all_papers = []
    total_fetched = 0

    logger.info(f"Searching Semantic Scholar: '{query}' (max_results={max_results})")

    while total_fetched < max_results:
        try:
            # Rate limiting: 100 req/s with API key, 1 req/s without
            if not api_key:
                time.sleep(1.0)
            else:
                time.sleep(0.01)  # Be conservative even with API key

            response = requests.get(BASE_URL, params=params, headers=headers, timeout=30)
            response.raise_for_status()

            data = response.json()

            papers = data.get("data", [])
            total_available = data.get("total", 0)

            logger.info(
                f"  Batch: fetched {len(papers)} papers "
                f"(offset={params['offset']}, total_available={total_available})"
            )

            if not papers:
                logger.info(f"No more papers available. Total fetched: {total_fetched}")
                break

            all_papers.extend(papers)
            total_fetched += len(papers)

            # Check if there's more data
            next_offset = data.get("next")
            if next_offset is None or total_fetched >= max_results:
                break

            # Update offset for next batch
            params["offset"] = next_offset
            params["limit"] = min(100, max_results - total_fetched)

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 429:
                logger.warning("Rate limit exceeded, waiting 60s before retry...")
                time.sleep(60)
                continue
            else:
                logger.error(f"HTTP error searching Semantic Scholar: {e}")
                break
        except Exception as e:
            logger.error(f"Error searching Semantic Scholar: {e}")
            break

    logger.info(f"Semantic Scholar search complete: {len(all_papers)} papers fetched")

    return all_papers


def _normalize_name(name: str) -> str:
    """
    Normalize author name for comparison.

    Args:
        name: Author name

    Returns:
        Normalized name (lowercase, stripped, no extra spaces)
    """
    if not name:
        return ""
    return " ".join(name.lower().strip().split())


def _name_similarity(name1: str, name2: str) -> float:
    """
    Calculate similarity between two author names.

    Uses SequenceMatcher to compute similarity ratio between normalized names.

    Args:
        name1: First author name
        name2: Second author name

    Returns:
        Similarity ratio between 0.0 and 1.0
    """
    norm1 = _normalize_name(name1)
    norm2 = _normalize_name(name2)

    if not norm1 or not norm2:
        return 0.0

    return SequenceMatcher(None, norm1, norm2).ratio()


@retry_with_backoff(max_retries=5, initial_delay=1.0, backoff_factor=2.0)
def enrich_author_with_semantic_scholar(
    author_data: Dict[str, Any],
    sch: Optional[SemanticScholar] = None,
) -> Dict[str, Any]:
    """
    Enrich author data with Semantic Scholar details.

    Returns data in Semantic Scholar's raw format for storage in separate namespace.

    Args:
        author_data: Author dict with at minimum 'authorId' or 'name'
        sch: SemanticScholar client instance

    Returns:
        Author dict with Semantic Scholar data (includes s2_enriched flag)
    """
    if sch is None:
        sch = SemanticScholar()

    author_id = author_data.get("authorId")
    if not author_id:
        # No Semantic Scholar ID, return as-is
        return author_data

    try:
        # Fetch full author details
        author = sch.get_author(
            author_id,
            fields=[
                "authorId",
                "externalIds",  # ORCID, DBLP IDs
                "url",  # Semantic Scholar profile URL
                "name",
                "affiliations",
                "homepage",
                "paperCount",
                "citationCount",
                "hIndex",
            ]
        )

        # Return raw data with enrichment flag
        enriched = author.raw_data
        enriched["s2_enriched"] = True
        enriched["s2_enriched_at"] = datetime.utcnow().isoformat()

        return enriched

    except Exception as e:
        author_name = author_data.get("name", "unknown")
        logger.warning(f"Could not enrich author {author_name} (ID: {author_id}): {type(e).__name__}: {e}")
        return author_data


def fetch_academic_papers(
    query: str,
    max_results: int = 50,
    api_key: Optional[str] = None,
    enrich_authors: bool = True,
    build_relationships: bool = True,
    canonicalize: bool = True,
    store_to_db: bool = True,
    progress_callback: Optional[callable] = None,
) -> Dict[str, Any]:
    """
    Fetch and enrich academic papers using Semantic Scholar + multi-source enrichment.

    This is the unified paper fetching method that replaces the old SearXNG and
    individual source scrapers. It:
    1. Searches Semantic Scholar (gets comprehensive paper data immediately)
    2. Enriches papers with PubMed (affiliations, contact info)
    3. Enriches papers with OpenAlex (ROR IDs, funding, topics)
    4. Downloads paper PDFs (open access → LibGen fallback)
    5. Extracts emails from PDFs and matches to authors
    6. Enriches authors with Semantic Scholar, PubMed, OpenAlex, ORCID
    7. Builds researcher relationship graph (co-authors, institutional connections)
    8. Canonicalizes multi-source data into unified schema
    9. Stores papers and authors to MongoDB

    Each enrichment source stores data in its own namespace:
    - paper["semantic_scholar"]: Semantic Scholar data (from search)
    - paper["pubmed"]: PubMed data (affiliations, emails, phones)
    - paper["openalex"]: OpenAlex data (ROR IDs, funding, topics)

    Canonicalization merges sources into clean format with conflict detection.

    Args:
        query: Search query (e.g., "optogenetics neural circuits")
        max_results: Maximum number of papers to fetch (up to 1000)
        api_key: Semantic Scholar API key (optional, for higher rate limits)
        enrich_authors: Whether to enrich each author with all sources
        build_relationships: Whether to build relationship graph from papers
        canonicalize: Whether to merge sources into canonical format
        store_to_db: Whether to store results in MongoDB

    Returns:
        Dict with:
            - success: Whether operation succeeded
            - papers_found: Number of papers found via Semantic Scholar
            - papers_enriched_s2: Number with Semantic Scholar data (always 100%)
            - papers_enriched_pubmed: Number enriched with PubMed
            - papers_enriched_openalex: Number enriched with OpenAlex
            - papers_downloaded: Number of PDFs successfully downloaded
            - emails_extracted: Total emails extracted from PDFs
            - emails_matched: Number of emails auto-matched to authors
            - email_conflicts: Number of uncertain email matches needing review
            - authors_enriched: Number of authors enriched
            - relationships_created: Number of relationships created
            - papers_canonicalized: Number merged into canonical format
            - conflicts_detected: Number of papers with merge conflicts
            - papers_stored: Number of papers stored to DB
            - authors_stored: Number of authors stored to DB
            - papers: List of enriched/canonical paper dicts
            - errors: List of errors encountered

    Example:
        >>> result = fetch_academic_papers("optogenetics", max_results=50)
        >>> print(f"Found {result['papers_found']} papers")
        >>> print(f"Canonicalized {result['papers_canonicalized']} papers")
    """
    errors = []
    papers_found = 0
    papers_enriched_s2 = 0
    papers_enriched_pubmed = 0
    papers_enriched_openalex = 0
    papers_filtered = 0  # Papers skipped (already in database)
    papers_downloaded = 0
    emails_extracted = 0
    emails_matched = 0
    email_conflicts = 0
    authors_enriched = 0
    papers_stored = 0
    authors_stored = 0

    try:
        # Step 1: Search Semantic Scholar (gets comprehensive data immediately)
        logger.info(f"Searching Semantic Scholar: {query} (max_results={max_results})")
        s2_papers = search_semantic_scholar_papers(
            query=query,
            max_results=max_results,
            api_key=api_key,
        )
        papers_found = len(s2_papers)
        papers_enriched_s2 = papers_found  # All papers have S2 data

        logger.info(f"Found {papers_found} papers from Semantic Scholar")

        # Report progress
        if progress_callback:
            progress_callback("Semantic Scholar search", {
                "papers_found": papers_found,
                "papers_enriched_s2": papers_enriched_s2,
            })

        if not s2_papers:
            return {
                "success": True,
                "papers_found": 0,
                "papers_enriched_s2": 0,
                "papers_enriched_pubmed": 0,
                "papers_enriched_openalex": 0,
                "papers_downloaded": 0,
                "emails_extracted": 0,
                "emails_matched": 0,
                "email_conflicts": 0,
                "authors_enriched": 0,
                "relationships_created": 0,
                "papers_canonicalized": 0,
                "conflicts_detected": 0,
                "papers_stored": 0,
                "authors_stored": 0,
                "papers": [],
                "errors": ["No papers found"],
            }

        # Step 2: Filter out papers that already exist in database
        logger.info("Checking for existing papers in database...")
        from operations.database import filter_existing_papers

        new_papers_data = filter_existing_papers(s2_papers)
        new_paper_ids = {p.get("paperId") for p in new_papers_data if p.get("paperId")}

        # Filter to only include new papers
        papers_before_filter = len(s2_papers)
        s2_papers = [
            paper for paper in s2_papers
            if paper.get("paperId") in new_paper_ids
        ]
        papers_filtered = papers_before_filter - len(s2_papers)

        logger.info(
            f"Filtered out {papers_filtered} existing papers. "
            f"Processing {len(s2_papers)} new papers."
        )

        # Initialize PubMed, OpenAlex, and ORCID enrichers
        pubmed_email = os.getenv("PUBMED_EMAIL", "gyptii@gmail.com")
        pubmed_api_key = os.getenv("NCBI_API_KEY")
        openalex_email = os.getenv("OPENALEX_EMAIL", pubmed_email)
        openalex_api_key = os.getenv("OPENALEX_API_KEY")
        orcid_client_id = os.getenv("ORCID_CLIENT_ID")
        orcid_client_secret = os.getenv("ORCID_CLIENT_SECRET")
        orcid_use_member_api = os.getenv("ORCID_USE_MEMBER_API", "false").lower() == "true"

        pubmed_enricher = PubMedEnricher(email=pubmed_email, api_key=pubmed_api_key)
        openalex_enricher = OpenAlexEnricher(email=openalex_email, api_key=openalex_api_key)
        orcid_enricher = ORCIDEnricher(
            client_id=orcid_client_id,
            client_secret=orcid_client_secret,
            use_member_api=orcid_use_member_api
        )

        # Initialize paper downloader
        paper_downloader = PaperDownloader(
            output_dir=os.getenv("PAPERS_OUTPUT_DIR", "/home/julius/98_storage/Optoleads"),
            save_to_db=store_to_db,
            max_retries=2,  # Lower retries to avoid delays
            retry_delay=1,  # Shorter delay between retries
        )

        # Step 3: Process each paper and enrich with all sources
        sch = SemanticScholar(api_key=api_key) if api_key else SemanticScholar()

        all_papers = []
        all_authors = {}  # authorId -> author data (deduplicated)

        total_to_process = len(s2_papers)

        for paper_idx, s2_paper in enumerate(s2_papers, 1):
            # Progress: Starting paper
            paper_title = s2_paper.get("title", "Unknown")[:50]
            if progress_callback:
                progress_callback(
                    f"Paper {paper_idx}/{total_to_process}: {paper_title}...",
                    {
                        "papers_found": papers_found,
                        "papers_enriched_s2": papers_enriched_s2,
                        "papers_enriched_pubmed": papers_enriched_pubmed,
                        "papers_enriched_openalex": papers_enriched_openalex,
                        "authors_enriched": authors_enriched,
                    }
                )

            # Create base paper object with S2 data already included
            paper = {
                "semantic_scholar": s2_paper,  # S2 data from search
                "paperId": s2_paper.get("paperId"),  # Top level for easy querying
                "fetched_at": datetime.utcnow().isoformat(),
                "enrichment_sources": ["semantic_scholar"],
            }

            # Extract identifiers from externalIds for PubMed/OpenAlex enrichment
            external_ids = s2_paper.get("externalIds", {})
            paper["identifiers"] = {
                "doi": external_ids.get("DOI"),
                "pmid": external_ids.get("PubMed"),
                "arxiv": external_ids.get("ArXiv"),
                "corpusid": s2_paper.get("corpusId"),
            }

            # Step 3a: Enrich with PubMed (if we have PMID)
            import time
            pmid = paper.get("identifiers", {}).get("pmid")
            if pmid and progress_callback:
                progress_callback(
                    f"Paper {paper_idx}/{total_to_process}: PubMed enrichment",
                    {
                        "papers_found": papers_found,
                        "papers_enriched_s2": papers_enriched_s2,
                        "papers_enriched_pubmed": papers_enriched_pubmed,
                        "papers_enriched_openalex": papers_enriched_openalex,
                        "authors_enriched": authors_enriched,
                    }
                )

            time.sleep(0.3)  # Rate limiting
            try:
                enriched_paper = pubmed_enricher.enrich_paper(paper)
                if "pubmed" in enriched_paper:
                    paper = enriched_paper
                    papers_enriched_pubmed += 1
                    logger.debug(f"Enriched paper with PubMed data")
            except Exception as e:
                logger.warning(f"PubMed enrichment failed: {e}")

            # Step 3b: Enrich with OpenAlex (if we have DOI)
            doi = paper.get("identifiers", {}).get("doi") or paper.get("semantic_scholar", {}).get("externalIds", {}).get("DOI")
            if doi and progress_callback:
                progress_callback(
                    f"Paper {paper_idx}/{total_to_process}: OpenAlex enrichment",
                    {
                        "papers_found": papers_found,
                        "papers_enriched_s2": papers_enriched_s2,
                        "papers_enriched_pubmed": papers_enriched_pubmed,
                        "papers_enriched_openalex": papers_enriched_openalex,
                        "authors_enriched": authors_enriched,
                    }
                )

            time.sleep(0.3)  # Rate limiting
            try:
                enriched_paper = openalex_enricher.enrich_paper(paper)
                if "openalex" in enriched_paper:
                    paper = enriched_paper
                    papers_enriched_openalex += 1
                    logger.debug(f"Enriched paper with OpenAlex data")
            except Exception as e:
                logger.warning(f"OpenAlex enrichment failed: {e}")

            # Step 3c: Download paper PDF (DOI → PMID → title fallback)
            if progress_callback:
                progress_callback(
                    f"Paper {paper_idx}/{total_to_process}: Downloading PDF...",
                    {
                        "papers_found": papers_found,
                        "papers_enriched_s2": papers_enriched_s2,
                        "papers_enriched_pubmed": papers_enriched_pubmed,
                        "papers_enriched_openalex": papers_enriched_openalex,
                        "papers_downloaded": papers_downloaded,
                        "authors_enriched": authors_enriched,
                    }
                )

            # Get identifiers for download (DOI, PMID, title)
            download_doi = paper.get("identifiers", {}).get("doi")
            download_pmid = paper.get("identifiers", {}).get("pmid")
            download_title = (
                paper.get("semantic_scholar", {}).get("title") or
                paper.get("pubmed", {}).get("title") or
                "Unknown"
            )

            download_result = None
            download_attempts = []

            # IMPORTANT: Set paper["authors"] BEFORE PDF download attempts
            # This ensures authors are available for email extraction AND author enrichment
            s2_data = paper.get("semantic_scholar", {})
            if s2_data and "authors" in s2_data and s2_data["authors"]:
                paper["authors"] = s2_data["authors"]
                logger.debug(f"Set paper['authors'] with {len(s2_data['authors'])} authors from S2 data")

            # Attempt 1: Try DOI
            if download_doi:
                try:
                    download_result = paper_downloader.download_by_doi(
                        download_doi,
                        paper_metadata=paper
                    )
                    download_attempts.append(f"DOI: {download_result.success}")
                    if download_result.success:
                        logger.info(f"Downloaded paper via DOI: {download_doi}")
                except Exception as e:
                    logger.debug(f"Download by DOI failed: {e}")
                    download_attempts.append(f"DOI: error")

            # Attempt 2: Try PMID if DOI failed
            if (not download_result or not download_result.success) and download_pmid:
                try:
                    download_result = paper_downloader.download_by_pmid(
                        int(download_pmid),
                        paper_metadata=paper
                    )
                    download_attempts.append(f"PMID: {download_result.success}")
                    if download_result.success:
                        logger.info(f"Downloaded paper via PMID: {download_pmid}")
                except Exception as e:
                    logger.debug(f"Download by PMID failed: {e}")
                    download_attempts.append(f"PMID: error")

            # Attempt 3: Try title if both DOI and PMID failed
            if (not download_result or not download_result.success) and download_title:
                try:
                    download_result = paper_downloader.download_by_title(
                        download_title,
                        paper_metadata=paper
                    )
                    download_attempts.append(f"Title: {download_result.success}")
                    if download_result.success:
                        logger.info(f"Downloaded paper via title: {download_title[:50]}...")
                except Exception as e:
                    logger.debug(f"Download by title failed: {e}")
                    download_attempts.append(f"Title: error")

            # Store download info in paper
            if download_result and download_result.success:
                paper["pdf_filepath"] = download_result.output_path
                paper["pdf_downloaded_at"] = datetime.utcnow().isoformat()
                paper["pdf_download_method"] = download_result.identifier_type
                papers_downloaded += 1

                # Step 3d: Extract emails from PDF and match to authors
                if progress_callback:
                    progress_callback(
                        f"Paper {paper_idx}/{total_to_process}: Extracting emails from PDF...",
                        {
                            "papers_found": papers_found,
                            "papers_enriched_s2": papers_enriched_s2,
                            "papers_enriched_pubmed": papers_enriched_pubmed,
                            "papers_enriched_openalex": papers_enriched_openalex,
                            "papers_downloaded": papers_downloaded,
                            "emails_extracted": emails_extracted,
                            "emails_matched": emails_matched,
                            "email_conflicts": email_conflicts,
                            "authors_enriched": authors_enriched,
                        }
                    )

                # Extract and match emails (paper["authors"] already set above)
                email_result = process_pdf_for_email_extraction(
                    pdf_filepath=download_result.output_path,
                    paper=paper,
                    high_confidence_threshold=0.8,
                    medium_confidence_threshold=0.5
                )

                if email_result["extraction_success"]:
                    emails_extracted += email_result["emails_extracted"]
                    emails_matched += len(email_result["matched_emails"])
                    email_conflicts += len(email_result["uncertain_matches"])

                    # Store matched emails in paper
                    paper["email_extraction"] = {
                        "extracted_at": datetime.utcnow().isoformat(),
                        "emails_found": email_result["emails_extracted"],
                        "matched_emails": email_result["matched_emails"],
                        "uncertain_matches": email_result["uncertain_matches"],
                        "unmatched_emails": email_result["unmatched_emails"],
                    }

                    # Store classifications separately
                    if email_result.get("classifications"):
                        paper["classifications"] = email_result["classifications"]

                    # Update authors with matched emails
                    if "authors" in paper and email_result["matched_emails"]:
                        for match in email_result["matched_emails"]:
                            author_idx = match.get("author_index")
                            if author_idx is not None and author_idx < len(paper["authors"]):
                                if "email" not in paper["authors"][author_idx]:
                                    paper["authors"][author_idx]["email"] = match["email"]
                                    paper["authors"][author_idx]["email_confidence"] = match["confidence"]
                                    paper["authors"][author_idx]["email_match_method"] = match["match_method"]

                    logger.info(
                        f"Extracted {email_result['emails_extracted']} emails, "
                        f"matched {len(email_result['matched_emails'])}, "
                        f"{len(email_result['uncertain_matches'])} need review"
                    )
                else:
                    if email_result["error"]:
                        logger.debug(f"Email extraction failed: {email_result['error']}")
                        paper["email_extraction_error"] = email_result["error"]

            else:
                # Store failed attempt info for debugging
                paper["pdf_download_failed"] = True
                paper["pdf_download_attempts"] = download_attempts
                if download_result:
                    paper["pdf_download_error"] = download_result.error

            # Step 4: Enrich authors if requested
            if enrich_authors:
                # Get authors from Semantic Scholar data (most comprehensive)
                s2_data = paper.get("semantic_scholar", {})
                s2_authors = s2_data.get("authors", []) if s2_data else []
                enriched_authors = []

                if s2_authors and progress_callback:
                    progress_callback(
                        f"Paper {paper_idx}/{total_to_process}: Enriching {len(s2_authors)} authors",
                        {
                            "papers_found": papers_found,
                            "papers_enriched_s2": papers_enriched_s2,
                            "papers_enriched_pubmed": papers_enriched_pubmed,
                            "papers_enriched_openalex": papers_enriched_openalex,
                            "authors_enriched": authors_enriched,
                        }
                    )

                for idx, author in enumerate(s2_authors):
                    author_id = author.get("authorId")
                    author_name = author.get("name", "Unknown")[:30]

                    # Check if we've already enriched this author
                    if author_id and author_id in all_authors:
                        enriched_authors.append(all_authors[author_id])
                        continue

                    # Progress: Author enrichment
                    if progress_callback:
                        progress_callback(
                            f"Paper {paper_idx}/{total_to_process}: Author {idx+1}/{len(s2_authors)} - {author_name}",
                            {
                                "papers_found": papers_found,
                                "papers_enriched_s2": papers_enriched_s2,
                                "papers_enriched_pubmed": papers_enriched_pubmed,
                                "papers_enriched_openalex": papers_enriched_openalex,
                                "authors_enriched": authors_enriched,
                            }
                        )

                    # Add delay between author enrichment requests
                    if idx > 0 or len(all_authors) > 0:
                        time.sleep(0.3)

                    # Create author object with separate namespaces
                    enriched_author = {
                        "authorId": author_id,
                        "name": author.get("name"),
                        "enrichment_sources": [],
                    }

                    # IMPORTANT: Preserve email fields from email extraction if they exist
                    if "authors" in paper and idx < len(paper["authors"]):
                        paper_author = paper["authors"][idx]
                        if "email" in paper_author:
                            enriched_author["email"] = paper_author["email"]
                            logger.debug(f"Preserved email for {author_name}: {paper_author['email']}")
                        if "email_confidence" in paper_author:
                            enriched_author["email_confidence"] = paper_author["email_confidence"]
                        if "email_match_method" in paper_author:
                            enriched_author["email_match_method"] = paper_author["email_match_method"]
                    else:
                        if "authors" not in paper:
                            logger.debug(f"No paper['authors'] exists when enriching {author_name}")
                        elif idx >= len(paper["authors"]):
                            logger.debug(f"Index {idx} >= len(paper['authors'])={len(paper['authors'])} for {author_name}")

                    # Enrich with Semantic Scholar
                    s2_enriched = enrich_author_with_semantic_scholar(author, sch=sch)
                    if s2_enriched.get("s2_enriched"):
                        enriched_author["semantic_scholar"] = s2_enriched
                        enriched_author["enrichment_sources"].append("semantic_scholar")
                        authors_enriched += 1

                    # Enrich with OpenAlex
                    # Strategy: Use positional matching from paper's authorships to get author ID,
                    # then fetch full author profile
                    oa_author_matched = False
                    oa_author_id = None

                    # Check source_data (canonicalized format) or direct field (old format)
                    source_data_key = "source_data" if "source_data" in paper else None
                    if source_data_key and "openalex" in paper[source_data_key]:
                        openalex_data = paper[source_data_key]["openalex"]
                    elif "openalex" in paper:
                        openalex_data = paper["openalex"]
                    else:
                        openalex_data = None

                    if openalex_data and "authorships" in openalex_data:
                        authorships = openalex_data["authorships"]

                        # Check if position is within bounds
                        if idx < len(authorships):
                            authorship = authorships[idx]
                            oa_author_name = authorship.get("author", {}).get("display_name", "")
                            oa_author_id = authorship.get("author", {}).get("id", "")

                            # Verify name similarity (95% threshold)
                            similarity = _name_similarity(author.get("name", ""), oa_author_name)
                            if similarity >= 0.95 and oa_author_id:
                                # Use author ID to fetch full profile
                                try:
                                    time.sleep(0.3)
                                    full_author_profile = openalex_enricher.get_author_by_id(oa_author_id)
                                    if full_author_profile:
                                        enriched_author["openalex"] = full_author_profile
                                        enriched_author["enrichment_sources"].append("openalex")
                                        oa_author_matched = True
                                        logger.debug(
                                            f"OpenAlex enriched via positional match + ID fetch (similarity: {similarity:.2f}): "
                                            f"{author.get('name')} -> {oa_author_name}"
                                        )
                                    else:
                                        logger.debug(f"Failed to fetch OpenAlex profile for ID: {oa_author_id}")
                                except Exception as e:
                                    logger.debug(f"Error fetching OpenAlex profile by ID {oa_author_id}: {e}")
                            else:
                                logger.debug(
                                    f"Name mismatch for position {idx}: {author.get('name')} vs {oa_author_name} "
                                    f"(similarity: {similarity:.2f})"
                                )

                    # No fallback to name-based search - too unreliable with common surnames
                    # Only trust positional matching from paper authorships
                    if not oa_author_matched:
                        logger.debug(
                            f"No OpenAlex match for {author.get('name')} - positional matching failed "
                            f"(not using name search fallback to avoid incorrect matches)"
                        )

                    # Enrich with PubMed
                    # Strategy: Use positional matching from paper's authors (already fetched)

                    # Check source_data (canonicalized format) or direct field (old format)
                    if source_data_key and "pubmed" in paper[source_data_key]:
                        pubmed_data = paper[source_data_key]["pubmed"]
                    elif "pubmed" in paper:
                        pubmed_data = paper["pubmed"]
                    else:
                        pubmed_data = None

                    if pubmed_data and "authors" in pubmed_data:
                        pubmed_authors = pubmed_data["authors"]

                        # Check if position is within bounds
                        if idx < len(pubmed_authors):
                            pubmed_author = pubmed_authors[idx]
                            pubmed_author_name = pubmed_author.get("name", "")

                            # Verify name similarity (95% threshold)
                            similarity = _name_similarity(author.get("name", ""), pubmed_author_name)
                            if similarity >= 0.95:
                                # Use PubMed author data directly
                                enriched_author["pubmed"] = pubmed_author
                                enriched_author["enrichment_sources"].append("pubmed")
                                logger.debug(
                                    f"PubMed enriched via positional match (similarity: {similarity:.2f}): "
                                    f"{author.get('name')} -> {pubmed_author_name}"
                                )
                            else:
                                logger.debug(
                                    f"PubMed name mismatch for position {idx}: {author.get('name')} vs {pubmed_author_name} "
                                    f"(similarity: {similarity:.2f})"
                                )

                    # Enrich with ORCID (only if we have an ORCID ID from any source)
                    # Check all possible sources for ORCID
                    orcid_id = None
                    if enriched_author.get("semantic_scholar", {}).get("externalIds", {}).get("ORCID"):
                        orcid_id = enriched_author["semantic_scholar"]["externalIds"]["ORCID"]
                    elif enriched_author.get("openalex", {}).get("orcid"):
                        orcid_id = enriched_author["openalex"]["orcid"]
                    elif enriched_author.get("pubmed", {}).get("orcid"):
                        orcid_id = enriched_author["pubmed"]["orcid"]

                    if orcid_id:
                        try:
                            time.sleep(0.3)
                            # Create temp dict for enrichment
                            temp_author = {"orcid": orcid_id}
                            enriched_with_orcid = orcid_enricher.enrich_researcher(temp_author)
                            if "orcid_data" in enriched_with_orcid:
                                enriched_author["orcid"] = orcid_id
                                enriched_author["orcid_data"] = enriched_with_orcid["orcid_data"]
                                if "orcid_works_count" in enriched_with_orcid:
                                    enriched_author["orcid_works_count"] = enriched_with_orcid["orcid_works_count"]
                                if "orcid_current_employer" in enriched_with_orcid:
                                    enriched_author["orcid_current_employer"] = enriched_with_orcid["orcid_current_employer"]
                                if "orcid" not in enriched_author.get("enrichment_sources", []):
                                    enriched_author["enrichment_sources"].append("orcid")
                                logger.debug(f"ORCID enriched: {author.get('name')} ({orcid_id})")
                        except Exception as e:
                            logger.debug(f"ORCID enrichment failed for {author.get('name')}: {e}")

                    # Store in dedup map
                    if author_id:
                        all_authors[author_id] = enriched_author

                    enriched_authors.append(enriched_author)

                # Store enriched authors in paper
                if enriched_authors:
                    paper["authors"] = enriched_authors

            all_papers.append(paper)

        logger.info(f"Enrichment summary:")
        logger.info(f"  - Semantic Scholar: {papers_enriched_s2}/{papers_found} papers")
        logger.info(f"  - PubMed: {papers_enriched_pubmed}/{papers_found} papers")
        logger.info(f"  - OpenAlex: {papers_enriched_openalex}/{papers_found} papers")
        logger.info(f"  - Authors: {authors_enriched} enriched")

        # Step 5: Build relationship graph if requested
        relationships_created = 0
        if build_relationships:
            if progress_callback:
                progress_callback(
                    "Building relationship graph...",
                    {
                        "papers_found": papers_found,
                        "papers_enriched_s2": papers_enriched_s2,
                        "papers_enriched_pubmed": papers_enriched_pubmed,
                        "papers_enriched_openalex": papers_enriched_openalex,
                        "authors_enriched": authors_enriched,
                    }
                )

            logger.info("Building relationship graph from papers...")
            try:
                relationship_stats = build_relationships_from_papers(
                    all_papers,
                    include_coauthors=True,
                    include_institutions=True,
                )
                relationships_created = relationship_stats["total_relationships"]
                logger.info(
                    f"  - Created {relationships_created} relationships "
                    f"({relationship_stats['coauthor_relationships']} co-author, "
                    f"{relationship_stats['institutional_relationships']} institutional)"
                )

                if progress_callback:
                    progress_callback(
                        f"Built {relationships_created} relationships",
                        {
                            "papers_found": papers_found,
                            "papers_enriched_s2": papers_enriched_s2,
                            "papers_enriched_pubmed": papers_enriched_pubmed,
                            "papers_enriched_openalex": papers_enriched_openalex,
                            "authors_enriched": authors_enriched,
                            "relationships_created": relationships_created,
                        }
                    )
            except Exception as e:
                error_msg = f"Error building relationships: {e}"
                logger.error(error_msg)
                errors.append(error_msg)

        # Step 6: Canonicalize papers if requested
        papers_canonicalized = 0
        conflicts_detected = 0
        if canonicalize:
            if progress_callback:
                progress_callback(
                    f"Canonicalizing {len(all_papers)} papers...",
                    {
                        "papers_found": papers_found,
                        "papers_enriched_s2": papers_enriched_s2,
                        "papers_enriched_pubmed": papers_enriched_pubmed,
                        "papers_enriched_openalex": papers_enriched_openalex,
                        "authors_enriched": authors_enriched,
                        "relationships_created": relationships_created,
                    }
                )

            logger.info("Canonicalizing multi-source data...")
            try:
                canonical_papers, canon_stats = canonicalize_papers(all_papers)
                papers_canonicalized = canon_stats["canonicalized"]
                conflicts_detected = canon_stats["conflicts_detected"]
                # Replace all_papers with canonical versions
                all_papers = canonical_papers
                logger.info(
                    f"  - Canonicalized {papers_canonicalized} papers "
                    f"({conflicts_detected} with conflicts)"
                )

                if progress_callback:
                    progress_callback(
                        f"Canonicalized {papers_canonicalized} papers ({conflicts_detected} conflicts)",
                        {
                            "papers_found": papers_found,
                            "papers_enriched_s2": papers_enriched_s2,
                            "papers_enriched_pubmed": papers_enriched_pubmed,
                            "papers_enriched_openalex": papers_enriched_openalex,
                            "authors_enriched": authors_enriched,
                            "relationships_created": relationships_created,
                            "papers_canonicalized": papers_canonicalized,
                            "conflicts_detected": conflicts_detected,
                        }
                    )
            except Exception as e:
                error_msg = f"Error canonicalizing papers: {e}"
                logger.error(error_msg)
                errors.append(error_msg)

        # Step 7: Store to MongoDB if requested
        if store_to_db:
            if progress_callback:
                progress_callback(
                    f"Storing {len(all_papers)} papers to database...",
                    {
                        "papers_found": papers_found,
                        "papers_enriched_s2": papers_enriched_s2,
                        "papers_enriched_pubmed": papers_enriched_pubmed,
                        "papers_enriched_openalex": papers_enriched_openalex,
                        "authors_enriched": authors_enriched,
                        "relationships_created": relationships_created,
                        "papers_canonicalized": papers_canonicalized,
                        "conflicts_detected": conflicts_detected,
                    }
                )

            try:
                db = get_db()
                papers_collection = db["articles"]
                authors_collection = db["researchers"]

                # Store papers
                if all_papers:
                    for paper_idx, paper in enumerate(all_papers, 1):
                        if progress_callback and paper_idx % 10 == 0:
                            progress_callback(
                                f"Storing papers {paper_idx}/{len(all_papers)}...",
                                {
                                    "papers_found": papers_found,
                                    "papers_enriched_s2": papers_enriched_s2,
                                    "papers_enriched_pubmed": papers_enriched_pubmed,
                                    "papers_enriched_openalex": papers_enriched_openalex,
                                    "authors_enriched": authors_enriched,
                                    "relationships_created": relationships_created,
                                    "papers_canonicalized": papers_canonicalized,
                                    "conflicts_detected": conflicts_detected,
                                }
                            )
                        # Use upsert based on canonical_id or paperId
                        query_filter = {}
                        if paper.get("canonical_id"):
                            # Canonical format - use canonical_id
                            query_filter = {"canonical_id": paper["canonical_id"]}
                        elif paper.get("paperId"):
                            # Non-canonical format - use paperId (always present from S2)
                            query_filter = {"paperId": paper["paperId"]}
                        else:
                            logger.warning(f"Paper has no identifier (canonical_id or paperId), skipping storage")
                            continue  # Skip if no identifier

                        # Remove _id field if it's None to avoid duplicate key errors
                        paper_to_store = paper.copy()
                        if "_id" in paper_to_store and paper_to_store["_id"] is None:
                            del paper_to_store["_id"]

                        result = papers_collection.update_one(
                            query_filter,
                            {"$set": paper_to_store},
                            upsert=True
                        )
                        papers_stored += 1

                        # Get article_id and link to researchers
                        article_id = result.upserted_id
                        if not article_id:
                            # Was an update, not insert - query to get _id
                            article = papers_collection.find_one(query_filter, {"_id": 1})
                            article_id = article["_id"] if article else None

                        if article_id:
                            # Link this article to matching researchers
                            try:
                                linked_count = link_article_to_researchers(article_id, paper, db)
                                if linked_count > 0:
                                    logger.debug(f"Linked article {article_id} to {linked_count} researchers")
                            except Exception as e:
                                logger.warning(f"Failed to link article to researchers: {e}")

                    logger.info(f"Stored {papers_stored} papers to MongoDB")

                # Store authors
                if all_authors:
                    # Initialize NamSor client once for all researchers (reuse for efficiency)
                    namsor_client = None
                    try:
                        from operations.namsor_client import NamSorClient
                        namsor_client = NamSorClient()
                        logger.debug("NamSor client initialized for name normalization")
                    except Exception as e:
                        logger.debug(f"Could not initialize NamSor client: {e}")

                    for author_id, author in all_authors.items():
                        # Flatten important fields to top level for easier querying
                        researcher_doc = author.copy()

                        # Extract Semantic Scholar fields to top level
                        if "semantic_scholar" in author:
                            ss = author["semantic_scholar"]
                            researcher_doc["h_index"] = ss.get("hIndex")
                            researcher_doc["paper_count"] = ss.get("paperCount")
                            researcher_doc["citation_count"] = ss.get("citationCount")
                            researcher_doc["homepage"] = ss.get("homepage")
                            researcher_doc["url"] = ss.get("url")

                            # Flatten affiliations (list of strings)
                            affiliations = ss.get("affiliations", [])
                            if affiliations:
                                researcher_doc["affiliations"] = affiliations
                                researcher_doc["current_affiliation"] = affiliations[0] if affiliations else None

                            # Flatten external IDs
                            ext_ids = ss.get("externalIds", {})
                            if ext_ids:
                                researcher_doc["orcid"] = ext_ids.get("ORCID")
                                researcher_doc["dblp"] = ext_ids.get("DBLP")

                        # Extract OpenAlex fields to top level
                        if "openalex" in author:
                            oa = author["openalex"]

                            # OpenAlex ORCID (preferred over Semantic Scholar)
                            if oa.get("orcid") and not researcher_doc.get("orcid"):
                                researcher_doc["orcid"] = oa["orcid"]

                            # OpenAlex metrics (if not already from S2)
                            if oa.get("works_count") and not researcher_doc.get("paper_count"):
                                researcher_doc["paper_count"] = oa["works_count"]
                            if oa.get("cited_by_count") and not researcher_doc.get("citation_count"):
                                researcher_doc["citation_count"] = oa["cited_by_count"]
                            if oa.get("h_index") and not researcher_doc.get("h_index"):
                                researcher_doc["h_index"] = oa["h_index"]
                            if oa.get("i10_index"):
                                researcher_doc["i10_index"] = oa["i10_index"]

                            # Institution/affiliation data
                            if "last_known_institutions" in oa:
                                institutions = oa["last_known_institutions"]
                                if institutions and not researcher_doc.get("current_affiliation"):
                                    researcher_doc["current_affiliation"] = institutions[0].get("display_name")
                                    researcher_doc["affiliation_ror"] = institutions[0].get("ror")
                                    researcher_doc["affiliation_country"] = institutions[0].get("country_code")

                            # Research topics (top 3)
                            if "topics" in oa and oa["topics"]:
                                researcher_doc["research_topics"] = [
                                    {"topic": t.get("display_name"), "count": t.get("count")}
                                    for t in oa["topics"][:3]
                                ]

                        # Extract PubMed fields to top level
                        if "pubmed" in author:
                            pm = author["pubmed"]

                            # PubMed ORCID (if not already present from other sources)
                            if pm.get("orcid") and not researcher_doc.get("orcid"):
                                researcher_doc["orcid"] = pm["orcid"]

                            # PubMed emails (store as list)
                            if pm.get("emails"):
                                researcher_doc["pubmed_emails"] = pm["emails"]
                                # If no email set yet, use first PubMed email
                                if not researcher_doc.get("email") and pm["emails"]:
                                    researcher_doc["email"] = pm["emails"][0]
                                    researcher_doc["email_source"] = "pubmed"

                            # PubMed phone numbers
                            if pm.get("phone_numbers"):
                                researcher_doc["pubmed_phones"] = pm["phone_numbers"]

                        # Extract ORCID fields to top level (keep full data in orcid_data)
                        if "orcid_data" in author:
                            # ORCID is already set above from various sources, but ensure it's set
                            if author.get("orcid") and not researcher_doc.get("orcid"):
                                researcher_doc["orcid"] = author["orcid"]

                            # Store the full ORCID data (person, works, employments, educations)
                            researcher_doc["orcid_data"] = author["orcid_data"]

                            # Add ORCID-derived fields for easy querying
                            if author.get("orcid_works_count"):
                                researcher_doc["orcid_works_count"] = author["orcid_works_count"]
                            if author.get("orcid_current_employer"):
                                researcher_doc["orcid_current_employer"] = author["orcid_current_employer"]

                        # Build structured affiliations array from all sources
                        # Format: OpenAlex-style with institution details and years
                        affiliations_array = []
                        seen_institutions = set()  # Track by ROR ID to avoid duplicates

                        # 1. OpenAlex Author API affiliations (has years and full institution data)
                        if "openalex" in author and "affiliations" in author["openalex"]:
                            for aff in author["openalex"]["affiliations"]:
                                inst = aff.get("institution", {})
                                ror_id = inst.get("ror")

                                if ror_id and ror_id not in seen_institutions:
                                    affiliations_array.append({
                                        "institution": {
                                            "id": inst.get("id"),
                                            "ror": ror_id,
                                            "display_name": inst.get("display_name"),
                                            "country_code": inst.get("country_code"),
                                            "type": inst.get("type"),
                                        },
                                        "years": aff.get("years", []),
                                        "source": "openalex_author"
                                    })
                                    seen_institutions.add(ror_id)

                        # 2. OpenAlex Authorship affiliations (from articles, no years but has institution)
                        if "affiliations" in author:
                            for aff in author["affiliations"]:
                                ror_id = aff.get("ror_id")

                                # Only add if not already seen
                                if aff.get("source") == "openalex" and ror_id:
                                    if ror_id not in seen_institutions:
                                        affiliations_array.append({
                                            "institution": {
                                                "id": None,  # Not available in authorship data
                                                "ror": ror_id,
                                                "display_name": aff.get("name") or aff.get("institution"),
                                                "country_code": aff.get("country"),
                                                "type": None,
                                            },
                                            "years": [],  # Not available in authorship data
                                            "source": "openalex_authorship"
                                        })
                                        seen_institutions.add(ror_id)

                        # 3. PubMed affiliations (text only, no structure)
                        if "pubmed" in author and author["pubmed"].get("affiliations"):
                            for aff_text in author["pubmed"]["affiliations"]:
                                # Add as unstructured affiliation
                                affiliations_array.append({
                                    "institution": {
                                        "id": None,
                                        "ror": None,
                                        "display_name": aff_text,
                                        "country_code": None,
                                        "type": None,
                                    },
                                    "years": [],
                                    "source": "pubmed"
                                })

                        # Store affiliations array (only if we have data)
                        if affiliations_array:
                            researcher_doc["affiliations"] = affiliations_array

                        # Set current_affiliation from first affiliation (if not already set)
                        if not researcher_doc.get("current_affiliation") and affiliations_array:
                            first_aff = affiliations_array[0]
                            inst = first_aff.get("institution", {})

                            if inst.get("display_name"):
                                researcher_doc["current_affiliation"] = inst["display_name"]
                            if inst.get("ror"):
                                researcher_doc["affiliation_ror"] = inst["ror"]
                            if inst.get("country_code"):
                                researcher_doc["affiliation_country"] = inst["country_code"]

                        # Normalize name into person object and other_names
                        try:
                            from operations.name_normalization import normalize_researcher_name

                            normalized_name = normalize_researcher_name(
                                researcher_doc,
                                use_namsor=True,  # Enable NamSor for name splitting
                                namsor_client=namsor_client  # Reuse client for efficiency
                            )

                            if normalized_name and "person" in normalized_name:
                                researcher_doc["person"] = normalized_name["person"]
                                researcher_doc["other_names"] = normalized_name.get("other_names", [])
                                logger.debug(
                                    f"Normalized name for {author.get('name')} "
                                    f"from {normalized_name['person'].get('source')}"
                                )
                        except Exception as e:
                            logger.warning(f"Name normalization failed for {author.get('name')}: {e}")

                        # Use upsert based on authorId
                        authors_collection.update_one(
                            {"authorId": author_id},
                            {"$set": researcher_doc},
                            upsert=True
                        )
                    authors_stored = len(all_authors)
                    logger.info(f"Stored {authors_stored} authors to MongoDB")

            except Exception as e:
                error_msg = f"Error storing to MongoDB: {e}"
                logger.error(error_msg)
                errors.append(error_msg)

        return {
            "success": True,
            "papers_found": papers_found,
            "papers_enriched_s2": papers_enriched_s2,
            "papers_filtered": papers_filtered,  # Papers skipped (already in DB)
            "papers_enriched_pubmed": papers_enriched_pubmed,
            "papers_enriched_openalex": papers_enriched_openalex,
            "papers_downloaded": papers_downloaded,
            "emails_extracted": emails_extracted,
            "emails_matched": emails_matched,
            "email_conflicts": email_conflicts,
            "authors_enriched": authors_enriched,
            "relationships_created": relationships_created,
            "papers_canonicalized": papers_canonicalized,
            "conflicts_detected": conflicts_detected,
            "papers_stored": papers_stored,
            "authors_stored": authors_stored,
            "papers": all_papers,
            "errors": errors,
        }

    except Exception as e:
        error_msg = f"Error fetching papers: {e}"
        logger.error(error_msg)
        return {
            "success": False,
            "papers_found": papers_found,
            "papers_enriched_s2": papers_enriched_s2,
            "papers_enriched_pubmed": papers_enriched_pubmed,
            "papers_enriched_openalex": papers_enriched_openalex,
            "papers_downloaded": papers_downloaded,
            "emails_extracted": emails_extracted,
            "emails_matched": emails_matched,
            "email_conflicts": email_conflicts,
            "authors_enriched": authors_enriched,
            "relationships_created": 0,
            "papers_canonicalized": 0,
            "conflicts_detected": 0,
            "papers_stored": papers_stored,
            "authors_stored": authors_stored,
            "papers": [],
            "errors": [error_msg],
        }


# Backward compatibility: keep old function names as aliases
def fetch_arxiv_papers(query: str, max_articles: int = 100, **kwargs) -> Dict[str, Any]:
    """Deprecated: Use fetch_academic_papers instead. Kept for backward compatibility."""
