"""
Lead entity definition.
"""

from typing import Optional, List
from pydantic import BaseModel
from core.interfaces.repository import Entity


class Lead(BaseModel, Entity):
    """Domain entity representing a research lead"""

    # Fields from Lead model in pydantic_models.py
    name: str
    email: Optional[str] = None
    linkedin_url: Optional[str] = None
    lab_url: Optional[str] = None
    source: Optional[str] = None
    created_at: Optional[str] = None
    source_article_doi: Optional[str] = None
    extracted_from_url: Optional[str] = None
    extracted_role: Optional[str] = None
    extracted_research_fields: Optional[List[str]] = None

    # NEW: Scoring fields
    data_completeness_score: Optional[float] = None
    fit_score: Optional[float] = None

    # NEW: Connection Tracking and Organization Links
    connections: List[dict] = []
    organization_links: List[dict] = []

    # Metadata for connection tracking
    last_connection_update: Optional[str] = None
    last_organization_update: Optional[str] = None

    # Nested ProxyCurl data
    proxycurl_person_data: Optional[dict] = None

    # NEW: LLM-generated summary field
    summary: Optional[str] = None

    # Entity base properties
    _id: Optional[str] = None

    @property
    def id(self) -> Optional[str]:
        return self._id
