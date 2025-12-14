"""Fit score details from LLM scoring."""

from pydantic import BaseModel


class FitScoreDetails(BaseModel):
    """Detailed reasoning for fit score."""

    reasoning: str
    key_factors: list[str] = []
    target_topic: str = "optogenetics"
