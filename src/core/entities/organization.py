"""
Organization entity definition.
"""

from dataclasses import dataclass
from typing import Optional
from datetime import datetime
from core.interfaces.repository import Entity


@dataclass
class Organization(Entity):
    """Domain entity representing an organization"""

    name: str
    ror_id: Optional[str] = None
    website: Optional[str] = None
    location: Optional[str] = None
    type: Optional[str] = None
    member_count: Optional[int] = None
    founded_year: Optional[int] = None
    description: Optional[str] = None
    created_at: datetime = None
    updated_at: datetime = None
    _id: Optional[str] = None

    @property
    def id(self) -> Optional[str]:
        return self._id

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if self.updated_at is None:
            self.updated_at = datetime.utcnow()
