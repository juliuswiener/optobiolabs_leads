"""
Operations for building researcher relationship graphs from enriched data.

This module extracts relationships from enriched papers and creates/updates
relationship edges in the database. Relationships include:
- Co-authorship (from papers)
- Same lab (from institutional affiliations with ROR IDs)
- Same institution (from author affiliations)
"""

import logging
from typing import Dict, Any, List, Optional, Set, Tuple
from datetime import datetime
from collections import defaultdict

from bson import ObjectId

from models.relationship import RelationshipEvidence
from shared.relationship_handler import upsert_relationship
from infrastructure.database.repositories.lead_repository import LeadRepository

logger = logging.getLogger(__name__)


def extract_author_name(author: Dict[str, Any]) -> str:
    """
    Extract author name from various enrichment source formats.

    Args:
        author: Author dict from any source (S2, PubMed, OpenAlex)

    Returns:
        Author name string
    """
    # Try different name fields
    if isinstance(author, str):
        return author

    return (
        author.get("name") or
        author.get("display_name") or
        author.get("author", {}).get("display_name") or
        "Unknown"
    )


def find_or_create_lead(name: str, additional_info: Optional[Dict[str, Any]] = None) -> Optional[ObjectId]:
    """
    Find existing lead by name or create a new one.

    Args:
        name: Author/researcher name
        additional_info: Optional additional information (affiliation, orcid, etc.)

    Returns:
        Lead ObjectId or None if creation fails
    """
    lead_repo = LeadRepository()

    # Try to find existing lead by exact name match
    existing = lead_repo.find_one({"name": name})
    if existing:
        return existing.get("_id")

    # Create new lead using direct MongoDB insertion
    lead_data = {
        "name": name,
        "source": "auto_relationship_extraction",
        "created_at": datetime.utcnow(),
    }

    # Add additional info if provided
    if additional_info:
        if additional_info.get("affiliation"):
            lead_data["affiliation"] = additional_info["affiliation"]
        if additional_info.get("orcid"):
            lead_data["external_ids"] = {"orcid": additional_info["orcid"]}
        if additional_info.get("semantic_scholar_id"):
            lead_data.setdefault("external_ids", {})["semantic_scholar"] = additional_info["semantic_scholar_id"]
        if additional_info.get("openalex_id"):
            lead_data.setdefault("external_ids", {})["openalex"] = additional_info["openalex_id"]

    try:
        # Insert directly via the repository's collection
        result = lead_repo._collection.insert_one(lead_data)
        lead_id = result.inserted_id
        logger.info(f"Created new lead for author: {name} (ID: {lead_id})")
        return lead_id
    except Exception as e:
        logger.error(f"Failed to create lead for {name}: {e}")
        return None


def build_coauthor_relationships(paper: Dict[str, Any]) -> int:
    """
    Build co-author relationships from a single enriched paper.

    Extracts authors from Semantic Scholar, PubMed, and OpenAlex data,
    finds/creates leads for each author, and creates co-author relationships.

    Args:
        paper: Enriched paper dict with semantic_scholar, pubmed, openalex data

    Returns:
        Number of relationships created/updated
    """
    # Extract authors from all sources
    authors = []
    author_info = {}  # name -> additional info

    # Get paper metadata for evidence
    paper_id = str(paper.get("_id", "unknown"))
    title = (
        paper.get("searxng_title") or
        paper.get("title") or
        paper.get("semantic_scholar", {}).get("title") or
        "Unknown paper"
    )

    # Year for evidence
    year = (
        paper.get("semantic_scholar", {}).get("year") or
        paper.get("openalex", {}).get("publication_year") or
        datetime.utcnow().year
    )

    # Extract from Semantic Scholar
    if "semantic_scholar" in paper:
        s2_authors = paper["semantic_scholar"].get("authors", [])
        for author in s2_authors:
            name = extract_author_name(author)
            if name and name != "Unknown":
                authors.append(name)
                author_info[name] = {
                    "semantic_scholar_id": author.get("authorId"),
                }

    # Extract from OpenAlex (has institutional affiliations)
    if "openalex" in paper:
        oa_authorships = paper["openalex"].get("authorships", [])
        for authorship in oa_authorships:
            author = authorship.get("author", {})
            name = author.get("display_name")
            if name and name != "Unknown":
                if name not in authors:
                    authors.append(name)

                # Add OpenAlex-specific info
                author_info.setdefault(name, {}).update({
                    "openalex_id": author.get("id"),
                    "orcid": author.get("orcid"),
                })

                # Add first institution as affiliation
                institutions = authorship.get("institutions", [])
                if institutions:
                    author_info[name]["affiliation"] = institutions[0].get("display_name")
                    author_info[name]["ror_id"] = institutions[0].get("ror")

    # Extract from PubMed
    if "pubmed" in paper:
        pm_authors = paper["pubmed"].get("authors", [])
        for author in pm_authors:
            name = author.get("name")
            if name and name != "Unknown":
                if name not in authors:
                    authors.append(name)

                # Add PubMed-specific info
                affiliations = author.get("affiliations", [])
                if affiliations:
                    author_info.setdefault(name, {})["affiliation"] = affiliations[0]

                # Add email if available
                emails = author.get("emails", [])
                if emails:
                    author_info.setdefault(name, {})["email"] = emails[0]

    # Remove duplicates while preserving order
    authors = list(dict.fromkeys(authors))

    if len(authors) < 2:
        logger.debug(f"Paper {paper_id} has < 2 authors, skipping co-author relationships")
        return 0

    # Find or create leads for all authors
    author_lead_ids = []
    for author_name in authors:
        lead_id = find_or_create_lead(author_name, author_info.get(author_name))
        if lead_id:
            author_lead_ids.append(lead_id)

    if len(author_lead_ids) < 2:
        logger.debug(f"Could not create leads for enough authors in paper {paper_id}")
        return 0

    # Create co-author relationships (all pairs)
    relationships_created = 0
    for i, lead_a in enumerate(author_lead_ids):
        for lead_b in author_lead_ids[i + 1:]:
            evidence = RelationshipEvidence(
                source="paper",
                source_id=paper_id,
                details=f"Co-authored '{title[:50]}...' ({year})",
                detected_at=datetime.utcnow(),
            )

            success = upsert_relationship(
                lead_id_a=lead_a,
                lead_id_b=lead_b,
                relationship_type="co_author",
                evidence=evidence,
            )

            if success:
                relationships_created += 1

    logger.info(
        f"Created {relationships_created} co-author relationships for paper {paper_id} "
        f"({len(author_lead_ids)} authors)"
    )
    return relationships_created


def build_institutional_relationships(paper: Dict[str, Any]) -> int:
    """
    Build same_lab and same_institution relationships from institutional affiliations.

    Uses ROR IDs and institution names from OpenAlex authorships to identify
    researchers at the same institution or lab.

    Args:
        paper: Enriched paper dict with openalex data

    Returns:
        Number of relationships created/updated
    """
    if "openalex" not in paper:
        return 0

    authorships = paper["openalex"].get("authorships", [])
    if len(authorships) < 2:
        return 0

    # Group authors by institution (using ROR ID for precision)
    authors_by_institution: Dict[str, List[Tuple[str, ObjectId]]] = defaultdict(list)

    for authorship in authorships:
        author = authorship.get("author", {})
        author_name = author.get("display_name")

        if not author_name:
            continue

        # Find or create lead
        author_info = {
            "openalex_id": author.get("id"),
            "orcid": author.get("orcid"),
        }

        institutions = authorship.get("institutions", [])
        if institutions:
            author_info["affiliation"] = institutions[0].get("display_name")

        lead_id = find_or_create_lead(author_name, author_info)
        if not lead_id:
            continue

        # Group by each institution this author is affiliated with
        for institution in institutions:
            ror_id = institution.get("ror")
            inst_name = institution.get("display_name")

            if ror_id:
                # Use ROR ID as key for precise matching
                authors_by_institution[ror_id].append((inst_name, lead_id))
            elif inst_name:
                # Fallback to institution name
                authors_by_institution[f"name:{inst_name}"].append((inst_name, lead_id))

    # Create same_institution relationships for authors at the same institution
    relationships_created = 0
    paper_id = str(paper.get("_id", "unknown"))

    for institution_key, author_pairs in authors_by_institution.items():
        if len(author_pairs) < 2:
            continue

        inst_name = author_pairs[0][0]  # Get institution name from first author

        # Create relationships between all pairs at this institution
        for i, (_, lead_a) in enumerate(author_pairs):
            for _, lead_b in author_pairs[i + 1:]:
                evidence = RelationshipEvidence(
                    source="institutional_affiliation",
                    source_id=paper_id,
                    details=f"Both affiliated with {inst_name} (ROR: {institution_key})",
                    detected_at=datetime.utcnow(),
                )

                success = upsert_relationship(
                    lead_id_a=lead_a,
                    lead_id_b=lead_b,
                    relationship_type="same_institution",
                    evidence=evidence,
                )

                if success:
                    relationships_created += 1

    logger.info(
        f"Created {relationships_created} institutional relationships for paper {paper_id}"
    )
    return relationships_created


def build_relationships_from_papers(
    papers: List[Dict[str, Any]],
    include_coauthors: bool = True,
    include_institutions: bool = True,
) -> Dict[str, int]:
    """
    Build all relationships from a batch of enriched papers.

    Args:
        papers: List of enriched paper dicts
        include_coauthors: Whether to extract co-author relationships
        include_institutions: Whether to extract institutional relationships

    Returns:
        Statistics dict with counts
    """
    stats = {
        "papers_processed": 0,
        "coauthor_relationships": 0,
        "institutional_relationships": 0,
        "total_relationships": 0,
        "errors": 0,
    }

    for paper in papers:
        try:
            if include_coauthors:
                coauthor_count = build_coauthor_relationships(paper)
                stats["coauthor_relationships"] += coauthor_count

            if include_institutions:
                inst_count = build_institutional_relationships(paper)
                stats["institutional_relationships"] += inst_count

            stats["papers_processed"] += 1
        except Exception as e:
            logger.error(f"Error building relationships for paper {paper.get('_id')}: {e}", exc_info=True)
            stats["errors"] += 1

    stats["total_relationships"] = (
        stats["coauthor_relationships"] + stats["institutional_relationships"]
    )

    logger.info(
        f"Relationship building complete: {stats['total_relationships']} relationships "
        f"from {stats['papers_processed']} papers "
        f"({stats['coauthor_relationships']} co-author, {stats['institutional_relationships']} institutional)"
    )

    return stats
