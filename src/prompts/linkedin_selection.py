"""
LinkedIn profile selection prompts and models for OptoLeads.

Used for evaluating and selecting the best matching LinkedIn profile
from a list of search results.
"""

from typing import List, Optional
from pydantic import BaseModel, Field


class LinkedInCandidateEval(BaseModel):
    """Evaluation of a single LinkedIn profile candidate."""

    url: str = Field(description="LinkedIn profile URL")
    is_person_profile: bool = Field(
        description="Whether this is a personal LinkedIn profile (not company/job/group)"
    )
    is_correct_person: bool = Field(
        description="Whether this appears to be the correct person we're searching for"
    )
    name_match: Optional[str] = Field(
        None,
        description="Name match quality: 'full', 'partial', or 'none'"
    )
    affiliation_match: Optional[str] = Field(
        None,
        description="Affiliation/organization match quality: 'full', 'partial', or 'none'"
    )
    is_researcher_role: bool = Field(
        False,
        description="Whether the profile indicates a research-related role"
    )
    reasoning: Optional[str] = Field(
        None,
        description="Brief explanation of the evaluation"
    )


class LinkedInSelection(BaseModel):
    """Result of evaluating multiple LinkedIn profile candidates."""

    candidates: List[LinkedInCandidateEval] = Field(
        description="List of evaluated LinkedIn profile candidates"
    )
    recommendation: Optional[str] = Field(
        None,
        description="URL of the recommended profile, if any"
    )
    overall_reasoning: Optional[str] = Field(
        None,
        description="Overall reasoning for the selection or lack thereof"
    )


def build_prompt(
    researcher_name: str,
    affiliation: Optional[str],
    search_results: List[dict]
) -> str:
    """Build a prompt for LinkedIn profile selection.

    Args:
        researcher_name: Full name of the researcher to find
        affiliation: Organization/institution affiliation
        search_results: List of search results with 'url', 'title', 'snippet'

    Returns:
        Formatted prompt string for LLM evaluation
    """
    affiliation_str = affiliation if affiliation else "Unknown"

    results_formatted = []
    for idx, result in enumerate(search_results, 1):
        url = result.get("url", "")
        title = result.get("title", "")
        snippet = result.get("snippet", "")
        results_formatted.append(
            f"Result {idx}:\nURL: {url}\nTitle: {title}\nSnippet: {snippet}\n"
        )

    results_section = "\n".join(results_formatted)

    return f"""You are an expert at identifying the correct LinkedIn profile for a researcher.

TARGET RESEARCHER:
Name: {researcher_name}
Affiliation: {affiliation_str}

SEARCH RESULTS:
{results_section}

For each result, evaluate:
1. is_person_profile: Is this a personal LinkedIn profile? (not a company page, job posting, or group)
2. is_correct_person: Does this appear to be the correct person based on name and affiliation?
3. name_match: How well does the name match? ('full', 'partial', or 'none')
4. affiliation_match: How well does the organization/affiliation match? ('full', 'partial', or 'none')
5. is_researcher_role: Does the profile indicate a research-related role (professor, researcher, scientist, etc.)?
6. reasoning: Brief explanation of your evaluation

Then provide:
- recommendation: The URL of the best matching profile (if any meet the criteria)
- overall_reasoning: Explanation of your selection or why no profile was suitable

Return structured JSON matching the LinkedInSelection schema."""
