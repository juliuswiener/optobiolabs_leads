"""
Pydantic model for Article (Research Publication) entities.

Represents academic papers from ArXiv, PubMed, EuropePMC, and other sources.
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, HttpUrl, Field, field_validator

# Use string for MongoDB ObjectId
PyObjectId = str


class Author(BaseModel):
    """Article author information."""

    name: str
    email: Optional[str] = None
    affiliation: Optional[str] = None
    orcid: Optional[str] = None


class ArticleIdentifiers(BaseModel):
    """External identifiers for the article."""

    doi: Optional[str] = None
    pubmed_id: Optional[str] = None
    pmc_id: Optional[str] = None
    arxiv_id: Optional[str] = None
    europepmc_id: Optional[str] = None


class Article(BaseModel):
    """
    Research article model.

    Represents academic papers with comprehensive metadata, author information,
    and evaluation scores.
    """

    # MongoDB ID
    id: Optional[PyObjectId] = Field(None, alias="_id")

    # Core metadata
    title: str = Field(..., min_length=1, description="Article title")
    abstract: Optional[str] = Field(None, description="Article abstract")

    # Authors
    authors: List[Author] = Field(default_factory=list, description="List of authors")

    # Publication details
    journal: Optional[str] = None
    published_date: Optional[datetime] = None
    publication_year: Optional[int] = None

    # Identifiers
    identifiers: ArticleIdentifiers = Field(default_factory=ArticleIdentifiers)

    # For backward compatibility, keep top-level identifier fields
    doi: Optional[str] = None
    pubmed_id: Optional[str] = None
    arxiv_id: Optional[str] = None

    # URLs
    url: Optional[HttpUrl] = None
    pdf_url: Optional[HttpUrl] = None

    # Source information
    source: str = Field(
        ..., description="Source of the article (arxiv, pubmed, europepmc)"
    )
    source_metadata: Optional[Dict[str, Any]] = Field(
        None, description="Raw metadata from source API"
    )

    # Processing status
    processing_status: str = Field(
        default="pending",
        description="Processing status (pending, evaluated, personnel_extracted, completed)",
    )

    # Evaluation (LLM-generated)
    is_relevant: Optional[bool] = Field(
        None, description="Whether article is relevant to optogenetics"
    )
    relevance_score: Optional[float] = Field(
        None, ge=0, le=100, description="Relevance score (0-100)"
    )
    relevance_reasoning: Optional[str] = Field(
        None, description="LLM reasoning for relevance score"
    )

    # Keywords and topics
    keywords: List[str] = Field(default_factory=list)
    research_topics: List[str] = Field(default_factory=list)

    # Personnel extracted from this article
    extracted_personnel_ids: List[PyObjectId] = Field(
        default_factory=list, description="IDs of leads extracted from this article"
    )

    # Timestamps
    fetched_at: datetime = Field(default_factory=datetime.utcnow)
    evaluated_at: Optional[datetime] = None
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

    @field_validator("source")
    @classmethod
    def validate_source(cls, v: str) -> str:
        """
        Validate source is a known academic source.
        """
        valid_sources = ["arxiv", "pubmed", "europepmc", "manual", "other"]
        if v not in valid_sources:
            raise ValueError(f"Invalid source: {v}. Must be one of {valid_sources}")
        return v

    @field_validator("processing_status")
    @classmethod
    def validate_processing_status(cls, v: str) -> str:
        """
        Validate processing status.
        """
        valid_statuses = [
            "pending",
            "evaluated",
            "relevant",
            "not_relevant",
            "personnel_extracted",
            "completed",
            "failed",
        ]
        if v not in valid_statuses:
            raise ValueError(
                f"Invalid processing_status: {v}. Must be one of {valid_statuses}"
            )
        return v

    def model_post_init(self, __context: Any) -> None:
        """
        Post-initialization to sync identifier fields.
        """
        # Sync top-level identifiers with nested identifiers
        if self.doi and not self.identifiers.doi:
            self.identifiers.doi = self.doi
        if self.pubmed_id and not self.identifiers.pubmed_id:
            self.identifiers.pubmed_id = self.pubmed_id
        if self.arxiv_id and not self.identifiers.arxiv_id:
            self.identifiers.arxiv_id = self.arxiv_id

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
    def from_mongo(cls, data: Dict[str, Any]) -> "Article":
        """
        Create Article instance from MongoDB document.

        Args:
            data: MongoDB document

        Returns:
            Article instance
        """
        if "_id" in data and not isinstance(data["_id"], str):
            data["_id"] = str(data["_id"])

        return cls(**data)

    def get_primary_identifier(self) -> Optional[str]:
        """
        Get the primary identifier for this article (DOI preferred).

        Returns:
            Primary identifier string (DOI, PubMed ID, or ArXiv ID)
        """
        return (
            self.identifiers.doi
            or self.identifiers.pubmed_id
            or self.identifiers.arxiv_id
            or self.identifiers.europepmc_id
        )

    def get_author_emails(self) -> List[str]:
        """
        Get list of author emails.

        Returns:
            List of email addresses
        """
        return [author.email for author in self.authors if author.email]

    def get_author_names(self) -> List[str]:
        """
        Get list of author names.

        Returns:
            List of author names
        """
        return [author.name for author in self.authors]
