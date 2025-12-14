"""Demographics model from NAMSOR enrichment."""

from pydantic import BaseModel


class Demographics(BaseModel):
    """Demographic information inferred from name."""

    gender: str | None = None  # male, female, unknown
    gender_confidence: float | None = None
    name_type: str | None = None  # real, person, organization
    country_origin: str | None = None
    region_origin: str | None = None
