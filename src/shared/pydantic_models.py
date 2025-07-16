from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, HttpUrl


class LabWebsiteIdentification(BaseModel):
    is_lab_website: bool = Field(
        ...,
        description="True if the URL likely points to an official academic research lab website, a Principal Investigator's (PI) homepage, or a research group's primary page. False otherwise.",
    )
    reasoning: Optional[str] = Field(
        None,
        description="A brief explanation for the decision, especially if 'is_lab_website' is false.",
    )


class PersonDetail(BaseModel):
    name: str = Field(..., description="Full name of the person identified.")
    role: Optional[str] = Field(
        None,
        description="Their primary role or job title (e.g., Professor, Postdoc, PhD Student).",
    )
    email: Optional[str] = Field(
        None,
        description="Their *personal* email address. Should be null or omitted if no clear personal email is found or if it's generic.",
    )
    research_fields: Optional[List[str]] = Field(
        default_factory=list,
        description="List of their main research fields or areas of interest if explicitly stated.",
    )

    # NEW: Scoring fields
    data_completeness_score: Optional[float] = Field(
        None,
        description="Score indicating the completeness of data for this person (0.0-1.0)",
    )
    fit_score: Optional[float] = Field(
        None,
        description="Score indicating the potential fit of this person based on criteria (0.0-1.0)",
    )
    fit_score_reasoning: Optional[str] = Field(
        None, description="Reasoning provided by the LLM for the fit score"
    )


class PersonnelExtractionResult(BaseModel):
    personnel: List[PersonDetail] = Field(
        default_factory=list,
        description="A list of all identified personnel from the webpage. If no personnel are found, this should be an empty list.",
    )


class ProfileLinkVerification(BaseModel):
    is_academic_profile: bool = Field(
        ..., description="True if URL is an academic researcher profile page"
    )
    confidence_score: float = Field(..., description="Confidence level (0.0-1.0)")
    reasoning: str = Field(..., description="Brief explanation for classification")


# Added from Article Evaluation Guide
class ArticleEvaluation(BaseModel):
    score: int = Field(
        ..., description="Relevance score from 1 (not relevant) to 5 (highly relevant)."
    )
    reasoning: str = Field(..., description="Brief reasoning for the relevance score.")


# --- Connection Tracking Models ---


class Connection(BaseModel):
    """Represents a connection between two researchers."""

    connected_person_id: str = Field(..., description="ObjectId of the connected lead")
    connection_type: str = Field(
        ...,
        description="Type: 'co_author', 'lab_colleague', 'supervisor_student', 'collaboration', 'same_lab'",
    )
    relationship_description: Optional[str] = Field(
        None, description="AI-detected relationship details"
    )
    source_type: str = Field(
        ..., description="Source: 'lab_website', 'research_article', 'ai_detected'"
    )
    source_reference: str = Field(
        ..., description="URL, DOI, or other source identifier"
    )
    confidence_score: float = Field(
        default=1.0, description="Confidence in connection (0.0-1.0)"
    )
    detected_at: str = Field(
        ..., description="ISO timestamp when connection was detected"
    )

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat()}


class OrganizationLink(BaseModel):
    """Represents a person's affiliation with an organization."""

    organization_id: str = Field(..., description="ObjectId of the linked organization")
    role: Optional[str] = Field(None, description="Person's role at this organization")
    department: Optional[str] = Field(
        None, description="Department or division within organization"
    )
    affiliation_source: str = Field(
        ..., description="Source where affiliation was found"
    )
    current: bool = Field(
        default=True, description="Whether this is a current affiliation"
    )
    start_date: Optional[str] = Field(None, description="Start date if available")
    end_date: Optional[str] = Field(None, description="End date if available")
    confidence_score: float = Field(
        default=1.0, description="Confidence in organization link (0.0-1.0)"
    )


class RelationshipDetection(BaseModel):
    """AI response for detecting relationships between people."""

    relationships: List[Dict[str, Any]] = Field(
        default_factory=list, description="Detected relationships between people"
    )
    reasoning: str = Field(..., description="AI reasoning for detected relationships")
    confidence_score: float = Field(
        default=0.0, description="Overall confidence in detection (0.0-1.0)"
    )


class OrganizationMatch(BaseModel):
    """AI response for matching organization names."""

    is_match: bool = Field(
        ..., description="Whether organization names refer to same entity"
    )
    matched_organization_id: Optional[str] = Field(
        None, description="ID of matched existing organization"
    )
    confidence_score: float = Field(..., description="Match confidence (0.0-1.0)")
    reasoning: str = Field(..., description="AI reasoning for match decision")
    canonical_name: Optional[str] = Field(
        None, description="Suggested canonical organization name"
    )
    variations: List[str] = Field(
        default_factory=list, description="Detected name variations"
    )


class OrganizationExtraction(BaseModel):
    """AI response for extracting organizations from text."""

    organizations: List[Dict[str, Any]] = Field(
        default_factory=list, description="Extracted organizations with details"
    )
    reasoning: str = Field(..., description="AI reasoning for extraction")


# --- ProxyCurl Models ---


class ProxyCurlExperience(BaseModel):
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None
    description: Optional[str] = None
    location: Optional[str] = None
    title: Optional[str] = None
    company: Optional[str] = None
    company_linkedin_profile_url: Optional[HttpUrl] = None
    company_bing_matches: Optional[List[str]] = None
    company_website: Optional[HttpUrl] = None


class ProxyCurlEducation(BaseModel):
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None
    field_of_study: Optional[str] = None
    degree_name: Optional[str] = None
    school: Optional[str] = None
    school_linkedin_profile_url: Optional[HttpUrl] = None
    school_bing_matches: Optional[List[str]] = None
    school_website: Optional[HttpUrl] = None


class ProxyCurlLanguage(BaseModel):
    language: Optional[str] = None
    proficiency: Optional[str] = None


class ProxyCurlPublication(BaseModel):
    title: Optional[str] = None
    publisher: Optional[str] = None
    published_on: Optional[str] = None
    url: Optional[HttpUrl] = None
    description: Optional[str] = None


class ProxyCurlHonorAward(BaseModel):
    title: Optional[str] = None
    issue_date: Optional[str] = None
    issuer: Optional[str] = None
    description: Optional[str] = None


class ProxyCurlPatent(BaseModel):
    title: Optional[str] = None
    issuer: Optional[str] = None
    issue_date: Optional[str] = None
    patent_number: Optional[str] = None
    url: Optional[HttpUrl] = None
    description: Optional[str] = None


class ProxyCurlCourse(BaseModel):
    name: Optional[str] = None
    number: Optional[str] = None


class ProxyCurlProject(BaseModel):
    title: Optional[str] = None
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None
    description: Optional[str] = None
    url: Optional[HttpUrl] = None


class ProxyCurlCertification(BaseModel):
    name: Optional[str] = None
    authority: Optional[str] = None
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None
    display_source: Optional[str] = None
    url: Optional[HttpUrl] = None


class ProxyCurlActivity(BaseModel):
    activity_status: Optional[str] = None
    activity_title: Optional[str] = None
    link: Optional[HttpUrl] = None
    published_at: Optional[str] = None
    summary: Optional[str] = None


class ProxyCurlGroup(BaseModel):
    profile_url: Optional[HttpUrl] = None
    name: Optional[str] = None


class ProxyCurlSkill(BaseModel):
    name: Optional[str] = None
    # There might be other fields like 'level' or 'endorsements' depending on API response


class ProxyCurlLocation(BaseModel):
    country: Optional[str] = None
    country_full_name: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    street_address: Optional[str] = None
    postal_code: Optional[str] = None
    geo: Optional[str] = None  # Geographic coordinates if available


class ProxyCurlAffiliatedCompany(BaseModel):
    linkedin_profile_url: Optional[HttpUrl] = None
    name: Optional[str] = None
    # Add other relevant fields if needed


class ProxyCurlAcquisition(BaseModel):
    acquisition_date: Optional[str] = None
    acquirer_linkedin_profile_url: Optional[HttpUrl] = None
    acquirer_name: Optional[str] = None
    # Add other relevant fields if needed


class ProxyCurlExitData(BaseModel):
    exit_date: Optional[str] = None
    exit_type: Optional[str] = None
    # Add other relevant fields if needed


class ProxyCurlFundingData(BaseModel):
    funding_type: Optional[str] = None
    announced_date: Optional[str] = None
    total_funding_amount: Optional[int] = None  # Amount in USD
    # Add other relevant fields if needed


class ProxyCurlCategory(BaseModel):
    id: Optional[str] = None
    name: Optional[str] = None


class ProxyCurlPersonData(BaseModel):
    public_identifier: Optional[str] = None
    profile_pic_url: Optional[HttpUrl] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    full_name: Optional[str] = None
    occupation: Optional[str] = None
    headline: Optional[str] = None
    summary: Optional[str] = None
    country: Optional[str] = None
    country_full_name: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    experiences: Optional[List[ProxyCurlExperience]] = Field(default_factory=list)
    education: Optional[List[ProxyCurlEducation]] = Field(default_factory=list)
    languages_and_proficiencies: Optional[List[ProxyCurlLanguage]] = Field(
        default_factory=list
    )
    accomplishment_publications: Optional[List[ProxyCurlPublication]] = Field(
        default_factory=list
    )
    accomplishment_honors_awards: Optional[List[ProxyCurlHonorAward]] = Field(
        default_factory=list
    )
    accomplishment_patents: Optional[List[ProxyCurlPatent]] = Field(
        default_factory=list
    )
    accomplishment_courses: Optional[List[ProxyCurlCourse]] = Field(
        default_factory=list
    )
    accomplishment_projects: Optional[List[ProxyCurlProject]] = Field(
        default_factory=list
    )
    certifications: Optional[List[ProxyCurlCertification]] = Field(default_factory=list)
    activities: Optional[List[ProxyCurlActivity]] = Field(default_factory=list)
    groups: Optional[List[ProxyCurlGroup]] = Field(default_factory=list)
    personal_emails: Optional[List[str]] = Field(default_factory=list)
    personal_numbers: Optional[List[str]] = Field(default_factory=list)
    skills: Optional[List[ProxyCurlSkill]] = Field(default_factory=list)
    industry: Optional[str] = None
    interests: Optional[List[str]] = Field(default_factory=list)


class ProxyCurlCompanyData(BaseModel):
    public_identifier: Optional[str] = None
    profile_pic_url: Optional[HttpUrl] = None
    name: Optional[str] = None
    description: Optional[str] = None
    website: Optional[HttpUrl] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None  # e.g., "1-10", "11-50"
    company_size_on_linkedin: Optional[str] = None  # e.g., "1-10 employees"
    hq: Optional[ProxyCurlLocation] = None
    company_type: Optional[
        str
    ] = None  # e.g., "Public Company", "Educational Institution"
    founded_year: Optional[int] = None
    specialities: Optional[List[str]] = Field(default_factory=list)
    locations: Optional[List[ProxyCurlLocation]] = Field(default_factory=list)
    follower_count: Optional[int] = None
    affiliated_companies: Optional[List[ProxyCurlAffiliatedCompany]] = Field(
        default_factory=list
    )
    acquisitions: Optional[List[ProxyCurlAcquisition]] = Field(default_factory=list)
    exit_data: Optional[ProxyCurlExitData] = None
    funding_data: Optional[List[ProxyCurlFundingData]] = Field(default_factory=list)
    categories: Optional[List[ProxyCurlCategory]] = Field(default_factory=list)
    contact_email: Optional[str] = None
    phone_number: Optional[str] = None
    crunchbase_rank: Optional[int] = None
    total_funding_amount: Optional[int] = None  # Total funding across all rounds in USD


# --- New Core Models ---


class Lead(BaseModel):
    # Fields consolidated from scientific_authors and extracted_personnel_data_v4
    # Add fields from existing models as needed for migration
    # Example fields (adjust based on actual source models):
    name: str
    email: Optional[str] = None
    linkedin_url: Optional[HttpUrl] = None
    lab_url: Optional[HttpUrl] = None
    source: Optional[str] = None
    created_at: Optional[str] = None
    source_article_doi: Optional[str] = None  # From scientific_authors
    extracted_from_url: Optional[HttpUrl] = None  # From extracted_personnel_data_v4
    extracted_role: Optional[str] = None  # From extracted_personnel_data_v4
    extracted_research_fields: Optional[List[str]] = Field(
        default_factory=list
    )  # From extracted_personnel_data_v4
    # Add other relevant fields from source collections

    # NEW: Scoring fields
    data_completeness_score: Optional[float] = Field(
        None,
        description="Score indicating the completeness of data for this lead (0.0-1.0)",
    )
    fit_score: Optional[float] = Field(
        None,
        description="Score indicating the potential fit of this lead based on criteria (0.0-1.0)",
    )

    # NEW: Connection Tracking and Organization Links
    connections: List[Connection] = Field(
        default_factory=list, description="Connections to other researchers"
    )
    organization_links: List[OrganizationLink] = Field(
        default_factory=list, description="Links to organizations"
    )

    # Metadata for connection tracking
    last_connection_update: Optional[str] = Field(
        None, description="Last time connections were updated"
    )
    last_organization_update: Optional[str] = Field(
        None, description="Last time organizations were updated"
    )

    # Nested ProxyCurl data
    proxycurl_person_data: Optional[ProxyCurlPersonData] = None


class Organization(BaseModel):
    # Enhanced organization model with matching capabilities
    name: str = Field(..., description="Primary organization name")
    canonical_name: Optional[str] = Field(
        None, description="AI-suggested canonical name"
    )
    name_variations: List[str] = Field(
        default_factory=list, description="Known name variations"
    )
    organization_type: Optional[str] = Field(
        None,
        description="Type: 'university', 'company', 'research_institute', 'government'",
    )

    # Contact and location info
    website: Optional[HttpUrl] = None
    linkedin_url: Optional[HttpUrl] = None
    location: Optional[str] = None
    country: Optional[str] = None

    # Metadata
    created_at: str = Field(
        ..., description="ISO timestamp when organization was created"
    )
    source: str = Field(..., description="Source where organization was first found")
    member_count: int = Field(default=0, description="Number of associated leads")

    # ProxyCurl integration
    proxycurl_company_data: Optional[ProxyCurlCompanyData] = None
    proxycurl_enriched_at: Optional[str] = None

    # NEW: Scoring fields
    data_completeness_score: Optional[float] = Field(
        None,
        description="Score indicating the completeness of data for this organization (0.0-1.0)",
    )
    fit_score: Optional[float] = Field(
        None,
        description="Score indicating the potential fit of this organization based on criteria (0.0-1.0)",
    )

    # NEW: ROR Integration fields
    ror_id: Optional[str] = Field(None, description="ROR ID if linked to ROR database")
    ror_canonical_name: Optional[str] = Field(
        None, description="Canonical name from ROR"
    )
    ror_country: Optional[str] = Field(None, description="Country from ROR")
    ror_types: Optional[List[str]] = Field(
        default_factory=list, description="Organization types from ROR"
    )
    ror_established: Optional[int] = Field(
        None, description="Year established from ROR"
    )
    ror_matched_at: Optional[str] = Field(
        None, description="Timestamp when ROR match was made"
    )

    # Deduplication tracking
    needs_ror_review: bool = Field(
        default=False, description="True if ROR match needs manual review"
    )
    merged_from_ids: List[str] = Field(
        default_factory=list, description="IDs of organizations merged into this one"
    )


class ResearchArticle(BaseModel):
    # Fields based on current scientific_articles structure
    # Add fields from existing scientific_articles model
    # Example fields (adjust based on actual scientific_articles model):
    title: Optional[str] = None
    abstract: Optional[str] = None
    authors: Optional[List[str]] = Field(default_factory=list)  # List of author names
    publication_date: Optional[str] = None
    journal: Optional[str] = None
    doi: Optional[str] = None  # Made optional to allow creation without DOI
    source: Optional[str] = None
    retrieved_at: Optional[str] = None
    # Add other relevant fields from scientific_articles


# Note: The specific fields for Lead, Organization, and ResearchArticle
# should be refined based on the exact structure of the existing MongoDB collections
# (scientific_articles, scientific_authors, researchers_input_v4,
# candidate_lab_urls_v4, extracted_personnel_data_v4).
# This is a starting point based on the description.


class StructuredAffiliation(BaseModel):
    """
    Structured representation of an academic/professional affiliation.

    This model represents the parsed components of an affiliation string,
    typically extracted from research papers, academic profiles, or similar sources.
    Designed to handle the variety and complexity found in real-world affiliation data.
    """

    institution_name: str = Field(
        ...,
        description="Primary organization, university, or institution name",
        example="Massachusetts Institute of Technology",
    )

    department: Optional[str] = Field(
        None,
        description="Department, faculty, division, or research group within the institution",
        example="Department of Computer Science",
    )

    city: Optional[str] = Field(
        None, description="City where the institution is located", example="Cambridge"
    )

    state: Optional[str] = Field(
        None,
        description="State, province, or region (when applicable)",
        example="Massachusetts",
    )

    country: Optional[str] = Field(
        None,
        description="Country where the institution is located",
        example="United States",
    )

    postal_code: Optional[str] = Field(
        None,
        description="ZIP code, postal code, or equivalent location identifier",
        example="02139",
    )

    contact_email: Optional[str] = Field(
        None,
        description="Institutional or departmental email address associated with the affiliation (should be valid email format)",
        example="info@csail.mit.edu",
    )

    raw_text: str = Field(
        ...,
        description="Original, unprocessed affiliation string for reference and debugging",
        example="Department of Computer Science, Massachusetts Institute of Technology, Cambridge, MA 02139, USA",
    )

    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="AI extraction confidence level, ranging from 0.0 (lowest confidence) to 1.0 (highest confidence)",
        example=0.95,
    )

    extraction_method: Optional[str] = Field(
        None,
        description="Method or system used for processing the affiliation (e.g., 'gemini_ai', 'manual', 'regex_parser')",
        example="gemini_ai",
    )

    is_current: bool = Field(
        default=True,
        description="Boolean indicating whether this is a current affiliation (True) or past affiliation (False)",
    )
