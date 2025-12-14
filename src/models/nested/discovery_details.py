"""Discovery details for lab URL validation."""

from pydantic import BaseModel


class DiscoveryDetails(BaseModel):
    """Details about lab URL discovery and validation."""

    score: int | None = None
    matched_criteria: list[str] = []
    website_type: str | None = None
