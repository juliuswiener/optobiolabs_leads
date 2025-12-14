"""Extracted profile models from web pages."""

from pydantic import BaseModel


class SocialMediaLink(BaseModel):
    """Social media profile link."""

    platform: str  # GitHub, Twitter, LinkedIn, ResearchGate
    url: str


class ExtractedProfile(BaseModel):
    """Structured profile extracted from web page."""

    name: str | None = None
    is_primary_researcher: bool = False
    role: str | None = None
    email: str | None = None
    phones: list[str] = []
    institution: str | None = None
    department: str | None = None
    research_group: str | None = None
    address: str | None = None
    room_number: str | None = None
    is_retired: bool = False
    research_fields: list[str] = []
    social_media: list[SocialMediaLink] = []
