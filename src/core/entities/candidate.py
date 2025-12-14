"""
Candidate entity definition.
"""

from typing import Optional
from pydantic import BaseModel
from core.interfaces.repository import Entity


class CandidateUrl(BaseModel, Entity):
    """Domain entity representing a candidate URL"""

    # Fields based on candidate URLs collection
    url: str
    text: Optional[str] = None
    context: Optional[str] = None
    confidence_score: Optional[float] = None
    reasoning: Optional[str] = None
    status: Optional[str] = None
    discovered_at: Optional[str] = None

    # Entity base properties
    _id: Optional[str] = None

    @property
    def id(self) -> Optional[str]:
        return self._id
