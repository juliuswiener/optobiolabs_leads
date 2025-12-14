"""Name and affiliation normalization models."""

from pydantic import BaseModel


class NameNormalization(BaseModel):
    """Normalized name structure."""

    original: str
    canonical: str
    first: str
    middle: list[str] = []
    last: str
    initials: str
    variants: list[str] = []


class AffiliationNormalization(BaseModel):
    """Normalized affiliation structure."""

    original: str
    normalized: str
    institution: str | None = None
    institution_normalized: str | None = None
    department: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None  # ISO 3166-1 alpha-2
    country_name: str | None = None
    institution_hint: str | None = None


class CleanData(BaseModel):
    """Cleaned and normalized lead data."""

    name: NameNormalization | None = None
    affiliation: AffiliationNormalization | None = None
