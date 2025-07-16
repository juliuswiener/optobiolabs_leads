"""
LLM Service Module for OptoBioLabs Lead Generation Pipeline

This module provides a unified interface for interacting with Google's Gemini AI
using structured output via response schemas. All functions return validated
Pydantic models, eliminating the need for manual JSON parsing and cleaning.

Updated to use the modern google-genai SDK with response_schema support.
"""

import logging
from typing import List, Optional, Type, TypeVar, Union, cast

from google import genai
from pydantic import BaseModel
from tenacity import (  # For retries
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

# Type variable for generic Pydantic model returns
T = TypeVar("T", bound=BaseModel)

from .config import config  # Import the global config instance
from .pydantic_models import (
    ArticleEvaluation,
    LabWebsiteIdentification,
    OrganizationExtraction,
    OrganizationMatch,
    PersonnelExtractionResult,
    ProfileLinkVerification,
    RelationshipDetection,
    StructuredAffiliation,
)

logger = logging.getLogger(__name__)

# Initialize Gemini client (handle potential errors during configuration)
try:
    if config.env.google_api_key:
        client = genai.Client(api_key=config.env.google_api_key)
        logger.info("Gemini API configured successfully.")
    else:
        client = None
        logger.warning("GOOGLE_API_KEY not found. LLM service will be non-functional.")
except Exception as e:
    client = None
    logger.critical(f"Fatal error configuring Gemini API: {e}")
    # Depending on application design, might want to raise this or exit.

# Decorator for retrying Gemini API calls
gemini_retry_decorator = retry(
    stop=stop_after_attempt(config.app.scrapers.shared.retry_max_attempts),
    wait=wait_exponential(
        multiplier=1,
        min=config.app.scrapers.shared.retry_wait_initial_seconds,
        max=config.app.scrapers.shared.retry_wait_max_seconds,
    ),
    reraise=True,  # Reraise the last exception after attempts are exhausted
)


@gemini_retry_decorator
def _call_gemini_api(
    model_name: str, prompt_text: str, response_schema_class: Type[T]
) -> Optional[T]:
    """
    Internal function to make Gemini API calls with structured output.

    This function uses the new google-genai SDK with response_schema parameter
    to ensure structured JSON output that is automatically validated against
    the provided Pydantic model.

    Args:
        model_name: The Gemini model to use (e.g., "gemini-2.5-flash")
        prompt_text: The prompt to send to the model
        response_schema_class: Pydantic model class for response validation

    Returns:
        Validated Pydantic model instance or None if the API call fails
    """
    if not client:
        logger.error("Gemini client not initialized. Check API key configuration.")
        return None

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt_text,
            config={
                "response_mime_type": "application/json",
                "response_schema": response_schema_class,
            },
        )

        # The new SDK automatically parses and validates the response
        # response.parsed contains the validated Pydantic model instance
        return cast(T, response.parsed)

    except Exception as e:
        logger.error(f"Error in Gemini API call: {e}")
        raise  # Re-raise for retry decorator to handle


def identify_lab_website(
    url: str, title: str, snippet: str
) -> Optional[LabWebsiteIdentification]:
    """
    Identifies if a URL is a lab website using Gemini with structured output.

    Args:
        url: URL to analyze
        title: Page title from search results
        snippet: Page snippet from search results

    Returns:
        LabWebsiteIdentification object or None if the API call fails
    """
    if not client:
        return None  # Guard if API key is missing

    prompt = f"""
    Analyze the following web search result:
    URL: "{url}"
    Title: "{title}"
    Snippet: "{snippet}"

    Determine if this URL points to an official academic research lab website,
    a Principal Investigator's (PI) homepage, or a research group's primary page.
    """

    try:
        logger.debug(f"Sending lab identification request to Gemini for URL: {url}")
        result = _call_gemini_api(
            config.app.llm.gemini_model_name, prompt, LabWebsiteIdentification
        )

        if result:
            logger.info(
                f"Gemini lab ID for {url}: {result.is_lab_website}, Reason: {result.reasoning}"
            )

        return result

    except Exception as e:
        logger.error(f"Error during Gemini lab identification for URL {url}: {e}")
        return None


def extract_personnel_from_webpage(
    markdown_content: str,
    raw_email_list: List[str],
    primary_researcher_name: Optional[str] = None,
) -> Optional[PersonnelExtractionResult]:
    """
    Extracts personnel details from markdown content using Gemini with structured output.

    Args:
        markdown_content: Cleaned markdown content from the webpage
        raw_email_list: List of email addresses found on the page
        primary_researcher_name: Optional context about the primary researcher

    Returns:
        PersonnelExtractionResult object or None if the API call fails
    """
    if not client:
        return None

    prompt = f"""
    You are an expert research assistant. Analyze the provided Markdown content from
    a research lab's webpage and a list of all email strings found on that page.
    Your goal is to identify all key personnel, their roles, their personal email
    addresses, and their main research fields.

    Markdown Webpage Content:
    ---
    {markdown_content}
    ---

    List of all Email Strings Found on Page:
    {raw_email_list}

    Primary Researcher for this Lab (if known, for context): {primary_researcher_name or "Unknown"}

    Identify all distinct individuals who are likely members of the lab or key personnel.
    For each individual:
    a. Extract their full name.
    b. Determine their role/job title.
    c. Identify their primary *personal* email address from the provided list or text context.
       Do NOT assign generic emails (like info@, contact@, admin@, webmaster@, support@, office@)
       as a personal email unless it is explicitly and uniquely linked to an individual in a very
       small lab context. If a clear personal email isn't found for an individual, this field
       should be null or an empty string for the 'email' field.
    d. Briefly list their main research fields or areas of interest if explicitly stated in the content.
    """

    try:
        logger.debug(
            f"Sending personnel extraction request to Gemini (Markdown len: {len(markdown_content)}, Emails: {len(raw_email_list)})"
        )
        result = _call_gemini_api(
            config.app.llm.gemini_model_name, prompt, PersonnelExtractionResult
        )

        if result:
            logger.info(f"Gemini extracted {len(result.personnel)} personnel.")

        return result

    except Exception as e:
        logger.error(f"Error during Gemini personnel extraction: {e}")
        return None


@gemini_retry_decorator
def evaluate_article_relevance(
    title: str, abstract: str, topic: str
) -> Optional[ArticleEvaluation]:
    """
    Evaluates the relevance of a scientific article to a given topic using Gemini
    with structured output.

    Args:
        title: Article title
        abstract: Article abstract
        topic: Topic to evaluate relevance against

    Returns:
        ArticleEvaluation object or None if the API call fails
    """
    if not client:
        logger.warning("GOOGLE_API_KEY not found. Cannot evaluate article relevance.")
        return None

    prompt = f"""
    You are an expert scientific literature reviewer. Evaluate the relevance of the
    following article to the topic "{topic}".
    Provide a relevance score from 1 to 5, where 5 means highly relevant and 1 means not relevant at all.
    Also, provide a brief reasoning for your score based on the title and abstract.

    Article Title: "{title}"
    Article Abstract:
    ---
    {abstract}
    ---

    Evaluate the relevance to the topic: "{topic}"
    """

    try:
        logger.debug(
            f"Sending article evaluation request to Gemini for topic '{topic}' (Title: {title[:100]}...)"
        )
        result = _call_gemini_api(
            config.app.llm.gemini_model_name, prompt, ArticleEvaluation
        )

        if result:
            logger.info(
                f"Gemini article evaluation for '{topic}' (Title: {title[:50]}...): Score {result.score}"
            )

        return result

    except Exception as e:
        logger.error(
            f"Error during Gemini article evaluation for topic '{topic}' (Title: {title[:100]}...): {e}"
        )
        return None


def verify_academic_profile_link(
    url: str, link_text: str, context: str
) -> Optional[ProfileLinkVerification]:
    """
    Verifies if a URL points to an academic researcher profile page using Gemini AI
    with structured output.

    Args:
        url: The URL to verify
        link_text: Anchor text of the link
        context: Surrounding text context (100 chars before/after)

    Returns:
        ProfileLinkVerification object or None if verification fails
    """
    if not client:
        logger.warning("GOOGLE_API_KEY not found. Cannot verify profile link.")
        return None

    prompt = f"""
    Analyze this URL and determine if it's an academic researcher profile page:

    URL: {url}
    Link text: {link_text}
    Context: {context}

    Academic profile pages include:
    - University faculty personal pages
    - Lab member listing pages
    - Research group personnel pages
    - Academic department staff pages

    NOT academic profiles:
    - Social media (LinkedIn, Twitter, Facebook)
    - Company employee pages
    - Personal blogs without academic affiliation
    - Student organization pages
    - Administrative staff pages
    """

    try:
        logger.debug(f"Sending profile verification request to Gemini for URL: {url}")
        result = _call_gemini_api(
            config.app.llm.gemini_model_name, prompt, ProfileLinkVerification
        )

        if result:
            logger.info(
                f"Gemini profile verification for {url}: {result.is_academic_profile}, "
                f"Confidence: {result.confidence_score}, Reason: {result.reasoning}"
            )

        return result

    except Exception as e:
        logger.error(f"Error during Gemini profile verification for URL {url}: {e}")
        return None


# --- Connection Tracking and Organization Management Functions ---


@gemini_retry_decorator
def detect_relationships_from_content(
    personnel_list: List, content_markdown: str, source_url: str
) -> Optional[RelationshipDetection]:
    """
    Analyze content to detect explicit relationships between identified personnel
    using Gemini with structured output.

    Args:
        personnel_list: List of PersonDetail objects found on the webpage
        content_markdown: Cleaned markdown content
        source_url: Source URL for reference

    Returns:
        RelationshipDetection object with detected relationships or None
    """
    if not config.app.feature_flags.relationship_detection_enabled:
        logger.debug("Relationship detection is disabled")
        return None

    if len(personnel_list) < 2:
        return None

    person_names = [person.name for person in personnel_list]

    prompt = f"""
    Analyze this academic webpage content to identify explicit relationships between these people:

    People found: {', '.join(person_names)}

    Content:
    {content_markdown[:4000]}

    Identify explicit relationships mentioned in the text, such as:
    - Supervisor-student relationships (e.g., "Alice supervises Bob's PhD", "Bob is a PhD student under Alice")
    - Research collaborations (e.g., "Alice and Bob collaborate on project X")
    - Hierarchical relationships (e.g., "Alice is the PI", "Bob is a lab manager")
    - Explicit mentions of working together (e.g., "Alice works closely with Bob")

    Only include relationships that are explicitly stated in the content.
    """

    try:
        logger.debug(
            f"Sending relationship detection request to Gemini for {len(person_names)} people"
        )
        result = _call_gemini_api(
            config.app.llm.gemini_model_name, prompt, RelationshipDetection
        )

        if result:
            logger.info(
                f"Gemini detected {len(result.relationships)} relationships for {source_url}"
            )

        return result

    except Exception as e:
        logger.error(f"Error detecting relationships: {e}")
        return None


@gemini_retry_decorator
def match_organization_names(
    new_org_name: str, existing_org_names: List[str]
) -> Optional[OrganizationMatch]:
    """
    Use AI to determine if a new organization name matches existing ones
    using Gemini with structured output.

    Args:
        new_org_name: New organization name to match
        existing_org_names: List of existing organization names

    Returns:
        OrganizationMatch object with match results or None
    """
    if not config.app.feature_flags.organization_linking_enabled:
        logger.debug("Organization linking is disabled")
        return None

    # Handle empty or None organization names
    if not new_org_name or not new_org_name.strip():
        logger.warning("Empty organization name provided for matching")
        return OrganizationMatch(
            is_match=False,
            matched_organization_id=None,
            confidence_score=0.0,
            reasoning="Empty organization name provided",
            canonical_name="",
            variations=[],
        )

    if not existing_org_names:
        return OrganizationMatch(
            is_match=False,
            matched_organization_id=None,
            confidence_score=0.0,
            reasoning="No existing organizations to match against",
            canonical_name=new_org_name,
            variations=[],
        )

    prompt = f"""
    Determine if this new organization name matches any existing organizations:

    New organization: "{new_org_name}"

    Existing organizations:
    {chr(10).join([f"{i}: {name}" for i, name in enumerate(existing_org_names[:20])])}

    Consider:
    - Abbreviations and full names (e.g., "MIT" vs "Massachusetts Institute of Technology")
    - Different formatting or punctuation
    - Departmental vs institutional names (e.g., "Stanford CS" vs "Stanford University")
    - Common variations in academic institution names
    - Partial matches (e.g., "University of California, Berkeley" vs "UC Berkeley")
    """

    try:
        logger.debug(
            f"Sending organization matching request to Gemini for '{new_org_name}' "
            f"against {len(existing_org_names)} existing orgs"
        )
        result = _call_gemini_api(
            config.app.llm.gemini_model_name, prompt, OrganizationMatch
        )

        if result:
            logger.info(
                f"Gemini organization match for '{new_org_name}': {result.is_match}, "
                f"Confidence: {result.confidence_score}"
            )

        return result

    except Exception as e:
        logger.error(f"Error matching organization names: {e}")
        return None


@gemini_retry_decorator
def extract_organizations_from_text(
    text_content: str, context: str = "academic_affiliation"
) -> Optional[OrganizationExtraction]:
    """
    Extract organization names and details from text content using Gemini
    with structured output.

    Args:
        text_content: Text to analyze for organizations
        context: Context hint for extraction

    Returns:
        OrganizationExtraction object with extracted organizations or None
    """
    if not config.app.feature_flags.organization_extraction_enabled:
        logger.debug("Organization extraction is disabled")
        return None

    prompt = f"""
    Extract organization names from this text, focusing on academic and research institutions:

    Context: {context}

    Text:
    {text_content[:2000]}

    Extract organizations and classify them.
    """

    try:
        logger.debug(
            f"Sending organization extraction request to Gemini for context '{context}'"
        )
        result = _call_gemini_api(
            config.app.llm.gemini_model_name, prompt, OrganizationExtraction
        )

        if result:
            logger.info(
                f"Gemini extracted {len(result.organizations)} organizations from text"
            )

        return result

    except Exception as e:
        logger.error(f"Error extracting organizations: {e}")
        return None


@gemini_retry_decorator
def split_affiliation_into_components(
    affiliation_string: str,
) -> Optional[StructuredAffiliation]:
    """
    Splits an academic affiliation string into structured components using Gemini AI
    with structured output.

    This function uses a comprehensive prompt designed to handle complex, real-world
    affiliation strings including multiple delimiters, nested hierarchies, and
    international characters.

    Args:
        affiliation_string: Raw affiliation string to parse

    Returns:
        StructuredAffiliation object with parsed components or None if parsing fails
    """
    if not client:
        logger.warning("GOOGLE_API_KEY not found. Cannot split affiliation components.")
        return None

    # Input validation
    if not affiliation_string or not affiliation_string.strip():
        logger.warning("Empty or whitespace-only affiliation string provided")
        return None

    # Comprehensive prompt based on GEMINI_AFFILIATION_PROMPT.md
    prompt = f"""
    Your task is to act as an expert data extractor specializing in academic and research affiliations. Given a raw text string, you must meticulously parse it into its constituent components. You must handle complex, real-world data, including multiple delimiters, nested hierarchies, and international characters.

    ### Field Extraction Instructions:

    1. **`institution_name`** (string, **required**):
       - Identify the primary name of the university, research institute, hospital, or company.
       - This is the core organizational entity.
       - Example: "University of Cambridge", "Max Planck Institute for Neurobiology", "Google Research".

    2. **`department`** (string, optional):
       - Extract the specific department, faculty, division, or research group.
       - Look for keywords like "Department of", "Faculty of", "Institute of", "Division of", "Lab of".
       - If an affiliation has multiple nested units, select the most specific one as the department and the parent as the institution.
       - Example: "Department of Computer Science", "Wellcome Centre for Human Genetics".

    3. **`city`** (string, optional):
       - The city where the institution is located.
       - Example: "Cambridge", "Göttingen", "Tokyo".

    4. **`state`** (string, optional):
       - The state, province, or region. Most common in US affiliations (e.g., "MA", "CA").
       - Example: "Massachusetts", "California", "Bavaria".

    5. **`country`** (string, optional):
       - The country where the institution is located.
       - Example: "United States", "Germany", "Japan".

    6. **`postal_code`** (string, optional):
       - The ZIP or postal code.
       - Example: "02139", "37073".

    7. **`contact_email`** (string, optional):
       - Extract any email address present in the affiliation string.
       - Should be a properly formatted email address.
       - Example: "daksenov@northshore.org".

    8. **`raw_text`** (string, **required**):
       - You **must** return the original, unaltered input string in its entirety.

    9. **`confidence_score`** (float, **required**):
       - Provide a confidence score between 0.0 and 1.0 for the overall accuracy of your extraction.
       - 1.0: All fields are clearly identifiable and extracted with no ambiguity.
       - 0.9: High confidence, minor ambiguity was resolved.
       - 0.75: Moderate confidence. The affiliation was complex, and some fields might be slightly off but are generally correct.
       - 0.5: Low confidence. The affiliation was highly ambiguous or malformed, and the extraction is a best-effort guess.

    10. **`extraction_method`** (string, optional):
        - Set this value to "gemini_ai".

    11. **`is_current`** (boolean, **required**):
        - Assume the affiliation is current unless there are explicit indicators of it being a past affiliation (e.g., "formerly at...", "previous affiliation:").
        - Default to true.

    ### Special Instructions for Complex Cases:

    - **Multiple Delimiters & Email**: If the string contains multiple affiliations separated by semicolons, focus on parsing the **first complete affiliation** before the semicolon, but extract any email addresses from the entire string.
    - **Non-ASCII Characters**: Handle international characters like "ö", "ü", "ñ" correctly.
    - **Complex Nested Hierarchy**: For affiliations with multiple organizational levels, identify the primary institution and combine nested units appropriately in the department field.

    ### Affiliation String to Parse:
    "{affiliation_string}"

    Parse this affiliation string into its constituent components following the field extraction instructions above.
    """

    try:
        logger.debug(
            f"Sending affiliation parsing request to Gemini (String len: {len(affiliation_string)})"
        )
        result = _call_gemini_api(
            config.app.llm.gemini_model_name, prompt, StructuredAffiliation
        )

        if result:
            logger.info(
                f"Gemini parsed affiliation successfully: "
                f"Institution: {result.institution_name}, "
                f"Confidence: {result.confidence_score}"
            )

        return result

    except Exception as e:
        logger.error(
            f"Error during Gemini affiliation parsing for string: {affiliation_string[:100]}...: {e}"
        )
        return None
