"""
Prefect tasks for data extraction.

Provides tasks for fetching HTML content, extracting emails, extracting
personnel information using LLMs, and processing web content.
"""

from typing import Dict, Any, List, Optional
from datetime import timedelta
import re
import requests
from bs4 import BeautifulSoup
import phonenumbers
from phonenumbers import PhoneNumberMatcher

from operations.llm import call_llm_task
from shared.config import config

# Get default LLM provider from config
DEFAULT_LLM_PROVIDER = config.llm.llm_provider


def fetch_html(
    url: str,
    timeout: int = 30,
    headers: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Fetch HTML content from a URL.

    Args:
        url: URL to fetch
        timeout: Request timeout in seconds
        headers: Optional HTTP headers

    Returns:
        Dict with:
            - url: The fetched URL
            - status_code: HTTP status code
            - content: HTML content
            - success: Whether fetch succeeded

    Example:
        ... def fetch_flow():
        ...     result = fetch_html("https://example.com")
        ...     if result['success']:
        ...         print(f"Fetched {len(result['content'])} bytes")
        ...     return result
    """
    default_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

    if headers:
        default_headers.update(headers)

    try:
        response = requests.get(url, timeout=timeout, headers=default_headers)
        response.raise_for_status()

        return {
            "url": url,
            "status_code": response.status_code,
            "content": response.text,
            "success": True,
        }

    except requests.RequestException as e:
        return {
            "url": url,
            "status_code": getattr(e.response, "status_code", None) if hasattr(e, "response") else None,
            "content": None,
            "success": False,
            "error": str(e),
        }


def extract_emails_from_html(html_content: str) -> List[str]:
    """
    Extract email addresses from HTML content.

    Args:
        html_content: HTML content as string

    Returns:
        List of unique email addresses found

    Example:
        ... def extract_flow():
        ...     html = fetch_html("https://example.com/contact")
        ...     if html['success']:
        ...         emails = extract_emails_from_html(html['content'])
        ...         print(f"Found {len(emails)} emails")
        ...     return emails
    """
    # Parse HTML
    soup = BeautifulSoup(html_content, "html.parser")

    # Get text content
    text = soup.get_text()

    # Also check mailto links
    mailto_links = soup.find_all("a", href=re.compile(r"^mailto:"))
    mailto_emails = [
        link["href"].replace("mailto:", "").split("?")[0]
        for link in mailto_links
    ]

    # Email regex pattern
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'

    # Find emails in text
    text_emails = re.findall(email_pattern, text)

    # Combine and deduplicate
    all_emails = set(mailto_emails + text_emails)

    # Filter out common false positives
    filtered_emails = [
        email for email in all_emails
        if not email.lower().endswith((".png", ".jpg", ".gif", ".css"))
    ]

    return sorted(filtered_emails)


def extract_text_from_html(
    html_content: str,
    remove_scripts: bool = True,
    remove_styles: bool = True,
) -> str:
    """
    Extract clean text from HTML, removing scripts and styles.

    Args:
        html_content: HTML content as string
        remove_scripts: Remove <script> tags
        remove_styles: Remove <style> tags

    Returns:
        Clean text content

    Example:
        ... def text_extract_flow():
        ...     html = fetch_html("https://example.com")
        ...     text = extract_text_from_html(html['content'])
        ...     return text
    """
    soup = BeautifulSoup(html_content, "html.parser")

    # Remove script and style tags
    if remove_scripts:
        for script in soup(["script"]):
            script.decompose()

    if remove_styles:
        for style in soup(["style"]):
            style.decompose()

    # Get text
    text = soup.get_text()

    # Clean up whitespace
    lines = (line.strip() for line in text.splitlines())
    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
    text = "\n".join(chunk for chunk in chunks if chunk)

    return text


def extract_personnel_with_llm(
    text_content: str,
    lab_name: Optional[str] = None,
    provider: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Extract personnel information from text using an LLM.

    Args:
        text_content: Text content from lab website
        lab_name: Name of the lab (optional, for context)
        provider: LLM provider to use (defaults to config.llm.llm_provider)

    Returns:
        List of dicts with:
            - name: Person's name
            - role: Their role/position
            - email: Email address (if found)
            - description: Brief description

    Example:
        ... def personnel_flow():
        ...     html = fetch_html("https://lab.example.com/people")
        ...     text = extract_text_from_html(html['content'])
        ...     personnel = extract_personnel_with_llm(
        ...         text,
        ...         lab_name="Optogenetics Lab"
        ...     )
        ...     return personnel
    """
    # Use configured provider if not specified
    if provider is None:
        provider = DEFAULT_LLM_PROVIDER

    # Build prompt
    system_prompt = """You are an expert at extracting information about research lab personnel from website text.
Extract all people mentioned with their roles, names, and any contact information.
Return the results as a structured list."""

    user_prompt = f"""Extract information about all personnel from this lab website text.

{f"Lab name: {lab_name}" if lab_name else ""}

Text:
{text_content[:4000]}  # Limit to avoid token limits

For each person, extract:
- Full name
- Role/position (e.g., PI, Postdoc, PhD Student)
- Email address (if mentioned)
- Brief description of their work (1 sentence)

Format your response as a JSON array of objects with keys: name, role, email, description.
If information is not available, use null for that field.
"""

    try:
        # Call LLM
        response = call_llm_task(
            prompt=user_prompt,
            provider=provider,
            system=system_prompt,
            temperature=0.3,  # Lower temperature for more consistent extraction
            context="personnel_extraction",
        )

        # Try to parse JSON from response
        import json

        # Extract JSON from response (may have markdown formatting)
        json_match = re.search(r'\[.*\]', response, re.DOTALL)

        if json_match:
            personnel_list = json.loads(json_match.group())
            return personnel_list
        else:
            # Fallback: return raw response
            return [{"raw_response": response}]

    except Exception as e:
        return [{"error": str(e)}]


def extract_contact_info(html_content: str) -> Dict[str, Any]:
    """
    Extract all contact information from HTML.

    Args:
        html_content: HTML content as string

    Returns:
        Dict with:
            - emails: List of email addresses
            - phones: List of phone numbers
            - addresses: List of physical addresses (if found)
            - social_links: Dict of social media links

    Example:
        ... def contact_flow():
        ...     html = fetch_html("https://example.com/contact")
        ...     info = extract_contact_info(html['content'])
        ...     return info
    """
    soup = BeautifulSoup(html_content, "html.parser")
    text = soup.get_text()

    # Extract emails
    emails = extract_emails_from_html(html_content)

    # Extract phone numbers using phonenumbers library (supports international)
    phones = []
    phone_numbers_seen = set()

    # First try to find numbers with explicit country codes
    for match in PhoneNumberMatcher(text, None):
        try:
            # Format as E164 (international standard format)
            formatted = phonenumbers.format_number(
                match.number, phonenumbers.PhoneNumberFormat.E164
            )
            if formatted not in phone_numbers_seen:
                phone_numbers_seen.add(formatted)
                phones.append(formatted)
        except Exception:
            continue

    # Also try common regions to catch numbers without country codes
    # (US, GB, DE, FR, CH, etc. - common research institution countries)
    for region in ["US", "GB", "DE", "FR", "CH", "CA", "AU", "JP", "CN"]:
        try:
            for match in PhoneNumberMatcher(text, region):
                # Validate that it's a possible number
                if phonenumbers.is_possible_number(match.number):
                    formatted = phonenumbers.format_number(
                        match.number, phonenumbers.PhoneNumberFormat.E164
                    )
                    if formatted not in phone_numbers_seen:
                        phone_numbers_seen.add(formatted)
                        phones.append(formatted)
        except Exception:
            continue

    # Extract social media links
    social_links = {}

    # Find all links
    for link in soup.find_all("a", href=True):
        href = link["href"].lower()

        if "linkedin.com" in href:
            social_links["linkedin"] = link["href"]
        elif "twitter.com" in href or "x.com" in href:
            social_links["twitter"] = link["href"]
        elif "github.com" in href:
            social_links["github"] = link["href"]
        elif "orcid.org" in href:
            social_links["orcid"] = link["href"]

    return {
        "emails": emails,
        "phones": phones,
        "social_links": social_links,
    }


def fetch_and_extract_personnel(
    url: str,
    lab_name: Optional[str] = None,
    use_llm: bool = True,
    provider: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Fetch a URL and extract personnel information.

    This is a convenience task that combines fetch_html, extract_text,
    and extract_personnel_with_llm.

    Args:
        url: URL to fetch
        lab_name: Name of the lab (for context)
        use_llm: Whether to use LLM for extraction
        provider: LLM provider to use (defaults to config.llm.llm_provider)

    Returns:
        Dict with:
            - url: The fetched URL
            - success: Whether extraction succeeded
            - personnel: List of extracted personnel
            - contact_info: General contact information
            - error: Error message (if failed)

    Example:
        ... def extract_lab_flow():
        ...     result = fetch_and_extract_personnel(
        ...         "https://lab.stanford.edu/people",
        ...         lab_name="Deisseroth Lab",
        ...         use_llm=True
        ...     )
        ...     if result['success']:
        ...         print(f"Found {len(result['personnel'])} people")
        ...     return result
    """
    # Use configured provider if not specified
    if provider is None:
        provider = DEFAULT_LLM_PROVIDER

    # Fetch HTML
    html_result = fetch_html(url)

    if not html_result["success"]:
        return {
            "url": url,
            "success": False,
            "error": html_result.get("error", "Failed to fetch HTML"),
        }

    html_content = html_result["content"]

    # Extract contact info
    contact_info = extract_contact_info(html_content)

    # Extract personnel
    if use_llm:
        text = extract_text_from_html(html_content)
        personnel = extract_personnel_with_llm(text, lab_name, provider)
    else:
        # Simple extraction: just get emails
        personnel = [{"email": email} for email in contact_info["emails"]]

    return {
        "url": url,
        "success": True,
        "personnel": personnel,
        "contact_info": contact_info,
    }
