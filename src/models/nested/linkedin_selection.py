"""LinkedIn profile selection metadata."""

from datetime import datetime
from pydantic import BaseModel


class LinkedInCandidate(BaseModel):
    """Single LinkedIn profile candidate."""

    url: str
    title: str
    snippet: str
    is_person_profile: bool
    is_correct_person: bool
    name_match: str  # full, partial, none
    affiliation_match: str  # full, partial, none
    is_researcher_role: bool
    reasoning: str
    score_100: int


class LinkedInSelection(BaseModel):
    """LinkedIn profile search and selection metadata."""

    candidates: list[LinkedInCandidate] = []
    best_url: str | None = None
    search_provider: str | None = None
    best_score: int | None = None
    min_accept_score: int = 65
    evaluated_at: datetime | None = None
