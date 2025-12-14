"""Search metadata for discovery workflow."""

from pydantic import BaseModel


class SearchSeed(BaseModel):
    """Individual search query seed."""

    q: str
    name_variant: str
    org_hint: str | None = None


class SearchMetadata(BaseModel):
    """Metadata about search queries used for discovery."""

    seeds: list[SearchSeed] = []
