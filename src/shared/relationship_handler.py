"""Helper functions for managing researcher relationships."""

import logging
from datetime import datetime
from typing import Optional, List
from collections import defaultdict

from bson import ObjectId

from models.relationship import Relationship, RelationshipEvidence
from infrastructure.database.repositories.relationship_repository import RelationshipRepository

logger = logging.getLogger(__name__)


def calculate_strength(relationship_type: str, evidence: List[RelationshipEvidence]) -> float:
    """
    Calculate relationship strength based on type and evidence.

    Args:
        relationship_type: Type of relationship
        evidence: List of evidence supporting the relationship

    Returns:
        Strength score between 0.0 and 1.0
    """
    evidence_count = len(evidence)

    if relationship_type == "co_author":
        # More co-authored papers = stronger relationship
        if evidence_count >= 5:
            return 1.0
        elif evidence_count >= 3:
            return 0.8
        elif evidence_count >= 2:
            return 0.6
        else:
            return 0.4

    elif relationship_type == "same_lab":
        # Same lab is inherently strong
        return 0.9

    elif relationship_type == "advisor_advisee":
        # Very strong relationship
        return 1.0

    elif relationship_type == "same_department":
        # Moderate - they likely know each other
        return 0.5

    elif relationship_type == "same_institution":
        # Weak - may not know each other
        return 0.2

    elif relationship_type == "collaborator":
        # Based on number of collaborations
        if evidence_count >= 3:
            return 0.9
        elif evidence_count >= 2:
            return 0.7
        else:
            return 0.5

    else:
        return 0.3


def upsert_relationship(
    lead_id_a: ObjectId,
    lead_id_b: ObjectId,
    relationship_type: str,
    evidence: RelationshipEvidence,
    strength: Optional[float] = None,
) -> bool:
    """
    Create or update a relationship between two leads.

    - Ensures consistent ordering (smaller ObjectId first)
    - Adds evidence to existing relationship or creates new
    - Recalculates strength based on all evidence

    Args:
        lead_id_a: First lead ID
        lead_id_b: Second lead ID
        relationship_type: Type of relationship
        evidence: Evidence supporting the relationship
        strength: Optional manual strength override (0.0 - 1.0)

    Returns:
        True if relationship was created/updated successfully
    """
    # Don't create self-relationships
    if lead_id_a == lead_id_b:
        logger.warning(f"Attempted to create self-relationship for lead {lead_id_a}")
        return False

    # Consistent ordering to avoid duplicates
    if str(lead_id_a) > str(lead_id_b):
        lead_id_a, lead_id_b = lead_id_b, lead_id_a

    try:
        repo = RelationshipRepository()
        existing = repo.find_by_leads(lead_id_a, lead_id_b, relationship_type)

        if existing:
            # Check if this evidence already exists
            evidence_exists = any(
                e.source == evidence.source and e.source_id == evidence.source_id
                for e in existing.evidence
            )

            if evidence_exists:
                logger.debug(
                    f"Evidence already exists for relationship {existing.id}: "
                    f"{evidence.source}:{evidence.source_id}"
                )
                return True

            # Add new evidence
            all_evidence = existing.evidence + [evidence]
            new_strength = strength or calculate_strength(relationship_type, all_evidence)

            repo.add_evidence(str(existing.id), evidence)
            repo.update_strength(str(existing.id), new_strength)

            logger.info(
                f"Updated relationship {existing.id} between "
                f"{lead_id_a} and {lead_id_b} ({relationship_type})"
            )
            return True
        else:
            # Create new relationship
            new_relationship = Relationship(
                lead_id_a=lead_id_a,
                lead_id_b=lead_id_b,
                relationship_type=relationship_type,
                strength=strength or calculate_strength(relationship_type, [evidence]),
                evidence=[evidence],
                created_at=datetime.utcnow(),
            )

            relationship_id = repo.save(new_relationship)
            logger.info(
                f"Created relationship {relationship_id} between "
                f"{lead_id_a} and {lead_id_b} ({relationship_type})"
            )
            return True

    except Exception as e:
        logger.error(f"Error upserting relationship: {e}", exc_info=True)
        return False


def get_lead_relationships(
    lead_id: ObjectId, relationship_type: Optional[str] = None
) -> List[Relationship]:
    """
    Get all relationships for a lead.

    Args:
        lead_id: Lead ID to search for
        relationship_type: Optional relationship type filter

    Returns:
        List of relationships involving this lead
    """
    repo = RelationshipRepository()
    return repo.find_for_lead(lead_id, relationship_type)


def get_coauthors(lead_id: ObjectId) -> List[ObjectId]:
    """
    Get all co-author lead IDs for a lead.

    Args:
        lead_id: Lead ID to search for

    Returns:
        List of co-author lead IDs
    """
    repo = RelationshipRepository()
    return repo.get_coauthors(lead_id)


def get_lab_members(lead_id: ObjectId) -> List[ObjectId]:
    """
    Get all lab member lead IDs for a lead.

    Args:
        lead_id: Lead ID to search for

    Returns:
        List of lab member lead IDs
    """
    repo = RelationshipRepository()
    return repo.get_lab_members(lead_id)


def find_research_clusters(min_size: int = 3, min_strength: float = 0.7) -> List[List[ObjectId]]:
    """
    Find clusters of connected researchers (labs, collaborator groups).

    Uses BFS to find connected components in the relationship graph,
    considering only relationships above the strength threshold.

    Args:
        min_size: Minimum cluster size to return
        min_strength: Minimum relationship strength to consider

    Returns:
        List of clusters, each cluster is a list of lead IDs
    """
    repo = RelationshipRepository()
    strong_relationships = repo.find_strong_relationships(min_strength=min_strength, limit=10000)

    # Build adjacency list
    adjacency = defaultdict(set)
    for rel in strong_relationships:
        adjacency[rel.lead_id_a].add(rel.lead_id_b)
        adjacency[rel.lead_id_b].add(rel.lead_id_a)

    # Find connected components using BFS
    visited = set()
    clusters = []

    for lead_id in adjacency:
        if lead_id not in visited:
            cluster = []
            queue = [lead_id]
            while queue:
                current = queue.pop(0)
                if current not in visited:
                    visited.add(current)
                    cluster.append(current)
                    queue.extend(adjacency[current] - visited)

            if len(cluster) >= min_size:
                clusters.append(cluster)

    logger.info(f"Found {len(clusters)} research clusters (min_size={min_size})")
    return clusters


def calculate_network_influence(lead_id: ObjectId) -> float:
    """
    Calculate network influence score for a lead.

    Score based on:
    - Number of relationships
    - Strength of relationships
    - Seniority of connected leads (if available)

    Args:
        lead_id: Lead ID to calculate influence for

    Returns:
        Influence score (higher = more influential)
    """
    from infrastructure.database.repositories.lead_repository import LeadRepository

    relationships = get_lead_relationships(lead_id)

    score = 0.0
    lead_repo = LeadRepository()

    for rel in relationships:
        other_id = rel.lead_id_b if rel.lead_id_a == lead_id else rel.lead_id_a
        other_lead = lead_repo.find_one({"_id": other_id})

        if other_lead:
            # Weight by relationship strength
            rel_score = rel.strength

            # Boost if connected to PI or decision maker
            if other_lead.get("is_pi"):
                rel_score *= 1.5
            elif other_lead.get("seniority") == "decision_maker":
                rel_score *= 1.3

            score += rel_score

    logger.debug(f"Network influence score for {lead_id}: {score:.2f}")
    return score


def find_same_lab_relationships(lead_id: ObjectId, lab_url: str) -> List[ObjectId]:
    """
    Find other leads with the same lab_url and create relationships.

    Args:
        lead_id: Lead ID that just got a lab_url
        lab_url: Lab website URL

    Returns:
        List of other lead IDs in the same lab
    """
    from infrastructure.database.repositories.lead_repository import LeadRepository

    lead_repo = LeadRepository()
    other_leads = lead_repo.find_many({"lab_url": lab_url, "_id": {"$ne": lead_id}}, limit=100)

    same_lab_lead_ids = []

    for other in other_leads:
        other_id = other.get("_id")
        if other_id:
            # Create relationship
            evidence = RelationshipEvidence(
                source="lab_url",
                source_id=lab_url,
                details=f"Share lab website: {lab_url}",
                detected_at=datetime.utcnow(),
            )

            success = upsert_relationship(
                lead_id_a=lead_id,
                lead_id_b=other_id,
                relationship_type="same_lab",
                evidence=evidence,
            )

            if success:
                same_lab_lead_ids.append(other_id)

    logger.info(
        f"Created {len(same_lab_lead_ids)} same_lab relationships "
        f"for lead {lead_id} (lab: {lab_url})"
    )
    return same_lab_lead_ids


def create_coauthor_relationships(
    article_id: str, article_title: str, pub_year: int, author_lead_ids: List[ObjectId]
) -> int:
    """
    Create co-author relationships between all authors of a paper.

    Args:
        article_id: Article MongoDB ID
        article_title: Article title
        pub_year: Publication year
        author_lead_ids: List of lead IDs for all authors

    Returns:
        Number of relationships created/updated
    """
    if len(author_lead_ids) < 2:
        logger.debug(f"Article {article_id} has < 2 authors, skipping co-author relationships")
        return 0

    relationships_created = 0

    for i, lead_a in enumerate(author_lead_ids):
        for lead_b in author_lead_ids[i + 1 :]:
            evidence = RelationshipEvidence(
                source="paper",
                source_id=article_id,
                details=f"Co-authored '{article_title}' ({pub_year})",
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
        f"Created/updated {relationships_created} co-author relationships "
        f"for article {article_id}"
    )
    return relationships_created
