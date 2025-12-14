"""
Author network discovery operations.

This module discovers new researcher leads through academic networks:
1. Co-authors: Researchers who collaborated with known researchers
2. Citing authors: Researchers who cited papers by known researchers
3. Referenced authors: Researchers whose papers were referenced

All discovered authors are treated as potential leads.
"""

import logging
import os
from typing import Dict, List, Any, Optional, Set
from collections import defaultdict

from semanticscholar import SemanticScholar
from semanticscholar.SemanticScholarException import ObjectNotFoundException

logger = logging.getLogger(__name__)


def _get_semantic_scholar_client(api_key: Optional[str] = None) -> SemanticScholar:
    """
    Get SemanticScholar client with API key from environment if not provided.

    Args:
        api_key: Optional API key. If not provided, reads from SEMANTIC_SCHOLAR_API_KEY env var.

    Returns:
        SemanticScholar client instance
    """
    if api_key is None:
        api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")

    if api_key:
        logger.debug("Using Semantic Scholar API key")
        return SemanticScholar(api_key=api_key)
    else:
        logger.debug("Using Semantic Scholar without API key (rate limited)")
        return SemanticScholar()


def search_author_by_name(
    name: str,
    sch: Optional[SemanticScholar] = None,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """
    Search for authors by name in Semantic Scholar.

    Args:
        name: Author name to search
        sch: SemanticScholar client (creates new if None, uses API key from env)
        limit: Max results to return

    Returns:
        List of author dicts matching the name

    Example:
        >>> authors = search_author_by_name("Karl Deisseroth")
        >>> print(authors[0]['name'], authors[0]['authorId'])
    """
    if sch is None:
        sch = _get_semantic_scholar_client()

    try:
        results = sch.search_author(
            name,
            fields=["authorId", "name", "affiliations", "paperCount", "citationCount", "hIndex"],
            limit=limit
        )
        return [author.raw_data for author in results]
    except Exception as e:
        logger.error(f"Error searching for author '{name}': {e}")
        return []


def get_author_papers(
    author_id: str,
    sch: Optional[SemanticScholar] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """
    Get papers by an author.

    Args:
        author_id: Semantic Scholar author ID
        sch: SemanticScholar client (creates new if None, uses API key from env)
        limit: Max papers to retrieve

    Returns:
        List of paper dicts with authors field

    Example:
        >>> papers = get_author_papers("1234567")
        >>> for paper in papers:
        ...     print(paper['title'], len(paper['authors']))
    """
    if sch is None:
        sch = _get_semantic_scholar_client()

    try:
        papers = sch.get_author_papers(
            author_id,
            fields=[
                "paperId",
                "title",
                "year",
                "authors",  # Include authors for co-author extraction
                "citationCount",
                "referenceCount",
            ],
            limit=limit
        )
        return [paper.raw_data for paper in papers]
    except Exception as e:
        logger.error(f"Error fetching papers for author {author_id}: {e}")
        return []


def extract_co_authors(
    papers: List[Dict[str, Any]],
    exclude_author_ids: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Extract all co-authors from a list of papers.

    Args:
        papers: List of paper dicts with 'authors' field
        exclude_author_ids: Set of author IDs to exclude (e.g., the original author)

    Returns:
        List of unique co-author dicts with aggregated stats

    Example:
        >>> papers = get_author_papers("1234567")
        >>> co_authors = extract_co_authors(papers, exclude_author_ids={"1234567"})
        >>> for author in co_authors:
        ...     print(f"{author['name']}: {author['collaboration_count']} papers")
    """
    if exclude_author_ids is None:
        exclude_author_ids = set()

    # Track co-authors and count collaborations
    co_author_map = {}  # authorId -> author data
    collaboration_counts = defaultdict(int)  # authorId -> count

    for paper in papers:
        authors = paper.get("authors", [])

        for author in authors:
            author_id = author.get("authorId")
            if not author_id or author_id in exclude_author_ids:
                continue

            # First time seeing this co-author
            if author_id not in co_author_map:
                co_author_map[author_id] = {
                    "authorId": author_id,
                    "name": author.get("name"),
                    "affiliations": author.get("affiliations", []),
                    "source": "co_author",
                }

            # Increment collaboration count
            collaboration_counts[author_id] += 1

    # Add collaboration counts and convert to list
    co_authors = []
    for author_id, author_data in co_author_map.items():
        author_data["collaboration_count"] = collaboration_counts[author_id]
        co_authors.append(author_data)

    # Sort by collaboration count (most collaborations first)
    co_authors.sort(key=lambda x: x["collaboration_count"], reverse=True)

    return co_authors


def get_citing_authors(
    papers: List[Dict[str, Any]],
    sch: Optional[SemanticScholar] = None,
    max_citations_per_paper: int = 20,
    exclude_author_ids: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Get authors who cited the given papers.

    Args:
        papers: List of paper dicts with 'paperId' field
        sch: SemanticScholar client (creates new if None, uses API key from env)
        max_citations_per_paper: Max citations to fetch per paper
        exclude_author_ids: Author IDs to exclude

    Returns:
        List of unique citing author dicts

    Example:
        >>> papers = get_author_papers("1234567", limit=5)
        >>> citing = get_citing_authors(papers, max_citations_per_paper=10)
        >>> print(f"Found {len(citing)} authors who cited these papers")
    """
    if sch is None:
        sch = _get_semantic_scholar_client()

    if exclude_author_ids is None:
        exclude_author_ids = set()

    citing_author_map = {}  # authorId -> author data
    citation_counts = defaultdict(int)  # authorId -> count

    for paper in papers:
        paper_id = paper.get("paperId")
        if not paper_id:
            continue

        try:
            # Get papers that cite this paper
            citations = sch.get_paper_citations(
                paper_id,
                fields=["paperId", "title", "authors", "year"],
                limit=max_citations_per_paper
            )

            for citation in citations:
                citing_paper = citation.raw_data.get("citingPaper", {})
                authors = citing_paper.get("authors", [])

                for author in authors:
                    author_id = author.get("authorId")
                    if not author_id or author_id in exclude_author_ids:
                        continue

                    if author_id not in citing_author_map:
                        citing_author_map[author_id] = {
                            "authorId": author_id,
                            "name": author.get("name"),
                            "affiliations": author.get("affiliations", []),
                            "source": "citing_author",
                        }

                    citation_counts[author_id] += 1

        except Exception as e:
            logger.debug(f"Error fetching citations for paper {paper_id}: {e}")
            continue

    # Add citation counts and convert to list
    citing_authors = []
    for author_id, author_data in citing_author_map.items():
        author_data["citation_count"] = citation_counts[author_id]
        citing_authors.append(author_data)

    # Sort by citation count (most citations first)
    citing_authors.sort(key=lambda x: x["citation_count"], reverse=True)

    return citing_authors


def get_referenced_authors(
    papers: List[Dict[str, Any]],
    sch: Optional[SemanticScholar] = None,
    max_references_per_paper: int = 20,
    exclude_author_ids: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Get authors whose papers were referenced by the given papers.

    Args:
        papers: List of paper dicts with 'paperId' field
        sch: SemanticScholar client (creates new if None, uses API key from env)
        max_references_per_paper: Max references to fetch per paper
        exclude_author_ids: Author IDs to exclude

    Returns:
        List of unique referenced author dicts

    Example:
        >>> papers = get_author_papers("1234567", limit=5)
        >>> referenced = get_referenced_authors(papers, max_references_per_paper=10)
        >>> print(f"Found {len(referenced)} authors in references")
    """
    if sch is None:
        sch = _get_semantic_scholar_client()

    if exclude_author_ids is None:
        exclude_author_ids = set()

    referenced_author_map = {}  # authorId -> author data
    reference_counts = defaultdict(int)  # authorId -> count

    for paper in papers:
        paper_id = paper.get("paperId")
        if not paper_id:
            continue

        try:
            # Get papers referenced by this paper
            references = sch.get_paper_references(
                paper_id,
                fields=["paperId", "title", "authors", "year"],
                limit=max_references_per_paper
            )

            for reference in references:
                cited_paper = reference.raw_data.get("citedPaper", {})
                authors = cited_paper.get("authors", [])

                for author in authors:
                    author_id = author.get("authorId")
                    if not author_id or author_id in exclude_author_ids:
                        continue

                    if author_id not in referenced_author_map:
                        referenced_author_map[author_id] = {
                            "authorId": author_id,
                            "name": author.get("name"),
                            "affiliations": author.get("affiliations", []),
                            "source": "referenced_author",
                        }

                    reference_counts[author_id] += 1

        except Exception as e:
            logger.debug(f"Error fetching references for paper {paper_id}: {e}")
            continue

    # Add reference counts and convert to list
    referenced_authors = []
    for author_id, author_data in referenced_author_map.items():
        author_data["reference_count"] = reference_counts[author_id]
        referenced_authors.append(author_data)

    # Sort by reference count (most referenced first)
    referenced_authors.sort(key=lambda x: x["reference_count"], reverse=True)

    return referenced_authors


def discover_authors_via_network(
    author_name: Optional[str] = None,
    author_id: Optional[str] = None,
    api_key: Optional[str] = None,
    max_papers: int = 10,
    max_citations_per_paper: int = 20,
    max_references_per_paper: int = 20,
    include_co_authors: bool = True,
    include_citing_authors: bool = True,
    include_referenced_authors: bool = True,
) -> Dict[str, Any]:
    """
    Discover new researcher leads through academic networks.

    This function finds related researchers through:
    1. Co-authors: People who collaborated on papers
    2. Citing authors: People who cited this researcher's work
    3. Referenced authors: People whose work this researcher cited

    Args:
        author_name: Author name to search (required if author_id not provided)
        author_id: Semantic Scholar author ID (if known)
        api_key: Semantic Scholar API key (optional)
        max_papers: Max papers to fetch for the author
        max_citations_per_paper: Max citing papers to check per paper
        max_references_per_paper: Max references to check per paper
        include_co_authors: Whether to find co-authors
        include_citing_authors: Whether to find citing authors
        include_referenced_authors: Whether to find referenced authors

    Returns:
        Dict with keys:
            - author: The original author data
            - co_authors: List of co-author dicts
            - citing_authors: List of citing author dicts
            - referenced_authors: List of referenced author dicts
            - summary: Summary statistics

    Example:
        >>> result = discover_authors_via_network(
        ...     author_name="Karl Deisseroth",
        ...     max_papers=20,
        ...     max_citations_per_paper=10
        ... )
        >>> print(f"Found {len(result['co_authors'])} co-authors")
        >>> print(f"Found {len(result['citing_authors'])} citing authors")
        >>> for author in result['co_authors'][:5]:
        ...     print(f"  {author['name']}: {author['collaboration_count']} papers")
    """
    sch = _get_semantic_scholar_client(api_key=api_key)

    # Step 1: Find the author if only name provided
    if not author_id and author_name:
        logger.info(f"Searching for author: {author_name}")
        author_results = search_author_by_name(author_name, sch=sch, limit=1)

        if not author_results:
            logger.warning(f"Author not found: {author_name}")
            return {
                "author": None,
                "co_authors": [],
                "citing_authors": [],
                "referenced_authors": [],
                "summary": {"error": "Author not found"},
            }

        author_data = author_results[0]
        author_id = author_data["authorId"]
        logger.info(f"Found author: {author_data['name']} (ID: {author_id})")

    elif author_id:
        # Get author data by ID
        try:
            author = sch.get_author(
                author_id,
                fields=["authorId", "name", "affiliations", "paperCount", "citationCount", "hIndex"]
            )
            author_data = author.raw_data
        except Exception as e:
            logger.error(f"Error fetching author {author_id}: {e}")
            return {
                "author": None,
                "co_authors": [],
                "citing_authors": [],
                "referenced_authors": [],
                "summary": {"error": str(e)},
            }
    else:
        raise ValueError("Either author_name or author_id must be provided")

    # Step 2: Get author's papers
    logger.info(f"Fetching up to {max_papers} papers for {author_data['name']}")
    papers = get_author_papers(author_id, sch=sch, limit=max_papers)
    logger.info(f"Found {len(papers)} papers")

    if not papers:
        logger.warning("No papers found for author")
        return {
            "author": author_data,
            "co_authors": [],
            "citing_authors": [],
            "referenced_authors": [],
            "summary": {"papers_found": 0},
        }

    # Track this author's ID to exclude from results
    exclude_ids = {author_id}

    # Step 3: Extract co-authors
    co_authors = []
    if include_co_authors:
        logger.info("Extracting co-authors...")
        co_authors = extract_co_authors(papers, exclude_author_ids=exclude_ids)
        logger.info(f"Found {len(co_authors)} unique co-authors")

    # Step 4: Get citing authors
    citing_authors = []
    if include_citing_authors:
        logger.info("Finding citing authors...")
        citing_authors = get_citing_authors(
            papers,
            sch=sch,
            max_citations_per_paper=max_citations_per_paper,
            exclude_author_ids=exclude_ids
        )
        logger.info(f"Found {len(citing_authors)} unique citing authors")

    # Step 5: Get referenced authors
    referenced_authors = []
    if include_referenced_authors:
        logger.info("Finding referenced authors...")
        referenced_authors = get_referenced_authors(
            papers,
            sch=sch,
            max_references_per_paper=max_references_per_paper,
            exclude_author_ids=exclude_ids
        )
        logger.info(f"Found {len(referenced_authors)} unique referenced authors")

    # Step 6: Build result
    result = {
        "author": author_data,
        "papers": papers,
        "co_authors": co_authors,
        "citing_authors": citing_authors,
        "referenced_authors": referenced_authors,
        "summary": {
            "papers_analyzed": len(papers),
            "co_authors_found": len(co_authors),
            "citing_authors_found": len(citing_authors),
            "referenced_authors_found": len(referenced_authors),
            "total_new_leads": len(co_authors) + len(citing_authors) + len(referenced_authors),
        },
    }

    return result


def deduplicate_authors(
    author_lists: List[List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """
    Deduplicate authors across multiple lists.

    Combines authors from different sources (co-authors, citing, referenced)
    and tracks which sources each author came from.

    Args:
        author_lists: List of author lists to combine

    Returns:
        Deduplicated list with 'sources' field showing origin

    Example:
        >>> co_authors = [{"authorId": "123", "name": "Alice", "source": "co_author"}]
        >>> citing = [{"authorId": "123", "name": "Alice", "source": "citing_author"}]
        >>> combined = deduplicate_authors([co_authors, citing])
        >>> print(combined[0]['sources'])  # ['co_author', 'citing_author']
    """
    author_map = {}  # authorId -> combined author data

    for author_list in author_lists:
        for author in author_list:
            author_id = author.get("authorId")
            if not author_id:
                continue

            if author_id in author_map:
                # Author already seen - add source
                existing = author_map[author_id]
                if "sources" not in existing:
                    existing["sources"] = [existing.get("source", "unknown")]
                existing["sources"].append(author.get("source", "unknown"))

                # Merge counts
                for count_field in ["collaboration_count", "citation_count", "reference_count"]:
                    if count_field in author:
                        existing[count_field] = existing.get(count_field, 0) + author[count_field]

            else:
                # First time seeing this author
                author_map[author_id] = author.copy()
                author_map[author_id]["sources"] = [author.get("source", "unknown")]

    # Convert to list
    combined = list(author_map.values())

    # Sort by total appearances across sources
    combined.sort(key=lambda x: len(x.get("sources", [])), reverse=True)

    return combined
