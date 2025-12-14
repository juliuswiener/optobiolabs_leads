"""
Pydantic models for OptoLeads.

Common data models used throughout the application.
"""

from typing import Optional
from pydantic import BaseModel, Field


class ArticleEvaluation(BaseModel):
    """Model for article relevance evaluation results."""

    relevance_reasoning: str = Field(
        description="Reasoning for the relevance assessment"
    )
    is_direct_application: bool = Field(
        False,
        description="Whether the article directly applies to the topic"
    )
    mentions_topic: bool = Field(
        False,
        description="Whether the article explicitly mentions the topic"
    )
    mentions_mesh_heading: bool = Field(
        False,
        description="Whether the article includes relevant MeSH headings"
    )
    primary_field_is_related: bool = Field(
        False,
        description="Whether the article's primary field is related to the topic"
    )
    has_research_keywords: bool = Field(
        False,
        description="Whether the article contains research-related keywords"
    )
    confidence: Optional[str] = Field(
        None,
        description="Confidence level in the evaluation: 'high', 'medium', 'low'"
    )
