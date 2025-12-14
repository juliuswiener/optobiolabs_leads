"""
Lead-level derived field calculations.

This module provides utility functions for calculating derived fields
on lead documents, including publication metrics, seniority classification,
and data quality scoring.
"""

from datetime import date, datetime, timedelta
from typing import Dict, Any, List, Optional
from models.nested.seniority import Seniority


def calculate_publication_metrics(lead: Dict[str, Any]) -> Dict[str, Any]:
    """
    Calculate publication-based metrics from publications list.

    Calculates:
    - publication_count: Total number of publications
    - first_author_count: Number as first author
    - last_author_count: Number as last author
    - last_publication_date: Most recent publication date
    - is_active: Published within last 3 years

    Args:
        lead: Lead document with publications field

    Returns:
        Dict with calculated metrics to merge into lead
    """
    publications = lead.get("publications", [])

    metrics = {
        "publication_count": len(publications),
        "first_author_count": 0,
        "last_author_count": 0,
        "last_publication_date": None,
        "is_active": True,  # Default to active
    }

    if not publications:
        return metrics

    # Count author positions
    for pub in publications:
        author_position = pub.get("author_position")
        if author_position == "first":
            metrics["first_author_count"] += 1
        elif author_position == "last":
            metrics["last_author_count"] += 1

    # Find most recent publication date
    pub_dates = []
    for pub in publications:
        pub_date = pub.get("publication_date")
        if pub_date:
            # Handle both datetime and date objects, plus string ISO dates
            if isinstance(pub_date, str):
                try:
                    pub_date = datetime.fromisoformat(pub_date.replace("Z", "+00:00")).date()
                except (ValueError, AttributeError):
                    continue
            elif isinstance(pub_date, datetime):
                pub_date = pub_date.date()

            pub_dates.append(pub_date)

    if pub_dates:
        metrics["last_publication_date"] = max(pub_dates)

        # Check if active (published within last 3 years)
        three_years_ago = date.today() - timedelta(days=3*365)
        metrics["is_active"] = metrics["last_publication_date"] > three_years_ago
    else:
        # No dates available, keep is_active as True (benefit of doubt)
        metrics["is_active"] = True

    return metrics


def derive_seniority(lead: Dict[str, Any]) -> tuple[Seniority, List[str]]:
    """
    Derive seniority level from job title and publication patterns.

    Classification rules (in priority order):
    1. Job title contains decision-maker keywords → DECISION_MAKER
    2. Job title contains senior researcher keywords → SENIOR_INFLUENCER
    3. Job title contains junior keywords → JUNIOR_INFLUENCER
    4. Last author on 3+ papers → DECISION_MAKER
    5. First author only (no last author) → JUNIOR_INFLUENCER
    6. Otherwise → UNKNOWN

    Args:
        lead: Lead document with job_title and author position counts

    Returns:
        Tuple of (Seniority enum, list of signals/reasons)
    """
    job_title = (lead.get("job_title") or "").lower()
    extracted_role = (lead.get("extracted_role") or "").lower()
    last_author_count = lead.get("last_author_count", 0)
    first_author_count = lead.get("first_author_count", 0)

    signals = []

    # Decision maker keywords (most senior)
    decision_keywords = [
        "professor", "pi", "principal investigator", "director",
        "head", "chair", "chairperson", "dean", "chief", "lead"
    ]

    # Senior influencer keywords (check BEFORE junior to avoid substring matches)
    senior_keywords = [
        "postdoc", "postdoctoral",  # Must check before "doctoral"
        "fellow", "scientist", "researcher",
        "associate", "senior", "staff"
    ]

    # Junior influencer keywords
    junior_keywords = [
        "phd student", "phd candidate",  # More specific than just "phd"
        "doctoral student", "doctoral candidate",  # More specific than just "doctoral"
        "graduate student", "graduate researcher",
        "student", "candidate", "graduate",
        "technician", "assistant", "trainee"
    ]

    # Check job_title first, then extracted_role as fallback
    title_to_check = job_title or extracted_role

    # Ambiguous titles that should defer to publication patterns
    ambiguous_titles = ["researcher", "scientist", "fellow"]

    # Priority 1: Check for decision maker keywords (highest confidence)
    for keyword in decision_keywords:
        if keyword in title_to_check:
            signals.append(f"job_title contains '{keyword}'")
            return Seniority.DECISION_MAKER, signals

    # Priority 2: Check publication patterns for strong evidence (before checking ambiguous titles)
    # 3+ last author papers is strong evidence of being a decision maker
    if last_author_count >= 3:
        signals.append(f"last_author on {last_author_count} papers")
        return Seniority.DECISION_MAKER, signals

    # Priority 3: Check for junior keywords (high confidence)
    for keyword in junior_keywords:
        if keyword in title_to_check:
            signals.append(f"job_title contains '{keyword}'")
            return Seniority.JUNIOR_INFLUENCER, signals

    # Priority 4: Check for senior keywords (medium confidence, but not for ambiguous titles)
    for keyword in senior_keywords:
        if keyword in title_to_check:
            # Skip ambiguous titles - let publication patterns decide
            if keyword in ambiguous_titles and title_to_check.strip().lower() == keyword:
                continue
            signals.append(f"job_title contains '{keyword}'")
            return Seniority.SENIOR_INFLUENCER, signals

    # Priority 5: Check remaining publication patterns
    if first_author_count > 0 and last_author_count == 0:
        signals.append(f"first_author only ({first_author_count} papers, 0 as last)")
        return Seniority.JUNIOR_INFLUENCER, signals

    # Default to UNKNOWN
    if title_to_check:
        signals.append(f"no seniority keywords found in title: '{title_to_check}'")
    else:
        signals.append("no job_title or extracted_role available")

    return Seniority.UNKNOWN, signals


def calculate_data_quality_score(lead: Dict[str, Any]) -> int:
    """
    Calculate sales-prioritized data quality score (0-100).

    Scoring weights:
    - email present: 25 points
    - phone present: 20 points
    - seniority known (not UNKNOWN): 15 points
    - job_title present: 10 points
    - research_areas non-empty: 10 points
    - department present: 5 points
    - country present: 5 points
    - social.linkedin present: 5 points
    - is_active is true: 5 points

    Total possible: 100 points

    Args:
        lead: Lead document

    Returns:
        Data quality score (0-100)
    """
    score = 0

    # Email (25 points)
    if lead.get("email"):
        score += 25

    # Phone (20 points)
    if lead.get("phone"):
        score += 20

    # Seniority known (15 points)
    seniority = lead.get("seniority", Seniority.UNKNOWN)
    if isinstance(seniority, str):
        seniority = Seniority(seniority) if seniority in [s.value for s in Seniority] else Seniority.UNKNOWN
    if seniority != Seniority.UNKNOWN:
        score += 15

    # Job title (10 points)
    if lead.get("job_title"):
        score += 10

    # Research areas (10 points)
    research_areas = lead.get("research_areas", [])
    if research_areas and len(research_areas) > 0:
        score += 10

    # Department (5 points)
    if lead.get("department"):
        score += 5

    # Country (5 points)
    if lead.get("country"):
        score += 5

    # LinkedIn (5 points)
    social = lead.get("social", {})
    if isinstance(social, dict) and social.get("linkedin"):
        score += 5

    # Is active (5 points)
    if lead.get("is_active", True):  # Default to True
        score += 5

    return score


def promote_extracted_profile_fields(lead: Dict[str, Any]) -> Dict[str, Any]:
    """
    Promote fields from extracted_profile to top-level lead fields.

    Only promotes if top-level field is missing/empty and extracted_profile has value.

    Promoted fields:
    - job_title ← extracted_profile.role
    - department ← extracted_profile.department
    - lab_name ← extracted_profile.research_group
    - research_areas ← extracted_profile.research_fields
    - social.{twitter,github,researchgate} ← extracted_profile.social_media

    Args:
        lead: Lead document with extracted_profile

    Returns:
        Dict with promoted fields to merge into lead
    """
    updates = {}
    extracted_profile = lead.get("extracted_profile", {})

    if not extracted_profile:
        return updates

    # Promote job_title from role
    if not lead.get("job_title") and extracted_profile.get("role"):
        updates["job_title"] = extracted_profile["role"]

    # Promote department
    if not lead.get("department") and extracted_profile.get("department"):
        updates["department"] = extracted_profile["department"]

    # Promote lab_name from research_group
    if not lead.get("lab_name") and extracted_profile.get("research_group"):
        updates["lab_name"] = extracted_profile["research_group"]

    # Promote research_areas from research_fields
    current_research_areas = lead.get("research_areas", [])
    extracted_fields = extracted_profile.get("research_fields", [])
    if not current_research_areas and extracted_fields:
        updates["research_areas"] = extracted_fields

    # Promote social media links
    social_media_links = extracted_profile.get("social_media", [])
    if social_media_links:
        social = lead.get("social", {})
        if not isinstance(social, dict):
            social = {}

        for link in social_media_links:
            platform = link.get("platform", "").lower()
            url = link.get("url")

            if not url:
                continue

            # Map platform names to social field keys
            if platform in ["twitter", "x"] and not social.get("twitter"):
                social["twitter"] = url
            elif platform == "github" and not social.get("github"):
                social["github"] = url
            elif platform in ["researchgate", "research gate"] and not social.get("researchgate"):
                social["researchgate"] = url
            elif platform == "linkedin" and not social.get("linkedin"):
                social["linkedin"] = url

        if social:
            updates["social"] = social

    return updates


def enrich_lead_with_calculations(lead: Dict[str, Any]) -> Dict[str, Any]:
    """
    Apply all derived field calculations to a lead document.

    This is a convenience function that applies:
    1. Publication metrics calculation
    2. Extracted profile field promotion
    3. Seniority derivation
    4. Data quality score calculation

    Args:
        lead: Lead document

    Returns:
        Updated lead document with all derived fields
    """
    # 1. Calculate publication metrics
    pub_metrics = calculate_publication_metrics(lead)
    lead.update(pub_metrics)

    # 2. Promote extracted_profile fields
    promoted_fields = promote_extracted_profile_fields(lead)
    lead.update(promoted_fields)

    # 3. Derive seniority
    seniority, signals = derive_seniority(lead)
    lead["seniority"] = seniority.value
    lead["seniority_signals"] = signals
    lead["is_pi"] = (seniority == Seniority.DECISION_MAKER)

    # 4. Calculate data quality score
    lead["data_quality_score"] = calculate_data_quality_score(lead)

    return lead
