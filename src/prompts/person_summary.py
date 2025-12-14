"""
Person summary prompts for OptoLeads.

Used for generating concise one-sentence summaries of researcher profiles.
"""

from typing import Dict, Any, Optional
from pydantic import BaseModel, Field


class PersonSummary(BaseModel):
    """Model for person/researcher summary."""

    summary: str = Field(
        description="A concise one-sentence summary of the person's research focus and role"
    )
    confidence: Optional[str] = Field(
        None,
        description="Confidence level in the summary: 'high', 'medium', 'low'"
    )


def build_summary_prompt_from_lead(lead_data: Dict[str, Any]) -> str:
    """Build a prompt for generating a person summary from lead data.

    Args:
        lead_data: Dictionary containing lead information with fields like:
            - name: Person's name
            - current_position: Current role/position
            - current_affiliation: Current organization
            - research_interests: Research areas
            - publications: Published papers
            - bio: Biography text

    Returns:
        Formatted prompt string for LLM summary generation
    """
    name = lead_data.get("name", "Unknown")
    position = lead_data.get("current_position", lead_data.get("position", ""))
    affiliation = lead_data.get("current_affiliation", lead_data.get("affiliation", ""))
    research_interests = lead_data.get("research_interests", [])
    bio = lead_data.get("bio", "")

    # Build research focus section
    research_focus = ""
    if research_interests:
        if isinstance(research_interests, list):
            research_focus = ", ".join(research_interests[:5])  # Limit to first 5
        else:
            research_focus = str(research_interests)

    # Build position and affiliation string
    role_info = []
    if position:
        role_info.append(position)
    if affiliation:
        role_info.append(affiliation)
    role_str = " at ".join(role_info) if role_info else "Researcher"

    # Build publications context
    articles = lead_data.get("publications", [])
    num_articles = len(articles) if articles else 0

    return f"""Generate a concise one-sentence summary for this researcher.

RESEARCHER: {name}
ROLE: {role_str}
RESEARCH FOCUS: {research_focus if research_focus else "Not specified"}
PUBLICATIONS: {num_articles} articles
{f"BIO: {bio[:500]}" if bio else ""}

Create a single sentence that captures:
1. The person's primary research focus or expertise
2. Their current role and institution
3. Any notable specializations or contributions

The summary should be informative, professional, and under 30 words.
Example format: "X is a [role] at [institution] specializing in [research area] with focus on [specific techniques/applications]."

Return structured JSON with the summary and your confidence level (high/medium/low)."""
