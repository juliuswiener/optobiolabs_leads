"""Extraction metadata for tracking attempts."""

from datetime import datetime
from pydantic import BaseModel


class ExtractionAttempt(BaseModel):
    """Single extraction attempt record."""

    url: str
    date: datetime
    method: str  # markdown_llm, vision_llm, regex
    success: bool
    fields_extracted: list[str] = []


class ExtractionMetadata(BaseModel):
    """Metadata about extraction attempts and history."""

    attempts: list[ExtractionAttempt] = []
    last_successful_extraction: datetime | None = None
    pages_tried: list[str] = []
