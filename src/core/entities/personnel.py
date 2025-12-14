"""
Personnel entity for storing extracted researcher information.
"""

from typing import List, Optional
from pydantic import BaseModel


class SocialLink(BaseModel):
    """A model for a social media profile link."""

    platform: str
    url: str


class PersonDetail(BaseModel):
    """A model for a person's details extracted from a webpage."""

    name: str
    is_primary_researcher: bool = False
    role: Optional[str] = None
    email: Optional[str] = None
    phones: List[str] = []
    institution: Optional[str] = None
    department: Optional[str] = None
    research_group: Optional[str] = None
    address: Optional[str] = None
    room_number: Optional[str] = None
    is_retired: bool = False
    research_fields: List[str] = []
    social_media: List[SocialLink] = []


class NavigationLink(BaseModel):
    """A navigation link that may contain personnel/team/contact information."""

    url: str
    text: str
    link_type: str  # e.g., "team", "people", "contact", "staff", "faculty", "personnel"
    reasoning: Optional[str] = None  # Why this link might have personnel info


class PersonnelExtractionResult(BaseModel):
    """Result of personnel extraction from a webpage."""

    personnel: List[PersonDetail] = []
    navigation_links: List[NavigationLink] = []  # Links from nav that may have more personnel
