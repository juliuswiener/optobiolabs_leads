"""
Article entity definition.
"""

from typing import Optional, List
from pydantic import BaseModel
from core.interfaces.repository import Entity


class Article(BaseModel, Entity):
    """Domain entity representing a research article"""

    # Fields from ResearchArticle model in pydantic_models.py
    title: Optional[str] = None
    abstract: Optional[str] = None
    authors: Optional[List[str]] = None
    publication_date: Optional[str] = None
    journal: Optional[str] = None
    doi: Optional[str] = None
    source: Optional[str] = None
    retrieved_at: Optional[str] = None

    # Entity base properties
    _id: Optional[str] = None

    @property
    def id(self) -> Optional[str]:
        return self._id
