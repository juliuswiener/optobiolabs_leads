"""
Fit scoring prompts for OptoLeads.

Prompts used for evaluating how well leads fit criteria, with structured
Pydantic models for LLM output validation.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# =============================================================================
# Pydantic Models for FIT_SCORING_PROMPT
# =============================================================================

class CriteriaScores(BaseModel):
    """Individual criterion scores for fit evaluation."""

    topic_match_direct: int = Field(
        default=0,
        ge=0,
        le=20,
        description="Points for publications directly on target topic",
    )
    topic_match_adjacent: int = Field(
        default=0,
        ge=0,
        le=10,
        description="Points for work in closely related fields",
    )
    optogenetics_keywords: int = Field(
        default=0,
        ge=0,
        le=25,
        description="Points for optogenetics tools/methods in PDF content",
    )
    recent_activity: int = Field(
        default=0,
        ge=0,
        le=15,
        description="Points for activity in last 2 years",
    )
    publication_volume: int = Field(
        default=0,
        ge=0,
        le=10,
        description="Points for 5+ relevant publications",
    )
    high_impact_venue: int = Field(
        default=0,
        ge=0,
        le=10,
        description="Points for top-tier venue publications",
    )
    leadership_role: int = Field(
        default=0,
        ge=0,
        le=10,
        description="Points for first/last/corresponding author",
    )
    strong_affiliation: int = Field(
        default=0,
        ge=0,
        le=10,
        description="Points for research institution affiliation",
    )
    lab_exists: int = Field(
        default=0,
        ge=0,
        le=10,
        description="Points for active research lab",
    )
    collaboration_network: int = Field(
        default=0,
        ge=0,
        le=5,
        description="Points for collaboration with known researchers",
    )


class FitScoringResult(BaseModel):
    """Structured result from fit scoring evaluation."""

    criteria_scores: CriteriaScores = Field(
        description="Individual scores for each criterion"
    )
    total_points: int = Field(
        ge=0,
        le=125,
        description="Sum of all criteria scores before override",
    )
    override: Optional[str] = Field(
        default=None,
        description="Override judgment: 'penalty', 'bonus', or null",
    )
    override_reason: Optional[str] = Field(
        default=None,
        description="Explanation for override judgment",
    )
    override_adjustment: Optional[int] = Field(
        default=None,
        description="Positive or negative adjustment points",
    )
    final_score: int = Field(
        ge=0,
        le=125,
        description="Final score after override adjustment",
    )
    fit_level: str = Field(
        description="Classification: excellent, strong, moderate, weak, or poor"
    )
    risk_flags: List[str] = Field(
        default_factory=list,
        description="Risk flags: field_shift, sparse_data, name_ambiguity, etc.",
    )
    justification: str = Field(
        description="Brief explanation of the score"
    )


# =============================================================================
# Pydantic Models for FEATURE_EXTRACTION_PROMPT
# =============================================================================

class Publication(BaseModel):
    """Extracted publication information."""

    title: str = Field(description="Paper title")
    year: Optional[int] = Field(None, description="Publication year")
    venue: Optional[str] = Field(None, description="Journal or conference name")
    topic_relevance_score: int = Field(
        ge=0,
        le=100,
        description="Relevance score 0-100",
    )
    relevance_criteria_met: List[str] = Field(
        default_factory=list,
        description="List of criteria that awarded points",
    )
    authorship_role: str = Field(
        description="first, last, corresponding, middle, or unknown"
    )


class Affiliation(BaseModel):
    """Extracted affiliation information."""

    institution: str = Field(description="Institution name")
    department: Optional[str] = Field(None, description="Department or lab name")
    role: Optional[str] = Field(None, description="Position held")
    is_current: Optional[bool] = Field(None, description="Current affiliation")
    relevance_label: str = Field(
        description="high, medium, low, none, or unknown"
    )


class Career(BaseModel):
    """Career role assessment."""

    role_level: str = Field(
        description="faculty, postdoc, research_scientist, student, industry_rd, engineer, non_research, or unknown"
    )
    role_title: Optional[str] = Field(None, description="Actual job title")
    role_confidence: str = Field(description="high, medium, or low")


class OnlinePresence(BaseModel):
    """Online presence information."""

    lab_website: Optional[str] = Field(None, description="Lab website URL")
    personal_website: Optional[str] = Field(None, description="Personal website URL")
    google_scholar: Optional[str] = Field(None, description="Google Scholar URL or ID")
    orcid: Optional[str] = Field(None, description="ORCID ID")
    twitter: Optional[str] = Field(None, description="Twitter handle")
    github: Optional[str] = Field(None, description="GitHub username")
    matched_topic_terms: List[str] = Field(
        default_factory=list,
        description="Topic terms found in online profiles",
    )


class Identity(BaseModel):
    """Identity confidence assessment."""

    identity_confidence: str = Field(
        description="high, medium, low, or unknown"
    )
    identity_notes: Optional[str] = Field(
        None,
        description="Explanation of confidence level",
    )


class RiskFlag(BaseModel):
    """Risk flag for data quality or fit concerns."""

    flag: str = Field(
        description="Flag type: domain_mismatch, sparse_data, name_ambiguity, stale_data, inconsistent_data"
    )
    severity: str = Field(description="high, medium, or low")
    details: Optional[str] = Field(None, description="Additional context")


class FeatureExtractionResult(BaseModel):
    """Structured result from feature extraction."""

    publications: List[Publication] = Field(
        default_factory=list,
        description="Extracted publications",
    )
    affiliations: List[Affiliation] = Field(
        default_factory=list,
        description="Extracted affiliations",
    )
    career: Career = Field(description="Career role assessment")
    online_presence: OnlinePresence = Field(description="Online presence data")
    identity: Identity = Field(description="Identity confidence assessment")
    observed_fields: List[str] = Field(
        default_factory=list,
        description="Data fields that were present",
    )
    risk_flags: List[RiskFlag] = Field(
        default_factory=list,
        description="Identified risk flags",
    )


# =============================================================================
# Legacy Model (for backward compatibility)
# =============================================================================

class LegacyRiskFlag(BaseModel):
    """Legacy risk flag for backward compatibility."""

    code: str = Field(
        description="Risk code (e.g., 'domain_mismatch', 'sparse_data', 'name_ambiguity')"
    )
    severity: str = Field(description="Severity level: 'low', 'medium', 'high'")
    description: Optional[str] = Field(None, description="Human-readable description")


class ResearcherFeatureExtraction(BaseModel):
    """Legacy: Structured extraction of researcher features for fit scoring."""

    publications: Optional[Dict[str, Any]] = Field(
        None,
        description="Publication data with 'items' array containing topic scores, authorship roles, years",
    )
    affiliations: Optional[List[Dict[str, Any]]] = Field(
        None,
        description="List of affiliations with relevance_label (high/medium/low/none/unknown)",
    )
    roles: Optional[List[Dict[str, Any]]] = Field(
        None,
        description="List of roles with level (faculty/postdoc/rs/student/industry_rd/engineer/non_research)",
    )
    online_presence: Optional[Dict[str, Any]] = Field(
        None,
        description="Online presence data with matched_terms array",
    )
    identity: Optional[Dict[str, Any]] = Field(
        None,
        description="Identity confidence data with confidence level (high/medium/low/unknown)",
    )
    observed_fields: Optional[List[str]] = Field(
        None,
        description="List of observed field names in the data",
    )
    risk_flags: Optional[List[LegacyRiskFlag]] = Field(
        None,
        description="List of risk flags identified during extraction",
    )


# =============================================================================
# Prompt Templates
# =============================================================================

FIT_SCORING_PROMPT = """
You are an expert research analyst evaluating how well a researcher fits a target research topic.

**Target Topic:** {target_topic}
**Topic Synonyms:** {topic_synonyms}

**Researcher Data:**
{lead_data}

---

**Scoring System:**
Evaluate the researcher against the following criteria. Award points ONLY if the criterion is clearly met:

| Criterion | Points | Description |
|-----------|--------|-------------|
| `topic_match_direct` | +20 | Researcher has publications directly on the target topic |
| `topic_match_adjacent` | +10 | Researcher works in closely related fields (uses synonyms or adjacent methods) |
| `optogenetics_keywords` | +25 | PDF contains optogenetics tools (ChR2, Arch, etc.) AND methods (light stimulation, 473nm, etc.) AND biological context (neurons, brain, etc.) WITHOUT exclusions (DREADD, chemogenetics, etc.). **Award based on keyword richness**: +25 for 10+ tools/methods/context matches, +20 for 6-9 matches, +15 for 4-5 matches, +10 for 2-3 matches, +5 for 1 match. **Award 0 points if any exclusion keywords found (DREADD, CNO, chemogenetics, photobiomodulation).** Check `optogenetics_keywords` field in data if present. |
| `recent_activity` | +15 | Has published or been active in the last 2 years |
| `publication_volume` | +10 | Has 5+ relevant publications in the topic area |
| `high_impact_venue` | +10 | Published in top-tier venues for this field (Nature, Science, field-specific top journals/conferences) |
| `leadership_role` | +10 | First author, last author, or corresponding author on relevant papers |
| `strong_affiliation` | +10 | At a known research institution (university, national lab, corporate research, research institute) |
| `lab_exists` | +10 | Has an active research lab or group |
| `collaboration_network` | +5 | Co-authors with other known researchers in this field |

**Maximum possible score: 125 points**

**Override Judgment:**
After calculating points, apply your expert judgment. Set `override` to one of:
- `"penalty"`: Apply a penalty for significant concerns (e.g., researcher has shifted fields, most work is outdated, sparse data suggests minor player). Subtract 10-30 points.
- `"bonus"`: Apply a bonus for exceptional fit not captured by criteria (e.g., founding figure in the field, wrote the seminal paper, runs the top lab). Add 10-20 points.
- `null`: The point score accurately reflects the fit.

Provide `override_reason` and `override_adjustment` (positive or negative integer) if override is not null.

**Final Score Calculation:**
- `final_score` = total_points + override_adjustment (if any)
- Cap at 0 minimum, 100 maximum

---

**Examples of Researcher Profiles and Expected Judgments:**

**Example 1: Perfect Fit - Field Leader**
A senior professor who has published 50+ papers directly on the target topic over 20 years. Last author on most papers, runs a large lab, published in Nature/Science multiple times, still actively publishing (3 papers this year). Name is synonymous with the field.
→ High points across all criteria (85-95 base). `override`: "bonus" (+10) for field leadership. Final score: 95-100.

**Example 2: Strong Fit - Active Mid-Career Researcher**
An associate professor with 15 relevant publications, mostly as first or last author. Published in good field-specific journals. Active lab with 5 students. Published 2 papers in the last year on the topic. At a well-known university.
→ Strong points (70-80). `override`: null. Final score: 70-80.

**Example 3: Moderate Fit - Adjacent Field**
A researcher whose primary work is in a related but distinct field. Has 3-4 papers that touch on the target topic, usually as middle author or in collaborative projects. Methods overlap but core focus differs.
→ Gets `topic_match_adjacent` but not `topic_match_direct`. Moderate points (35-50). `override`: null. Final score: 35-50.

**Example 4: Weak Fit - Outdated Activity**
A researcher who published heavily on this topic 10-15 years ago but has since moved to other areas. Last relevant publication was 2018. Lab website shows different current focus.
→ May score on `publication_volume` and `high_impact_venue` historically, but misses `recent_activity`. Points (30-45). `override`: "penalty" (-15) for field shift. Final score: 15-30.

**Example 5: Weak Fit - Early Career / Sparse Data**
A PhD student or postdoc with 1-2 relevant publications as middle author. No lab, limited online presence, unclear if they'll continue in this area.
→ Limited points (15-25). `override`: null or "penalty" for uncertainty. Final score: 10-25.

**Example 6: Poor Fit - Name Match Only**
Someone with the same name who works in a completely different field. Publications don't match, institution doesn't match, research area is unrelated.
→ Minimal points (0-5). `override`: "penalty" (-10) for likely wrong person. Final score: 0.

**Example 7: Strong Fit - Industry Research**
A researcher at Google DeepMind, Meta AI, or similar corporate lab. Has 20 relevant publications, presents at top conferences, clearly active in the field but doesn't have "faculty" title.
→ High points on publications and impact (70-85). May miss `strong_affiliation` if not recognized, but corporate research counts. `override`: null. Final score: 70-85.

---

**Risk Flags:**
Identify any concerns that should be flagged (independent of score):
- `field_shift`: Researcher appears to have moved away from this topic
- `sparse_data`: Limited information available to make assessment
- `name_ambiguity`: Common name, possible confusion with other researchers
- `inactive`: No recent publications or activity detected
- `identity_uncertain`: Data may be mixing multiple people

---

**Output Format:**
Return JSON matching this structure:
```json
{{
  "criteria_scores": {{
    "topic_match_direct": 20,
    "topic_match_adjacent": 0,
    "optogenetics_keywords": 25,
    "recent_activity": 15,
    "publication_volume": 10,
    "high_impact_venue": 10,
    "leadership_role": 10,
    "strong_affiliation": 10,
    "lab_exists": 10,
    "collaboration_network": 5
  }},
  "total_points": 115,
  "override": "bonus",
  "override_reason": "Founding researcher in this subfield, wrote the seminal 2015 paper",
  "override_adjustment": 10,
  "final_score": 125,
  "fit_level": "excellent",
  "risk_flags": [],
  "justification": "Senior professor with extensive directly relevant optogenetics publications, active lab, recent high-impact papers. Leading figure in the field with strong keyword matches in PDFs."
}}
```

**Fit Level Classification:**
- `excellent`: final_score >= 90
- `strong`: final_score >= 70
- `moderate`: final_score >= 45
- `weak`: final_score >= 25
- `poor`: final_score < 25
"""


FEATURE_EXTRACTION_PROMPT = """
You are an expert research analyst. Extract structured features from the researcher data below.

**Target Topic:** {target_topic}
**Topic Synonyms:** {synonyms_str}

**Researcher Data:**
{data_bundle}

---

**Extraction Tasks:**

For each extraction task, indicate your confidence and what evidence you found.

**1. Publications**
Extract research papers with:
- `title`: Paper title
- `year`: Publication year
- `venue`: Journal or conference name
- `topic_relevance_score`: 0-100 based on criteria below
- `authorship_role`: first / last / corresponding / middle / unknown

**Topic Relevance Scoring for Publications:**

| Criterion | Points | Description |
|-----------|--------|-------------|
| `title_keyword_match` | +30 | Title contains target topic or synonyms |
| `abstract_keyword_match` | +20 | Abstract mentions target topic or synonyms |
| `methods_overlap` | +20 | Paper uses methods common in target field |
| `venue_is_field_specific` | +15 | Published in a journal/conference known for this topic |
| `cites_field_papers` | +10 | References key papers in the target field |
| `tangential_only` | -20 | Topic mentioned but not central to the paper |

Cap at 0-100. Award points only for evidence you can see in the data.

**Authorship Role Determination:**
- `first`: Listed first, typically did the primary work
- `last`: Listed last, typically the senior/supervising author
- `corresponding`: Marked with asterisk or "corresponding author"
- `middle`: Listed between first and last
- `unknown`: Cannot determine from available data

---

**2. Affiliations**
Extract institutional affiliations with:
- `institution`: Name of university, company, institute
- `department`: Department or lab name if known
- `role`: Position held (if known)
- `is_current`: true / false / unknown
- `relevance_label`: high / medium / low / none / unknown

**Affiliation Relevance Criteria:**

| Label | Criteria |
|-------|----------|
| `high` | Institution known for this research area, OR department directly relevant |
| `medium` | General research institution, department somewhat related |
| `low` | Institution not known for research, or unrelated department |
| `none` | Non-research affiliation (e.g., administrative role) |
| `unknown` | Cannot assess relevance from available data |

---

**3. Career Role**
Determine the researcher's career stage:

| Level | Indicators |
|-------|------------|
| `faculty` | Professor, Assistant/Associate/Full Professor, Lecturer, PI |
| `postdoc` | Postdoctoral researcher, Research Associate (early career) |
| `research_scientist` | Research Scientist, Staff Scientist, Senior Researcher (non-faculty) |
| `student` | PhD student, PhD candidate, Graduate student |
| `industry_rd` | Research role at company (Research Scientist at Google, etc.) |
| `engineer` | Engineering role, even if at research company |
| `non_research` | Administrative, clinical without research, other |
| `unknown` | Cannot determine from available data |

Provide:
- `role_level`: One of the above
- `role_title`: Actual title if known
- `role_confidence`: high / medium / low

---

**4. Online Presence**
Extract:
- `lab_website`: URL if found
- `personal_website`: URL if found
- `google_scholar`: URL or ID if found
- `orcid`: ORCID ID if found
- `twitter`: Handle if found
- `github`: Username if found
- `matched_topic_terms`: List of target topic terms found in online profiles

---

**5. Identity Confidence**
Assess how confident you are that all the data refers to the same person:

| Level | Criteria |
|-------|----------|
| `high` | Consistent name, affiliation trail, publication record links together clearly |
| `medium` | Most data aligns but some gaps or minor inconsistencies |
| `low` | Significant ambiguity, common name, possible data from multiple people |
| `unknown` | Insufficient data to assess |

Provide:
- `identity_confidence`: high / medium / low / unknown
- `identity_notes`: Brief explanation of any concerns

---

**6. Observed Fields**
List which data fields were actually present and usable:
- Example: `["name", "affiliation", "publications", "google_scholar_url"]`

This helps downstream processing know what was available vs. missing.

---

**7. Risk Flags**
Identify potential issues:

| Flag | Severity | When to Apply |
|------|----------|---------------|
| `domain_mismatch` | high/medium/low | Research area doesn't match target topic |
| `sparse_data` | high/medium/low | Very limited information available |
| `name_ambiguity` | high/medium/low | Common name, likely multiple people in results |
| `stale_data` | medium/low | Information appears outdated (old affiliations, no recent pubs) |
| `inconsistent_data` | high/medium | Conflicting information across sources |

Provide as array of `{{"flag": "...", "severity": "...", "details": "..."}}`.

---

**Output Format:**
Return JSON matching this structure:
```json
{{
  "publications": [
    {{
      "title": "Deep Learning for Protein Folding",
      "year": 2023,
      "venue": "Nature",
      "topic_relevance_score": 95,
      "relevance_criteria_met": ["title_keyword_match", "venue_is_field_specific", "methods_overlap"],
      "authorship_role": "first"
    }}
  ],
  "affiliations": [
    {{
      "institution": "Stanford University",
      "department": "Computer Science",
      "role": "Assistant Professor",
      "is_current": true,
      "relevance_label": "high"
    }}
  ],
  "career": {{
    "role_level": "faculty",
    "role_title": "Assistant Professor",
    "role_confidence": "high"
  }},
  "online_presence": {{
    "lab_website": "https://smithlab.stanford.edu",
    "personal_website": null,
    "google_scholar": "https://scholar.google.com/citations?user=xxx",
    "orcid": null,
    "twitter": "@jsmith_ml",
    "github": "jsmith-ml",
    "matched_topic_terms": ["machine learning", "deep learning", "neural networks"]
  }},
  "identity": {{
    "identity_confidence": "high",
    "identity_notes": "Consistent publication record and affiliation history"
  }},
  "observed_fields": ["name", "affiliation", "publications", "google_scholar_url", "twitter"],
  "risk_flags": []
}}
```

---

**Extraction Rules:**
1. Only extract what you can clearly see in the data—do not infer or hallucinate
2. Use `null` or `unknown` for missing information rather than guessing
3. When scoring topic relevance, be strict: only award points for clear evidence
4. If data seems to mix multiple people, flag `name_ambiguity` and note which entries are uncertain
5. Prefer recent information over outdated when conflicts exist
"""


# =============================================================================
# Legacy Prompt Builder (for backward compatibility)
# =============================================================================

def build_feature_extraction_prompt(
    target_topic: str,
    topic_synonyms: List[str],
    data_bundle: Dict[str, Any],
) -> str:
    """
    Build a prompt for extracting researcher features from data (legacy version).

    Args:
        target_topic: The main research topic to evaluate against
        topic_synonyms: Alternative terms for the topic
        data_bundle: Raw researcher data to extract features from

    Returns:
        Formatted prompt string for LLM feature extraction
    """
    synonyms_str = ", ".join(topic_synonyms) if topic_synonyms else "none"

    return FEATURE_EXTRACTION_PROMPT.format(
        target_topic=target_topic,
        synonyms_str=synonyms_str,
        data_bundle=data_bundle,
    )


def get_fit_scoring_prompt(
    target_topic: str,
    topic_synonyms: List[str],
    lead_data: Dict[str, Any],
) -> str:
    """
    Get the fit scoring prompt for a lead.

    Args:
        target_topic: Research topic to evaluate against
        topic_synonyms: Alternative terms for the topic
        lead_data: Lead information dictionary

    Returns:
        Formatted prompt string
    """
    synonyms_str = ", ".join(topic_synonyms) if topic_synonyms else "none"

    return FIT_SCORING_PROMPT.format(
        target_topic=target_topic,
        topic_synonyms=synonyms_str,
        lead_data=lead_data,
    )
