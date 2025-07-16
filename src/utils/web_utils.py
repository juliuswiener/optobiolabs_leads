import logging
import os
import re
import time
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

import markdownify
import requests
from bs4 import BeautifulSoup, Comment
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from tenacity import (  # For retries
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.shared.config import config  # Uses config instance directly

logger = logging.getLogger(__name__)

# Decorator for retrying web fetching operations
web_fetch_retry_decorator = retry(
    stop=stop_after_attempt(config.app.scrapers.shared.retry_max_attempts),
    wait=wait_exponential(
        multiplier=1,
        min=config.app.scrapers.shared.retry_wait_initial_seconds,
        max=config.app.scrapers.shared.retry_wait_max_seconds,
    ),
    retry=retry_if_exception_type(
        (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            PlaywrightTimeoutError,
        )
    ),  # Add specific errors to retry on
    reraise=True,
)


@web_fetch_retry_decorator
def fetch_page_content_requests(url: str) -> Optional[str]:
    """Fetches HTML content from a URL using the requests library with retries."""
    logger.debug(f"Fetching (requests): {url}")
    try:
        response = requests.get(
            url,
            headers={"User-Agent": config.app.scrapers.shared.user_agent},
            timeout=config.app.scrapers.shared.requests_timeout_seconds,
        )
        response.raise_for_status()
        return response.text
    except (
        requests.exceptions.RequestException
    ) as e:  # This will be caught by tenacity if it's a timeout/connection error
        logger.error(
            f"Requests error (final attempt or non-retryable) for URL {url}: {e}"
        )
        raise  # Reraise to be handled by tenacity or calling function


@web_fetch_retry_decorator
def fetch_page_content_playwright(url: str) -> Optional[str]:
    """Fetches HTML content from a URL using Playwright with retries, for dynamic content."""
    logger.debug(f"Fetching (Playwright): {url}")
    content: Optional[str] = None
    playwright_instance = None
    browser = None
    try:
        with sync_playwright() as playwright_instance:
            browser = playwright_instance.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=config.app.scrapers.shared.user_agent
            )
            page = context.new_page()

            # Optional: Block non-essential resources. This can be aggressive.
            # page.route("**/*", lambda route: route.abort() if route.request.resource_type in {"image", "stylesheet", "font", "media", "other"} else route.continue_())

            page.goto(
                url,
                timeout=config.app.scrapers.shared.playwright_timeout_milliseconds,
                wait_until="domcontentloaded",
            )
            content = page.content()
            browser.close()  # Ensure browser is closed in the happy path
        return content
    except (
        PlaywrightError
    ) as e:  # General Playwright errors or specific TimeoutError if not caught by tenacity
        logger.error(
            f"Playwright error (final attempt or non-retryable) for URL {url}: {e}"
        )
        if (
            playwright_instance and browser and not browser.is_closed()
        ):  # Attempt to capture error state if possible
            try:
                # Ensure the error log directory exists
                os.makedirs(
                    config.app.scrapers.shared.playwright_error_log_dir, exist_ok=True
                )
                safe_filename = re.sub(
                    r"[^\w\-_\. ]", "_", url
                )  # Sanitize URL for filename
                timestamp = time.strftime("%Y%m%d-%H%M%S")
                screenshot_path = os.path.join(
                    config.app.scrapers.shared.playwright_error_log_dir,
                    f"error_{timestamp}_{safe_filename}.png",
                )
                html_path = os.path.join(
                    config.app.scrapers.shared.playwright_error_log_dir,
                    f"error_{timestamp}_{safe_filename}.html",
                )

                if page and not page.is_closed():  # Check if page object is valid
                    page.screenshot(path=screenshot_path)
                    logger.info(
                        f"Saved Playwright error screenshot to {screenshot_path}"
                    )
                    with open(html_path, "w", encoding="utf-8") as f:
                        f.write(
                            page.content()
                            if not page.is_closed()
                            else "Page was closed before HTML could be saved."
                        )
                    logger.info(f"Saved Playwright error HTML to {html_path}")
            except Exception as log_err:
                logger.error(
                    f"Failed to save Playwright error diagnostic files for {url}: {log_err}"
                )
        raise  # Reraise the original error to be handled by tenacity or calling function
    finally:
        if playwright_instance and browser and not browser.is_closed():
            browser.close()


def clean_html_and_convert_to_markdown(html_content: str) -> str:
    """
    Cautiously cleans HTML by removing configured non-informational tags
    and then converts the remaining structure to Markdown.
    """
    if not html_content:
        return ""
    soup = BeautifulSoup(html_content, "html.parser")

    for (
        tag_name
    ) in config.app.scrapers.shared.html_tags_to_strip_entirely:  # Use from config
        for tag in soup.find_all(tag_name):
            tag.decompose()
    for element in soup.find_all(string=lambda text: isinstance(text, Comment)):
        element.extract()

    target_element_for_markdown = soup.body if soup.body else soup
    try:
        md = markdownify.markdownify(
            str(target_element_for_markdown), heading_style=markdownify.ATX
        )
    except Exception as e:
        logger.error(f"Error during markdownify conversion: {e}")
        md = ""
    if md:
        md = re.sub(r"(\n\s*){3,}", "\n\n", md).strip()
    return md


def extract_emails_from_html(html_content: str) -> List[str]:
    """
    Extracts potential email address strings from HTML content.
    It looks for 'mailto:' links and uses a regex for general text patterns.
    Note: This method will not reliably extract heavily obfuscated emails
    (e.g., "name [at] domain [dot] com", or emails embedded in images).
    More advanced techniques would be needed for comprehensive obfuscation handling.
    """
    if not html_content:
        return []
    emails_found: set[str] = set()
    try:
        soup = BeautifulSoup(html_content, "html.parser")
        for a_tag in soup.find_all("a", href=True):
            href_value = a_tag["href"]
            if href_value.lower().startswith("mailto:"):
                email_candidate = href_value[7:].split("?")[0].strip()
                if re.fullmatch(
                    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", email_candidate
                ):
                    emails_found.add(email_candidate)
        page_text = soup.get_text(separator=" ")
        email_regex = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,63}"
        for match in re.finditer(email_regex, page_text):
            emails_found.add(match.group(0).strip())
        logger.debug(
            f"Extracted {len(emails_found)} unique raw email strings from HTML."
        )
        return list(emails_found)
    except Exception as e:
        logger.error(f"Error during email extraction from HTML: {e}")
        return []


def extract_academic_profile_links(
    html_content: str, base_url: str
) -> List[Dict[str, str]]:
    """
    Extract potential academic profile links from HTML content.

    Args:
        html_content: HTML content to parse
        base_url: Base URL for resolving relative links

    Returns:
        List of dicts with keys: url, text, context
        Limited to 10 most promising links per page
    """
    if not html_content:
        logger.debug("No HTML content provided for link extraction")
        return []

    try:
        soup = BeautifulSoup(html_content, "html.parser")
        potential_links = []

        # Find all anchor tags with href attributes
        for a_tag in soup.find_all("a", href=True):
            try:
                # Use same pattern as existing email extraction code
                href_value = a_tag["href"]

                # Handle case where href might be a list or string
                if isinstance(href_value, list):
                    href = href_value[0].strip() if href_value else ""
                else:
                    href = str(href_value).strip()

                if not href:
                    continue

                # Resolve relative URLs to absolute URLs
                absolute_url = urljoin(base_url, href)

                # Basic filtering - exclude obvious non-academic domains and extensions
                if _should_exclude_url(absolute_url):
                    continue

                # Extract link text
                link_text = a_tag.get_text(strip=True)
                if not link_text:
                    continue

                # Extract surrounding context (100 chars before/after)
                context = _extract_link_context(a_tag, 100)

                potential_links.append(
                    {"url": absolute_url, "text": link_text, "context": context}
                )

            except Exception as e:
                logger.debug(f"Error processing individual link: {e}")
                continue

        # Sort by potential relevance and limit to 10 most promising
        promising_links = _rank_and_filter_links(potential_links)

        logger.debug(
            f"Extracted {len(promising_links)} potential academic profile links from {len(potential_links)} total links"
        )
        return promising_links[:10]  # Hard limit to 10 links

    except Exception as e:
        logger.error(f"Error extracting academic profile links: {e}")
        return []


def _should_exclude_url(url: str) -> bool:
    """
    Filter out URLs that are unlikely to be academic profile pages.

    Args:
        url: URL to check

    Returns:
        True if URL should be excluded, False otherwise
    """
    try:
        parsed = urlparse(url.lower())
        domain = parsed.netloc
        path = parsed.path

        # Exclude common non-academic domains
        excluded_domains = {
            "facebook.com",
            "twitter.com",
            "linkedin.com",
            "instagram.com",
            "youtube.com",
            "google.com",
            "microsoft.com",
            "apple.com",
            "amazon.com",
            "github.com",
            "stackoverflow.com",
            "wikipedia.org",
            "researchgate.net",
            "scholar.google.com",  # These are academic but not profile pages
        }

        # Check if domain or its parent domain is in excluded list
        for excluded in excluded_domains:
            if domain == excluded or domain.endswith("." + excluded):
                return True

        # Exclude file extensions that are unlikely to be profile pages
        excluded_extensions = {
            ".pdf",
            ".doc",
            ".docx",
            ".ppt",
            ".pptx",
            ".xls",
            ".xlsx",
            ".jpg",
            ".jpeg",
            ".png",
            ".gif",
            ".svg",
            ".mp4",
            ".mp3",
            ".zip",
            ".rar",
            ".tar",
            ".gz",
            ".xml",
            ".json",
            ".css",
            ".js",
            ".rss",
            ".atom",
            ".ics",
            ".vcf",
        }

        for ext in excluded_extensions:
            if path.endswith(ext):
                return True

        # Exclude common non-profile paths
        excluded_path_patterns = [
            "/contact",
            "/about",
            "/news",
            "/events",
            "/publications",
            "/resources",
            "/downloads",
            "/media",
            "/press",
            "/careers",
            "/admin",
            "/login",
            "/register",
            "/search",
            "/sitemap",
            "/privacy",
            "/terms",
            "/legal",
            "/cookie",
            "/accessibility",
        ]

        for pattern in excluded_path_patterns:
            if pattern in path:
                return True

        # Exclude javascript, mailto, tel, and other non-http protocols
        if not parsed.scheme.startswith("http"):
            return True

        return False

    except Exception as e:
        logger.debug(f"Error checking URL exclusion for {url}: {e}")
        return True  # Exclude on error to be safe


def _extract_link_context(a_tag, context_length: int = 100) -> str:
    """
    Extract surrounding text context around a link.

    Args:
        a_tag: BeautifulSoup anchor tag
        context_length: Number of characters to extract before/after

    Returns:
        Context string with link text highlighted
    """
    try:
        # Get all text from the parent element or document
        parent = a_tag.parent
        if parent:
            full_text = parent.get_text(separator=" ", strip=True)
        else:
            full_text = a_tag.get_text(separator=" ", strip=True)

        link_text = a_tag.get_text(strip=True)

        # Find the position of the link text in the full text
        link_pos = full_text.find(link_text)
        if link_pos == -1:
            return full_text[: context_length * 2]  # Fallback if link text not found

        # Extract context around the link
        start = max(0, link_pos - context_length)
        end = min(len(full_text), link_pos + len(link_text) + context_length)

        context = full_text[start:end].strip()

        # Clean up the context
        context = re.sub(r"\s+", " ", context)  # Normalize whitespace

        return context

    except Exception as e:
        logger.debug(f"Error extracting link context: {e}")
        return ""


def _rank_and_filter_links(links: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """
    Rank and filter links based on likelihood of being academic profiles.

    Args:
        links: List of link dictionaries

    Returns:
        Filtered and ranked list of links
    """
    try:
        scored_links = []

        for link in links:
            score = _calculate_link_score(link)
            if score > 0:  # Only include links with positive scores
                scored_links.append((score, link))

        # Sort by score (descending) and return the link dictionaries
        scored_links.sort(key=lambda x: x[0], reverse=True)
        return [link for score, link in scored_links]

    except Exception as e:
        logger.debug(f"Error ranking links: {e}")
        return links  # Return original list on error


def _calculate_link_score(link: Dict[str, str]) -> float:
    """
    Calculate a relevance score for a potential academic profile link.

    Args:
        link: Dictionary with url, text, and context keys

    Returns:
        Score between 0 and 1 (higher is more relevant)
    """
    try:
        score = 0.0
        url = link["url"].lower()
        text = link["text"].lower()
        context = link["context"].lower()

        # Positive indicators in URL
        if any(
            term in url
            for term in [
                "faculty",
                "staff",
                "people",
                "member",
                "researcher",
                "professor",
                "lab",
                "group",
            ]
        ):
            score += 0.3

        # Positive indicators in link text
        if any(
            term in text
            for term in [
                "faculty",
                "staff",
                "people",
                "member",
                "researcher",
                "professor",
                "dr.",
                "prof.",
            ]
        ):
            score += 0.3

        # Positive indicators in context
        if any(
            term in context
            for term in [
                "faculty",
                "staff",
                "people",
                "member",
                "researcher",
                "professor",
                "lab",
                "group",
                "department",
            ]
        ):
            score += 0.2

        # Bonus for academic domains
        parsed = urlparse(url)
        domain = parsed.netloc
        if (
            domain.endswith(".edu")
            or domain.endswith(".ac.uk")
            or domain.endswith(".ac.jp")
        ):
            score += 0.2

        # Penalty for navigation-like text
        if any(
            term in text
            for term in ["home", "back", "next", "previous", "menu", "site", "page"]
        ):
            score -= 0.2

        # Penalty for very short or very long text
        if len(text) < 3 or len(text) > 100:
            score -= 0.1

        return max(0.0, score)  # Ensure non-negative score

    except Exception as e:
        logger.debug(f"Error calculating link score: {e}")
        return 0.0
