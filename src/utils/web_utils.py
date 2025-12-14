"""
Utility functions for web operations.

This module provides helper functions for web scraping and content processing.
"""

import logging
from typing import Optional, Tuple

from adapters.web.web_client import web_client, WebContent

logger = logging.getLogger(__name__)


def fetch_page_content_requests(url: str) -> Optional[str]:
    """
    Fetches HTML content from a URL using the requests library with retries.

    This function is deprecated in favor of using the unified WebClient.
    """
    logger.warning(
        "fetch_page_content_requests is deprecated. Use web_client.fetch() instead."
    )

    content = web_client.fetch(url, method="requests")
    return content.content if content else None


def fetch_page_content_playwright(
    url: str, return_page: bool = False
) -> Optional[Tuple[str, Optional[object]] | str]:
    """
    Fetches HTML content using Playwright.

    This function is deprecated in favor of using the unified WebClient.
    """
    logger.warning(
        "fetch_page_content_playwright is deprecated. Use web_client.fetch() instead."
    )

    if return_page:
        logger.warning("return_page parameter is not supported in new WebClient")

    content = web_client.fetch(url, method="playwright")
    return content.content if content else None


def clean_html_and_convert_to_markdown(html_content: str) -> str:
    """
    Clean HTML content and convert it to markdown.

    Args:
        html_content: Raw HTML content

    Returns:
        Markdown formatted text
    """
    from bs4 import BeautifulSoup

    # Clean HTML
    soup = BeautifulSoup(html_content, "html.parser")

    # Remove script and style elements
    for script in soup(["script", "style"]):
        script.decompose()

    # Get text and clean it up
    text = soup.get_text()

    # Break into lines and remove leading/trailing space
    lines = (line.strip() for line in text.splitlines())
    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
    text = " ".join(chunk for chunk in chunks if chunk)

    # Convert to markdown (simple approach)
    # In a real implementation, you'd use a proper markdown converter
    return text


def extract_emails_from_html(html_content: str) -> list[str]:
    """
    Extract email addresses from HTML content.

    Args:
        html_content: HTML content to extract emails from

    Returns:
        List of email addresses found
    """
    return web_client.extract_emails(html_content)


def fetch_and_parse_web_content(url: str) -> Optional[WebContent]:
    """
    Fetch and parse web content using the unified web client.

    Args:
        url: URL to fetch content from

    Returns:
        WebContent object if successful, None if failed
    """
    return web_client.fetch(url)


def extract_navigation_section(html_content: str, base_url: str = "") -> str:
    """
    Extract navigation section from HTML and convert to markdown-like format.

    Args:
        html_content: Raw HTML content
        base_url: Base URL for resolving relative links

    Returns:
        Navigation section as markdown with links preserved
    """
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin

    soup = BeautifulSoup(html_content, "html.parser")

    # Find navigation elements (nav, header, or common nav classes/ids)
    nav_elements = []

    # Look for <nav> tags
    nav_elements.extend(soup.find_all("nav"))

    # Look for <header> tags
    nav_elements.extend(soup.find_all("header"))

    # Look for common navigation class names
    for class_name in ["navigation", "navbar", "nav-bar", "menu", "main-menu", "header-menu"]:
        nav_elements.extend(soup.find_all(class_=lambda x: x and class_name in x.lower()))

    # Look for common navigation IDs
    for id_name in ["navigation", "navbar", "nav", "menu", "main-menu", "header"]:
        element = soup.find(id=lambda x: x and id_name in x.lower())
        if element:
            nav_elements.append(element)

    if not nav_elements:
        return ""

    # Extract links from navigation
    nav_lines = ["# Navigation Menu\n"]
    seen_links = set()

    for nav_elem in nav_elements:
        links = nav_elem.find_all("a", href=True)
        for link in links:
            href = link.get("href", "")
            text = link.get_text(strip=True)

            if not text or not href:
                continue

            # Resolve relative URLs
            if base_url and not href.startswith(("http://", "https://", "mailto:", "#")):
                href = urljoin(base_url, href)

            # Skip anchor links and mailto
            if href.startswith(("#", "mailto:", "javascript:")):
                continue

            link_key = (text.lower(), href.lower())
            if link_key not in seen_links:
                seen_links.add(link_key)
                nav_lines.append(f"- [{text}]({href})")

    return "\n".join(nav_lines) if len(nav_lines) > 1 else ""
