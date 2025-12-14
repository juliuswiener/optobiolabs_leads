"""Social media profiles model."""

from pydantic import BaseModel


class SocialProfiles(BaseModel):
    """Collection of social media profile URLs."""

    linkedin: str | None = None
    twitter: str | None = None
    github: str | None = None
    researchgate: str | None = None
    google_scholar: str | None = None
    orcid: str | None = None
