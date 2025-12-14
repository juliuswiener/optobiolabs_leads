"""
Pydantic model for Organization entities.

Represents universities, research institutes, companies, and other organizations.
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, HttpUrl, Field, field_validator

# Use string for MongoDB ObjectId
PyObjectId = str


class OrganizationLocation(BaseModel):
    """Geographic location of organization."""

    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class Organization(BaseModel):
    """
    Organization model.

    Represents universities, research institutes, companies, and other
    organizations that researchers are affiliated with.
    """

    # MongoDB ID
    id: Optional[PyObjectId] = Field(None, alias="_id")

    # Core fields
    name: str = Field(..., min_length=1, description="Organization name")
    aliases: List[str] = Field(
        default_factory=list, description="Alternative names and abbreviations"
    )

    # Type
    type: str = Field(
        default="other",
        description="Organization type (university, company, research_institute, government, hospital, other)",
    )

    # Identifiers
    ror_id: Optional[str] = Field(
        None, description="Research Organization Registry (ROR) ID"
    )
    grid_id: Optional[str] = Field(None, description="Global Research Identifier Database (GRID) ID")
    wikidata_id: Optional[str] = Field(None, description="Wikidata ID")

    # Web presence
    website: Optional[HttpUrl] = None
    wikipedia_url: Optional[HttpUrl] = None

    # Location
    location: Optional[OrganizationLocation] = None

    # Details
    description: Optional[str] = None
    founded_year: Optional[int] = Field(None, ge=1000, le=datetime.now().year + 1)
    member_count: Optional[int] = Field(None, ge=0, description="Number of members/employees")

    # Relationships
    parent_organization_id: Optional[PyObjectId] = Field(
        None, description="Parent organization (e.g., university for a department)"
    )
    affiliated_lead_ids: List[PyObjectId] = Field(
        default_factory=list, description="IDs of affiliated researchers"
    )

    # Enrichment data
    ror_data: Optional[Dict[str, Any]] = Field(None, description="Raw data from ROR API")

    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    # Config
    class Config:
        populate_by_name = True
        extra = "allow"
        json_encoders = {
            datetime: lambda v: v.isoformat(),
        }
        arbitrary_types_allowed = True

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        """
        Validate organization type is valid.
        """
        valid_types = [
            "university",
            "company",
            "research_institute",
            "government",
            "hospital",
            "other",
        ]
        if v not in valid_types:
            raise ValueError(
                f"Invalid organization type: {v}. Must be one of {valid_types}"
            )
        return v

    @field_validator("ror_id")
    @classmethod
    def validate_ror_id(cls, v: Optional[str]) -> Optional[str]:
        """
        Validate ROR ID format.
        """
        if v and not v.startswith("https://ror.org/"):
            # Try to fix common format issues
            if v.startswith("ror.org/"):
                v = "https://" + v
            elif v.startswith("0"):  # ROR IDs start with 0
                v = f"https://ror.org/{v}"
            else:
                raise ValueError(
                    f"Invalid ROR ID format: {v}. Must start with 'https://ror.org/'"
                )
        return v

    def to_mongo(self) -> Dict[str, Any]:
        """
        Convert to MongoDB document format.

        Returns:
            Dict suitable for MongoDB insertion
        """
        data = self.model_dump(by_alias=True, exclude_none=False)

        # Convert ObjectId fields
        if self.id:
            data["_id"] = self.id

        return data

    @classmethod
    def from_mongo(cls, data: Dict[str, Any]) -> "Organization":
        """
        Create Organization instance from MongoDB document.

        Args:
            data: MongoDB document

        Returns:
            Organization instance
        """
        if "_id" in data and not isinstance(data["_id"], str):
            data["_id"] = str(data["_id"])

        return cls(**data)

    def get_display_name(self) -> str:
        """
        Get display name (includes first alias if available).

        Returns:
            Display name string
        """
        if self.aliases:
            return f"{self.name} ({self.aliases[0]})"
        return self.name

    def get_location_string(self) -> Optional[str]:
        """
        Get formatted location string.

        Returns:
            Formatted location (e.g., "Cambridge, MA, USA")
        """
        if not self.location:
            return None

        parts = []
        if self.location.city:
            parts.append(self.location.city)
        if self.location.state:
            parts.append(self.location.state)
        if self.location.country:
            parts.append(self.location.country)

        return ", ".join(parts) if parts else None
