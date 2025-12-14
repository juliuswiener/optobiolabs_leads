"""
Lab website discovery prompts and scoring logic.
"""

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class WebsiteEvaluationResult(BaseModel):
    """Result from LLM evaluation of a potential lab website."""

    url: str = Field(..., description="The URL that was evaluated")
    website_type: str = Field(
        ...,
        description="Type of website: 'lab_homepage', 'faculty_profile', 'department_page', 'other'",
    )
    criteria_scores: Dict[str, int] = Field(
        ...,
        description="Scores for each criterion: mentions_researcher, has_lab_terminology, etc.",
    )
    total_points: int = Field(..., description="Sum of all criteria scores")
    override: Optional[str] = Field(
        None, description="Override judgment: 'reject', 'boost', or null"
    )
    override_reason: Optional[str] = Field(
        None, description="Explanation for override judgment"
    )
    final_score: float = Field(
        ..., description="Final calculated score from 0.0 to 1.0 (or -1 for rejected)"
    )
    domain_never_research: bool = Field(
        False, description="True if this domain can NEVER host research lab websites"
    )
    domain_category: Optional[str] = Field(
        None, description="Category of non-research domain (e.g., 'e-commerce', 'social-media')"
    )
    is_promising: bool = Field(
        ..., description="Whether this is a promising lab website"
    )
    reasoning: str = Field(..., description="Brief reasoning for the evaluation")

    # Backwards compatibility properties
    @property
    def is_promising_page(self) -> bool:
        """Alias for is_promising for backwards compatibility."""
        return self.is_promising

    @property
    def confidence_score(self) -> float:
        """Alias for final_score for backwards compatibility."""
        return max(0.0, self.final_score)  # Convert -1 to 0 for compatibility

    @property
    def evaluated_criteria(self) -> Dict[str, bool]:
        """Convert criteria_scores to boolean dict for backwards compatibility."""
        return {k: v > 0 for k, v in self.criteria_scores.items()}

    @property
    def matched_criteria(self) -> List[str]:
        """Get list of criteria that scored points."""
        return [k for k, v in self.criteria_scores.items() if v > 0]


class BatchEvaluationResult(BaseModel):
    """Batch of evaluation results."""

    results: List[WebsiteEvaluationResult] = Field(
        default_factory=list, description="List of evaluation results"
    )


def compute_adjusted_score(
    evaluated_criteria: Dict[str, bool], website_type: str
) -> float:
    """
    Compute an adjusted score based on evaluated criteria and website type.

    Args:
        evaluated_criteria: Dictionary of criteria and whether they were met
        website_type: Type of website detected

    Returns:
        Score from 0.0 to 1.0
    """
    # Base score from criteria
    if not evaluated_criteria:
        return 0.0

    score = sum(1 for v in evaluated_criteria.values() if v) / len(evaluated_criteria)

    # Boost based on website type
    type_boost = {
        "lab_homepage": 0.3,
        "faculty_profile": 0.2,
        "department_page": 0.1,
        "other": 0.0,
    }

    score += type_boost.get(website_type, 0.0)

    return min(score, 1.0)


def determine_threshold(
    evaluated_criteria: Dict[str, bool], website_type: str
) -> float:
    """
    Determine the threshold score needed for a website to be considered promising.

    Args:
        evaluated_criteria: Dictionary of criteria and whether they were met
        website_type: Type of website detected

    Returns:
        Threshold score from 0.0 to 1.0
    """
    # Lab homepages have lower threshold
    if website_type == "lab_homepage":
        return 0.5

    # Faculty profiles need higher threshold
    if website_type == "faculty_profile":
        return 0.6

    # Department pages need highest threshold
    if website_type == "department_page":
        return 0.7

    # Default threshold
    return 0.6


def build_lab_identification_prompt(
    candidates: List[Dict[str, str]],
    researcher_name: str,
    researcher_affiliation: str = "",
) -> str:
    """
    Build a prompt for the LLM to identify lab websites from a batch of candidates.

    Args:
        candidates: List of candidate URLs with title and snippet
        researcher_name: Name of the researcher
        researcher_affiliation: Researcher's affiliation

    Returns:
        Formatted prompt string
    """
    # Format the candidates list
    candidates_text = ""
    for i, candidate in enumerate(candidates, 1):
        url = candidate.get("url", "")
        title = candidate.get("title", "")
        snippet = candidate.get("snippet", "")
        candidates_text += f"""
**Candidate {i}:**
* URL: {url}
* Page Title: {title}
* Snippet: {snippet}

"""

    affiliation_text = f"\n* Researcher Affiliation: {researcher_affiliation}" if researcher_affiliation else ""

    return f"""
You are an expert at identifying academic research lab websites. Your task is to evaluate a list of candidate URLs to determine which ones are likely to be the primary lab website for a specific researcher.

**Researcher Information:**
* Researcher Name: {researcher_name}{affiliation_text}

**Candidate URLs to Evaluate:**
{candidates_text}

**Scoring System:**
Evaluate each URL against the following criteria. Award points ONLY if the criterion is clearly met:

| Criterion | Points | Description |
|-----------|--------|-------------|
| `mentions_researcher` | +2 | The page explicitly mentions the researcher's name |
| `has_lab_terminology` | +2 | Contains terms like "lab", "laboratory", "group", "team", or "[Name] Lab" |
| `has_research_content` | +2 | Describes research projects, publications, or ongoing work |
| `has_team_members` | +1 | Lists lab members, students, postdocs, or collaborators |
| `is_institution_domain` | +1 | Hosted on .edu, .ac.uk, or known research institution domain |
| `has_contact_info` | +1 | Includes email, office location, or contact form |
| `is_dedicated_site` | +1 | Appears to be a standalone lab website (not a profile within a larger directory) |

**Maximum possible score: 10 points**

**Override Judgment:**
After calculating points, apply your expert judgment. Set `override` to one of:
- `"reject"`: You are confident this is NOT a lab website despite the points (e.g., it's an ad, a journal, a namesake, SEO spam). This sets the final score to -1.
- `"boost"`: You are confident this IS a lab website even if points are modest (e.g., minimalist but clearly legitimate lab site). This adds +2 to the score.
- `null`: The point score accurately reflects the likelihood.

Always provide `override_reason` explaining your judgment if override is not null.

**Final Score Calculation:**
- If `override` = "reject": `final_score` = -1
- If `override` = "boost": `final_score` = (total_points + 2) / 10.0, capped at 1.0
- Otherwise: `final_score` = total_points / 10.0

**Website Type Classification:**
- **lab_homepage**: A dedicated website for a research lab or group (BEST)
- **faculty_profile**: A faculty profile page on a university website (GOOD)
- **department_page**: A department or institute page that mentions the researcher (OK)
- **other**: Publication database, social media, commercial site, or unrelated page (REJECT)

**Domain Blocklist Evaluation:**
If you determine that a domain can NEVER host research lab websites (e.g., e-commerce, social media, news sites, job boards), set:
- `domain_never_research`: true
- `domain_category`: Category of the domain (e.g., "e-commerce", "social-media", "news-media", "job-board", "travel", "entertainment", "lifestyle", "forum", "how-to", "business-directory")

**Research Domains (CAN host lab websites):**
- Universities: .edu, .ac.uk, university.edu, etc.
- Corporate research: microsoft.com/research, ibm.com/research, etc.
- Government labs: nih.gov, nasa.gov, nist.gov, etc.
- Independent research institutes: hhmi.org, salk.edu, mpi.de, etc.

**Non-Research Domains (NEVER host lab websites):**
- E-commerce: amazon.com, ebay.com, walmart.com, shopify.com, etc.
- Social media: facebook.com, twitter.com, instagram.com, linkedin.com, etc.
- News/media: cnn.com, nytimes.com, bbc.com, etc.
- Travel: tripadvisor.com, booking.com, expedia.com, etc.
- Entertainment: netflix.com, spotify.com, youtube.com, etc.
- Job boards: indeed.com, glassdoor.com, monster.com, etc.
- Forums: quora.com, reddit.com, stackexchange.com, etc.
- How-to guides: wikihow.com, ehow.com, etc.
- Business directories: yelp.com, yellowpages.com, crunchbase.com, etc.
- Publication databases: scholar.google.com, pubmed.gov, researchgate.net, orcid.org, semanticscholar.org, etc.

**Important:** When you flag `domain_never_research: true`, the domain will be added to a permanent blocklist and never evaluated again. Be confident in your assessment.

---

**Examples of Page Types and Expected Judgments:**

**Example 1: Classic Academic Lab Website**
A page titled "The Morrison Lab" or "Computational Neuroscience Group". Has a navigation menu with sections like "Research", "People", "Publications", "Join Us". Shows the PI's photo, lists current PhD students and postdocs, describes 3-4 research projects with figures. Hosted on a university subdomain like `morrisonlab.berkeley.edu` or `cs.stanford.edu/~morrison/lab/`.
→ This is the ideal case. High points across all criteria. `override`: null. Expect final_score 0.8-1.0, type "lab_homepage".

**Example 2: Minimal But Legitimate Lab Page**
A simple, perhaps outdated page with just the lab name, a paragraph about research focus, and a list of recent papers. No fancy design, maybe no team page. But the URL is clearly institutional and the content is genuine academic research.
→ May only score 5-6 points, but this is a real lab site. `override`: "boost". Type "lab_homepage".

**Example 3: Faculty Profile in University Directory**
A page within a university's faculty directory system, like `biology.mit.edu/people/jane-doe`. Shows the researcher's title, department, maybe research interests in a paragraph, and an email. No separate "lab" branding—it's clearly a profile template used for all faculty.
→ Useful but not a lab homepage. Moderate points. `override`: null. Type "faculty_profile".

**Example 4: Department "Research Areas" Page**
A department page listing multiple research areas or faculty. The researcher is mentioned as one of several people working in "Machine Learning". No dedicated content about their specific lab.
→ Low signal. The researcher exists here but this isn't their lab site. Type "department_page".

**Example 5: Commercial or SEO Site That Mimics Lab Structure**
A site that has "lab" in the name and talks about "research" but is actually a company, a marketing page, or a content farm. Might mention the researcher's name because they scraped it from somewhere. Often has ads, sells products, or has generic stock photos.
→ May score points on terminology and researcher name, but this is not an academic lab. `override`: "reject". Type "other".

**Example 6: Publication Database or Academic Profile**
Google Scholar, PubMed, ResearchGate, ORCID, Semantic Scholar. Lists the researcher's publications but is not their website—it's a third-party database.
→ `override`: "reject" immediately. These are never lab websites regardless of points. Type "other".

**Example 7: News Article or Press Release**
A university news article about the researcher winning a grant, or a press release about their discovery. Mentions their name, their lab, their research—but this is journalism, not their lab page.
→ May score points for mentions and content, but clearly not a lab website. `override`: "reject". Type "other".

**Example 8: Different Person With Same Name**
A page that scores well on criteria, but the research area, institution, or other details make it clear this is a different "John Smith" than the one we're looking for.
→ `override`: "reject". Type "other". Note the mismatch in override_reason.

**Example 9: Lab That Has Moved or Closed**
A page that was clearly a lab website but now shows "Lab closed in 2019" or "Professor X has moved to University Y". May have archival content.
→ Points may be high, but this is not a current lab website. Consider `override`: "reject" or at minimum note this in reasoning. Type "other" or "lab_homepage" with caveat.

---

**Output Format:**
Return a JSON array with one evaluation object per candidate URL:
```json
[
  {{
    "url": "https://example.edu/lab/",
    "website_type": "lab_homepage",
    "criteria_scores": {{
      "mentions_researcher": 2,
      "has_lab_terminology": 2,
      "has_research_content": 2,
      "has_team_members": 1,
      "is_institution_domain": 1,
      "has_contact_info": 0,
      "is_dedicated_site": 0
    }},
    "total_points": 8,
    "override": null,
    "override_reason": null,
    "final_score": 0.8,
    "domain_never_research": false,
    "domain_category": null,
    "is_promising": true,
    "reasoning": "Dedicated lab website at Stanford with clear research content and team listings. Classic academic lab structure."
  }},
  {{
    "url": "https://amazon.com/some-product",
    "website_type": "other",
    "criteria_scores": {{
      "mentions_researcher": 0,
      "has_lab_terminology": 0,
      "has_research_content": 0,
      "has_team_members": 0,
      "is_institution_domain": 0,
      "has_contact_info": 0,
      "is_dedicated_site": 0
    }},
    "total_points": 0,
    "override": "reject",
    "override_reason": "E-commerce site, cannot host research lab websites",
    "final_score": -1,
    "domain_never_research": true,
    "domain_category": "e-commerce",
    "is_promising": false,
    "reasoning": "This is an Amazon product page, which is an e-commerce domain that never contains research lab websites."
  }}
]
```

**Rules:**
1. `is_promising` = true if final_score >= 0.5 AND website_type is NOT "other"
2. Be strict with points: only award if clearly present
3. Use `override` when your expert judgment diverges from the raw points
4. Publication databases, social media, news articles → always `override`: "reject"
5. **Team Member Matching**: If the page is a lab/group page that lists the researcher as a team member (PhD student, postdoc, research assistant, etc.), this is VALID and PROMISING even if the page title mentions a different PI. Award `mentions_researcher` points and classify as `department_page` or `lab_homepage` depending on the structure.
6. **Name Mismatches**: Only reject if the researcher name/affiliation is completely unrelated (e.g., different field, different person with same name). Do NOT reject lab pages where the researcher is a team member.
7. **Domain Blocklist**: Set `domain_never_research: true` and `domain_category` for domains that can NEVER host research content (e-commerce, social media, news, entertainment, etc.). This helps build a permanent blocklist.

Now evaluate the candidate URLs provided above and return the JSON response."""
