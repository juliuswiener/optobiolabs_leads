"""
Prefect flow for extracting personnel and contact information from websites.

This flow orchestrates HTML fetching, parsing, and LLM-based personnel extraction
to gather contact information from lab websites.
"""

from typing import Dict, Any, List, Optional

from operations.extraction import (
    fetch_html,
    extract_emails_from_html,
    extract_text_from_html,
    extract_personnel_with_llm,
    extract_contact_info,
    fetch_and_extract_personnel,
)
from shared.config import config

# Get default LLM provider from config
DEFAULT_LLM_PROVIDER = config.llm.llm_provider


def extract_personnel_flow(
    url: str,
    lab_name: Optional[str] = None,
    use_llm: bool = True,
    provider: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Extract personnel information from a lab website URL.

    Args:
        url: URL to extract from
        lab_name: Name of the lab (for context)
        use_llm: Whether to use LLM for extraction
        provider: LLM provider to use (defaults to config.llm.llm_provider)

    Returns:
        Dict with:
            - url: The fetched URL
            - success: Whether extraction succeeded
            - personnel: List of extracted personnel
            - contact_info: General contact information

    Example:
        >>> result = extract_personnel_flow(
        ...     "https://lab.stanford.edu/people",
        ...     lab_name="Deisseroth Lab",
        ...     use_llm=True
        ... )
        >>> if result['success']:
        ...     print(f"Found {len(result['personnel'])} people")
    """
    # Use configured provider if not specified
    if provider is None:
        provider = DEFAULT_LLM_PROVIDER

    result = fetch_and_extract_personnel(
        url=url,
        lab_name=lab_name,
        use_llm=use_llm,
        provider=provider,
    )
    return result


def extract_contact_flow(
    url: str,
) -> Dict[str, Any]:
    """
    Extract contact information from a URL.

    Args:
        url: URL to extract from

    Returns:
        Dict with:
            - success: Whether fetch succeeded
            - emails: List of email addresses
            - phones: List of phone numbers
            - social_links: Dict of social media links

    Example:
        >>> result = extract_contact_flow("https://example.com/contact")
        >>> if result['success']:
        ...     print(f"Found {len(result['emails'])} emails")
    """
    # Fetch HTML
    html_result = fetch_html(url)

    if not html_result["success"]:
        return {
            "success": False,
            "error": html_result.get("error", "Failed to fetch HTML"),
        }

    # Extract contact info
    contact_info = extract_contact_info(html_result["content"])
    contact_info["success"] = True
    contact_info["url"] = url

    return contact_info


def batch_extract_personnel_flow(
    urls: List[Dict[str, str]],
    use_llm: bool = True,
    provider: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Extract personnel from multiple URLs in parallel.

    Args:
        urls: List of dicts with keys:
            - url: URL to extract from
            - lab_name: Optional lab name
        use_llm: Whether to use LLM for extraction
        provider: LLM provider to use (defaults to config.llm.llm_provider)

    Returns:
        List of extraction results for each URL

    Example:
        >>> urls = [
        ...     {"url": "https://lab1.edu/people", "lab_name": "Lab 1"},
        ...     {"url": "https://lab2.edu/team", "lab_name": "Lab 2"},
        ... ]
        >>> results = batch_extract_personnel_flow(urls, use_llm=True)
        >>> successful = [r for r in results if r.get('success')]
        >>> print(f"Successfully extracted {len(successful)}/{len(urls)}")
    """
    # Use configured provider if not specified
    if provider is None:
        provider = DEFAULT_LLM_PROVIDER

    results = []

    for url_info in urls:
        url = url_info.get("url")
        lab_name = url_info.get("lab_name")

        if not url:
            results.append({"error": "Missing URL"})
            continue

        result = fetch_and_extract_personnel(
            url=url,
            lab_name=lab_name,
            use_llm=use_llm,
            provider=provider,
        )
        results.append(result)

    return results


def extract_emails_flow(
    html_content: str,
) -> List[str]:
    """
    Extract email addresses from HTML content.

    Args:
        html_content: HTML content as string

    Returns:
        List of unique email addresses

    Example:
        >>> html = "<a href='mailto:test@example.com'>Contact</a>"
        >>> emails = extract_emails_flow(html)
        >>> print(f"Found {len(emails)} emails")
    """
    emails = extract_emails_from_html(html_content)
    return emails


def full_extraction_pipeline_flow(
    url: str,
    lab_name: Optional[str] = None,
    extract_personnel: bool = True,
    extract_contacts: bool = True,
    use_llm: bool = True,
    provider: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Run complete extraction pipeline on a URL.

    This flow:
    1. Fetches HTML from URL
    2. Extracts text content
    3. Extracts personnel (if requested)
    4. Extracts contact info (if requested)

    Args:
        url: URL to extract from
        lab_name: Name of the lab (for context)
        extract_personnel: Whether to extract personnel
        extract_contacts: Whether to extract contact info
        use_llm: Whether to use LLM for personnel extraction
        provider: LLM provider to use (defaults to config.llm.llm_provider)

    Returns:
        Dict with all extraction results

    Example:
        >>> result = full_extraction_pipeline_flow(
        ...     "https://lab.stanford.edu",
        ...     lab_name="Deisseroth Lab",
        ...     extract_personnel=True,
        ...     extract_contacts=True,
        ...     use_llm=True
        ... )
        >>> print(f"Success: {result['success']}")
        >>> print(f"Personnel: {len(result.get('personnel', []))}")
        >>> print(f"Emails: {len(result.get('contact_info', {}).get('emails', []))}")
    """
    # Use configured provider if not specified
    if provider is None:
        provider = DEFAULT_LLM_PROVIDER

    # Fetch HTML
    html_result = fetch_html(url)

    if not html_result["success"]:
        return {
            "success": False,
            "url": url,
            "error": html_result.get("error", "Failed to fetch HTML"),
        }

    html_content = html_result["content"]

    # Extract text (runs in parallel with contact extraction)
    text_content = extract_text_from_html(html_content)

    # Extract contact info (runs in parallel with text extraction)
    contact_info = None
    if extract_contacts:
        contact_info = extract_contact_info(html_content)

    # Extract personnel (runs after text is extracted)
    personnel = None
    if extract_personnel and use_llm:
        personnel = extract_personnel_with_llm(
            text_content=text_content,
            lab_name=lab_name,
            provider=provider,
        )
    elif extract_personnel:
        # Simple extraction: just get emails
        emails = extract_emails_from_html(html_content)
        personnel = [{"email": email} for email in emails]

    return {
        "success": True,
        "url": url,
        "lab_name": lab_name,
        "text_length": len(text_content),
        "personnel": personnel,
        "contact_info": contact_info,
    }


def extract_and_save_to_lead_flow(
    lead_id: str,
    url: str,
    lab_name: Optional[str] = None,
    use_llm: bool = True,
    provider: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Extract personnel/contact info from URL and save to lead record.

    This flow combines extraction with database updates to ensure
    extracted contact information (emails, phones) is saved to the lead.

    Args:
        lead_id: MongoDB ObjectId as string
        url: URL to extract from
        lab_name: Name of the lab (for context)
        use_llm: Whether to use LLM for extraction
        provider: LLM provider to use (defaults to config.llm.llm_provider)

    Returns:
        Dict with:
            - success: Whether extraction and save succeeded
            - extraction: Extraction results
            - update: Database update results

    Example:
        >>> result = extract_and_save_to_lead_flow(
        ...     lead_id="507f1f77bcf86cd799439011",
        ...     url="https://lab.stanford.edu/people",
        ...     use_llm=True
        ... )
        >>> if result['success']:
        ...     print(f"Emails found: {result['update']['emails_found']}")
        ...     print(f"Phones found: {result['update']['phones_found']}")
    """
    from operations.database import update_lead_with_extraction

    # Use configured provider if not specified
    if provider is None:
        provider = DEFAULT_LLM_PROVIDER

    # Step 1: Extract personnel and contact info
    extraction_result = fetch_and_extract_personnel(
        url=url,
        lab_name=lab_name,
        use_llm=use_llm,
        provider=provider,
    )

    if not extraction_result.get("success"):
        return {
            "success": False,
            "error": extraction_result.get("error", "Extraction failed"),
            "extraction": extraction_result,
        }

    # Step 2: Save extraction results to lead
    update_result = update_lead_with_extraction(
        lead_id=lead_id,
        extraction_result=extraction_result,
        url=url,
    )

    return {
        "success": update_result.get("success", False),
        "extraction": extraction_result,
        "update": update_result,
    }


def extract_text_flow(
    url: str,
) -> Dict[str, Any]:
    """
    Fetch URL and extract clean text content.

    Args:
        url: URL to fetch

    Returns:
        Dict with:
            - success: Whether extraction succeeded
            - url: The URL
            - text: Clean text content
            - length: Text length

    Example:
        >>> result = extract_text_flow("https://example.com")
        >>> if result['success']:
        ...     print(f"Extracted {result['length']} characters")
    """
    # Fetch HTML
    html_result = fetch_html(url)

    if not html_result["success"]:
        return {
            "success": False,
            "url": url,
            "error": html_result.get("error", "Failed to fetch HTML"),
        }

    # Extract text
    text = extract_text_from_html(html_result["content"])

    return {
        "success": True,
        "url": url,
        "text": text,
        "length": len(text),
    }
