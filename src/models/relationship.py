"""Relationship models for tracking connections between researchers."""

from datetime import datetime
from typing import Optional

from bson import ObjectId
from pydantic import BaseModel, Field


class RelationshipEvidence(BaseModel):
    """Evidence supporting a relationship between two researchers."""

    source: str  # paper, lab_url, extraction, affiliation, inference
    source_id: Optional[str] = None  # article_mongo_id, lab_url, etc.
    details: str  # Human-readable description
    detected_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat()}


class Relationship(BaseModel):
    """
    A relationship edge between two researchers.

    Relationship types:
    - co_author: Published together
    - same_lab: Share lab website or research group
    - same_department: Same department at same institution
    - same_institution: Same university/institute
    - advisor_advisee: Supervision relationship
    - collaborator: Repeated collaboration pattern
    """

    id: Optional[ObjectId] = Field(default=None, alias="_id")
    lead_id_a: ObjectId  # Smaller ObjectId (for consistent ordering)
    lead_id_b: ObjectId  # Larger ObjectId
    relationship_type: str
    strength: float = 0.0  # 0.0 - 1.0
    evidence: list[RelationshipEvidence] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None

    class Config:
        arbitrary_types_allowed = True
        json_encoders = {
            ObjectId: str,
            datetime: lambda v: v.isoformat(),
        }

    @classmethod
    def from_mongo(cls, doc: dict) -> "Relationship":
        """Create Relationship from MongoDB document."""
        if not doc:
            return None
        return cls(**doc)

    def to_mongo(self) -> dict:
        """Convert to MongoDB document."""
        data = self.model_dump(by_alias=True, exclude_none=True)
        # Convert evidence list to dicts
        if "evidence" in data:
            data["evidence"] = [
                {
                    "source": e.source,
                    "source_id": e.source_id,
                    "details": e.details,
                    "detected_at": e.detected_at,
                }
                if isinstance(e, RelationshipEvidence)
                else e
                for e in self.evidence
            ]
        return data
