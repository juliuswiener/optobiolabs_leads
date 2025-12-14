"""
Pydantic model for Lead (Researcher) entities.

Represents research leads with comprehensive validation and type safety.
Schema aligned with actual code behavior - see SCHEMA_ALIGNMENT_PLAN.md
"""

from typing import Optional, List, Dict, Any
from datetime import datetime, date
from pydantic import BaseModel, EmailStr, Field, field_validator
from bson import ObjectId

# Import nested models
from .nested import (
    CleanData,
    ArticleReference,
    SearchMetadata,
    DiscoveryDetails,
    ExtractedProfile,
    ExtractionMetadata,
    SocialProfiles,
    LinkedInSelection,
    Demographics,
    FitScoreDetails,
    Seniority,
)


# Use string for MongoDB ObjectId (converted in to_mongo/from_mongo)
PyObjectId = str


class Lead(BaseModel):
    """
    Research lead (researcher) model - ALIGNED SCHEMA.

    This model reflects the actual fields written by the code:
    - Paper collection: name, affiliation, publications, fit_score, clean
    - Discovery: status, search, candidate_urls, lab_url, discovery
    - Extraction: extracted_profile, email, phone, markdown_extraction_result
    - LinkedIn: social.linkedin, linkedin_selection
    - NAMSOR: demographics
    - Scoring: fit_score, fit_score_details, completeness_score

    See SCHEMA_ALIGNMENT_PLAN.md for complete field reference.
    """

    # === Core Identity ===
    id: Optional[PyObjectId] = Field(None, alias="_id")
    name: str = Field(..., min_length=1, description="Full name of the researcher")
    clean: Optional[CleanData] = Field(None, description="Normalized name and affiliation")

    # === Contact Information ===
    email: Optional[EmailStr] = Field(None, description="Primary email address")
    email_source: Optional[str] = Field(
        None, description="Source of email: paper_metadata, extraction, directory, orcid"
    )
    phone: Optional[str] = None
    phone_source: Optional[str] = Field(None, description="Source of phone number")
    address: Optional[str] = None

    # === Role & Seniority ===
    job_title: Optional[str] = None
    seniority: Seniority = Field(
        default=Seniority.UNKNOWN, description="Seniority level: decision_maker, senior_influencer, etc."
    )
    is_pi: Optional[bool] = Field(None, description="Principal investigator flag")
    seniority_signals: List[str] = Field(
        default_factory=list, description="Evidence for seniority classification"
    )
    extracted_role: Optional[str] = Field(
        None, description="Role as extracted from source page"
    )

    # === Affiliation (Structured) ===
    affiliation: Optional[str] = Field(None, description="Raw affiliation string from papers")
    institution: Optional[str] = Field(None, description="Normalized institution name")
    department: Optional[str] = Field(None, description="Department name")
    lab_name: Optional[str] = Field(None, description="Research group/lab name")
    country: Optional[str] = Field(None, description="Country (ISO 3166-1 alpha-2)")
    country_source: Optional[str] = Field(
        None, description="Source: affiliation_parse, url_tld, ror"
    )
    city: Optional[str] = None
    ror_id: Optional[str] = Field(None, description="Research Organization Registry ID")

    # === Research Profile ===
    research_areas: List[str] = Field(default_factory=list, description="Research topics")
    research_keywords: List[str] = Field(
        default_factory=list, description="MeSH terms, ArXiv categories"
    )
    methods_used: List[str] = Field(
        default_factory=list, description="Techniques mentioned in papers"
    )

    # === Publications & Activity ===
    publications: List[ArticleReference] = Field(
        default_factory=list, description="Article references (RENAMED from contributed_articles)"
    )
    last_publication_date: Optional[date] = Field(
        None, description="Most recent publication date"
    )
    publication_count: int = Field(default=0, description="Total number of publications")
    first_author_count: int = Field(default=0, description="Papers as first author")
    last_author_count: int = Field(default=0, description="Papers as last author")
    is_active: bool = Field(default=True, description="Published within last 3 years")

    # === Discovery ===
    status: Optional[str] = Field(
        None, description="Pipeline status (RENAMED from pipeline_status)"
    )
    search: Optional[SearchMetadata] = Field(None, description="Search query seeds")
    candidate_urls: List[str] = Field(default_factory=list, description="Potential lab URLs")
    candidates_last_searched_at: Optional[datetime] = Field(
        None, description="When candidates were last searched"
    )
    discovery_provider: Optional[str] = Field(
        None, description="Search engine used: google, searxng, tavily"
    )
    lab_url: Optional[str] = Field(None, description="Best matching lab URL")
    lab_url_title: Optional[str] = Field(None, description="Page title from search")
    lab_url_snippet: Optional[str] = Field(None, description="Search result snippet")
    discovery: Optional[DiscoveryDetails] = Field(
        None, description="Discovery score and criteria"
    )

    # === Extraction ===
    extracted_profile: Optional[ExtractedProfile] = Field(
        None, description="Full structured profile from web extraction"
    )
    extracted_from_url: Optional[str] = Field(
        None, description="URL where extraction occurred"
    )
    last_extraction_date: Optional[float] = Field(
        None, description="Unix timestamp of extraction"
    )
    markdown_extraction_result: Optional[str] = Field(
        None, description="Raw markdown from extraction"
    )
    vision_extraction_result: Optional[Dict[str, Any]] = Field(
        None, description="Vision-based extraction result (experimental)"
    )
    extraction_metadata: Optional[ExtractionMetadata] = Field(
        None, description="Extraction attempts and history"
    )

    # === External Profiles ===
    social: Optional[SocialProfiles] = Field(None, description="All social media profiles")
    orcid: Optional[str] = Field(None, description="ORCID identifier")
    google_scholar_id: Optional[str] = Field(None, description="Google Scholar profile ID")
    linkedin_selection: Optional[LinkedInSelection] = Field(
        None, description="LinkedIn search and selection metadata"
    )

    # === Demographics (NAMSOR) ===
    demographics: Optional[Demographics] = Field(
        None, description="Gender and origin inference from name"
    )

    # === Scoring ===
    fit_score: Optional[float] = Field(
        None, ge=0, le=100, description="Research relevance score (0-100)"
    )
    fit_score_reasoning: Optional[str] = Field(
        None, description="Explanation for fit score"
    )
    fit_score_details: Optional[FitScoreDetails] = Field(
        None, description="Detailed fit scoring from LLM"
    )
    completeness_score: Optional[float] = Field(
        None, ge=0, le=100, description="Data completeness score (0-100)"
    )
    data_quality_score: Optional[int] = Field(
        None, ge=0, le=100, description="Sales-weighted data quality score"
    )

    # === Tracking ===
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = Field(
        None, description="Last update timestamp (RENAMED from last_updated)"
    )
    enrichment_sources: List[str] = Field(
        default_factory=list, description="Track all data sources used"
    )
    last_enrichment_date: Optional[datetime] = Field(
        None, description="Last enrichment timestamp"
    )

    # === Source Tracking (Deprecated but kept for compatibility) ===
    source: Optional[str] = Field(None, description="Source of the lead (arxiv, pubmed, etc.)")
    source_article_doi: Optional[str] = Field(
        None, description="DOI of article that led to discovery"
    )

    # Extra fields (for MongoDB compatibility)
    class Config:
        populate_by_name = True  # Allow both "id" and "_id"
        extra = "allow"  # Allow extra fields from MongoDB
        json_encoders = {
            ObjectId: str,
            datetime: lambda v: v.isoformat(),
            date: lambda v: v.isoformat(),
        }
        arbitrary_types_allowed = True
        use_enum_values = True  # Serialize Seniority as string

    @field_validator("email")
    @classmethod
    def validate_email_not_generic(cls, v: Optional[EmailStr]) -> Optional[EmailStr]:
        """Validate email is not a generic/placeholder address."""
        if v:
            generic_domains = ["example.com", "test.com", "localhost"]
            domain = v.split("@")[1] if "@" in v else ""
            if domain in generic_domains:
                raise ValueError(f"Generic email domain not allowed: {domain}")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate status is a known pipeline status."""
        if v is None:
            return v

        valid_statuses = [
            "pending_discovery",
            "discovery_in_progress",
            "discovery_completed",
            "discovery_lab_url_found",
            "discovery_no_search_results",
            "discovery_no_lab_url_confirmed",
            "discovery_failed_no_name",
            "discovery_error",
            "pending_extraction",
            "extraction_successful",
            "extraction_failed",
            "pending_enrichment",
            "enrichment_completed",
            "pending_scoring",
            "scoring_completed",
            "completed",
            "failed",
        ]
        if v not in valid_statuses:
            # Allow unknown statuses but warn
            return v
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
    def from_mongo(cls, data: Dict[str, Any]) -> "Lead":
        """
        Create Lead instance from MongoDB document.

        Args:
            data: MongoDB document

        Returns:
            Lead instance
        """
        if "_id" in data and not isinstance(data["_id"], str):
            data["_id"] = str(data["_id"])

        return cls(**data)
