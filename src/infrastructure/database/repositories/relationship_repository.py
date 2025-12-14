"""Relationship repository implementation using the repository pattern."""

from typing import List, Optional
from bson import ObjectId

from core.interfaces.repository import MongoRepository
from models.relationship import Relationship, RelationshipEvidence


class RelationshipRepository(MongoRepository[Relationship]):
    """Repository for Relationship entities."""

    def __init__(self):
        """Initialize the RelationshipRepository."""
        super().__init__("relationships")

    def find_by_leads(
        self, lead_id_a: ObjectId, lead_id_b: ObjectId, relationship_type: Optional[str] = None
    ) -> Optional[Relationship]:
        """
        Find a relationship between two leads.

        Args:
            lead_id_a: First lead ID
            lead_id_b: Second lead ID
            relationship_type: Optional relationship type filter

        Returns:
            Relationship entity or None if not found
        """
        # Ensure consistent ordering
        if str(lead_id_a) > str(lead_id_b):
            lead_id_a, lead_id_b = lead_id_b, lead_id_a

        filter_query = {"lead_id_a": lead_id_a, "lead_id_b": lead_id_b}
        if relationship_type:
            filter_query["relationship_type"] = relationship_type

        doc = self.find_one(filter_query)
        return Relationship.from_mongo(doc) if doc else None

    def find_for_lead(
        self, lead_id: ObjectId, relationship_type: Optional[str] = None
    ) -> List[Relationship]:
        """
        Find all relationships involving a lead.

        Args:
            lead_id: Lead ID to search for
            relationship_type: Optional relationship type filter

        Returns:
            List of relationships involving this lead
        """
        filter_query = {"$or": [{"lead_id_a": lead_id}, {"lead_id_b": lead_id}]}
        if relationship_type:
            filter_query["relationship_type"] = relationship_type

        docs = self.find_many(filter_query, limit=1000)
        return [Relationship.from_mongo(doc) for doc in docs if doc]

    def find_by_type(self, relationship_type: str, limit: int = 100) -> List[Relationship]:
        """
        Find all relationships of a specific type.

        Args:
            relationship_type: Relationship type to filter by
            limit: Maximum number of results

        Returns:
            List of relationships of this type
        """
        docs = self.find_many({"relationship_type": relationship_type}, limit=limit)
        return [Relationship.from_mongo(doc) for doc in docs if doc]

    def find_strong_relationships(
        self, min_strength: float = 0.7, limit: int = 100
    ) -> List[Relationship]:
        """
        Find relationships above a strength threshold.

        Args:
            min_strength: Minimum relationship strength (0.0 - 1.0)
            limit: Maximum number of results

        Returns:
            List of strong relationships
        """
        docs = self.find_many({"strength": {"$gte": min_strength}}, limit=limit)
        return [Relationship.from_mongo(doc) for doc in docs if doc]

    def find_by_evidence_source(
        self, source: str, source_id: Optional[str] = None, limit: int = 100
    ) -> List[Relationship]:
        """
        Find relationships with specific evidence source.

        Args:
            source: Evidence source (paper, lab_url, extraction, etc.)
            source_id: Optional specific source ID
            limit: Maximum number of results

        Returns:
            List of relationships with matching evidence
        """
        filter_query = {"evidence.source": source}
        if source_id:
            filter_query["evidence.source_id"] = source_id

        docs = self.find_many(filter_query, limit=limit)
        return [Relationship.from_mongo(doc) for doc in docs if doc]

    def find_by_lab_url(self, lab_url: str) -> List[Relationship]:
        """
        Find all same_lab relationships for a specific lab URL.

        Args:
            lab_url: Lab website URL

        Returns:
            List of same_lab relationships for this lab
        """
        return self.find_by_evidence_source(source="lab_url", source_id=lab_url)

    def get_coauthors(self, lead_id: ObjectId) -> List[ObjectId]:
        """
        Get all co-author lead IDs for a lead.

        Args:
            lead_id: Lead ID to search for

        Returns:
            List of co-author lead IDs
        """
        relationships = self.find_for_lead(lead_id, relationship_type="co_author")

        coauthor_ids = []
        for rel in relationships:
            if rel.lead_id_a == lead_id:
                coauthor_ids.append(rel.lead_id_b)
            else:
                coauthor_ids.append(rel.lead_id_a)

        return coauthor_ids

    def get_lab_members(self, lead_id: ObjectId) -> List[ObjectId]:
        """
        Get all lab member lead IDs for a lead.

        Args:
            lead_id: Lead ID to search for

        Returns:
            List of lab member lead IDs
        """
        relationships = self.find_for_lead(lead_id, relationship_type="same_lab")

        member_ids = []
        for rel in relationships:
            if rel.lead_id_a == lead_id:
                member_ids.append(rel.lead_id_b)
            else:
                member_ids.append(rel.lead_id_a)

        return member_ids

    def add_evidence(
        self, relationship_id: str, evidence: RelationshipEvidence
    ) -> bool:
        """
        Add evidence to an existing relationship.

        Args:
            relationship_id: Relationship ID
            evidence: Evidence to add

        Returns:
            True if evidence was added successfully
        """
        obj_id = self._safe_object_id(relationship_id)
        if obj_id is None:
            obj_id = relationship_id

        result = self._collection.update_one(
            {"_id": obj_id},
            {
                "$push": {"evidence": evidence.model_dump()},
                "$set": {"updated_at": evidence.detected_at},
            },
        )
        return result.modified_count > 0

    def update_strength(self, relationship_id: str, new_strength: float) -> bool:
        """
        Update the strength of a relationship.

        Args:
            relationship_id: Relationship ID
            new_strength: New strength value (0.0 - 1.0)

        Returns:
            True if strength was updated successfully
        """
        from datetime import datetime

        return self.update(
            relationship_id, {"strength": new_strength, "updated_at": datetime.utcnow()}
        )
