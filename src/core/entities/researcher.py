"""
Researcher entity definition.
"""

from typing import Optional
from pydantic import BaseModel
from core.interfaces.repository import Entity


class Researcher(BaseModel, Entity):
    """Domain entity representing a researcher"""

    # Fields based on researchers collection
    name: str
    affiliation: Optional[str] = None
    email: Optional[str] = None
    status: Optional[str] = None
    discovered_at: Optional[str] = None

    # Entity base properties
    _id: Optional[str] = None

    @property
    def id(self) -> Optional[str]:
        return self._id
