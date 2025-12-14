"""
Web client for unified web fetching operations.

This module provides a single, well-designed interface for fetching web content
throughout the application, replacing the multiple web fetching implementations.
"""

import logging
from typing import Optional
from dataclasses import dataclass

import requests
from playwright.sync_api import sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from shared.config import config

logger = logging.getLogger(__name__)


@dataclass
class WebContent:
    """Data class representing web content."""

    url: str
    content: str
    status_code: int = 200
    headers: Optional[dict] = None


class WebClient:
    """
    Unified web client for fetching content from URLs.

    This client provides a consistent interface for web fetching operations
    with built-in retry logic, error handling, and support for both requests
    and Playwright backends.
    """

    def __init__(self):
        """Initialize the web client with configuration."""
        self.config = config.app.scrapers.shared

    def fetch(
        self, url: str, method: str = "auto", timeout: Optional[float] = None
    ) -> Optional[WebContent]:
        """
        Fetch web content from a URL using the specified method.

        Args:
            url: The URL to fetch content from
            method: Fetch method ("requests", "playwright", or "auto")
            timeout: Custom timeout in seconds (uses config default if None)

        Returns:
            WebContent object if successful, None if failed
        """
        logger.debug(f"Fetching web content: {url} (method: {method})")

        if timeout is None:
            timeout = self.config.requests_timeout_seconds

        # Try requests first (faster for simple content)
        if method in ("requests", "auto"):
            try:
                result = self._fetch_with_requests(url, timeout)
                if result:
                    return result
            except Exception as e:
                logger.debug(f"Requests fetch failed for {url}: {e}")
                if method == "requests":
                    return None

        # Fall back to Playwright if needed
        if method in ("playwright", "auto"):
            try:
                result = self._fetch_with_playwright(url, timeout)
                if result:
                    return result
            except Exception as e:
                logger.debug(f"Playwright fetch failed for {url}: {e}")

        logger.warning(f"All methods failed to fetch content from: {url}")
        return None

    def _fetch_with_requests(self, url: str, timeout: float) -> Optional[WebContent]:
        """Fetch content using the requests library with retries."""
        logger.debug(f"Fetching (requests): {url}")

        for attempt in Retrying(
            stop=stop_after_attempt(self.config.retry_max_attempts),
            wait=wait_exponential(
                multiplier=1,
                min=self.config.retry_wait_initial_seconds,
                max=self.config.retry_wait_max_seconds,
            ),
            retry=retry_if_exception_type(
                (
                    requests.exceptions.Timeout,
                    requests.exceptions.ConnectionError,
                    PlaywrightTimeoutError,
                )
            ),
            reraise=True,
        ):
            with attempt:
                response = requests.get(
                    url,
                    headers={"User-Agent": self.config.user_agent},
                    timeout=timeout,
                )
                response.raise_for_status()
                return WebContent(
                    url=url,
                    content=response.text,
                    status_code=response.status_code,
                    headers=dict(response.headers),
                )
        return None

    def _fetch_with_playwright(self, url: str, timeout: float) -> Optional[WebContent]:
        """
        Fetch content using Playwright.

        Note: This method handles its own cleanup of browser resources.
        """
        logger.debug(f"Fetching (Playwright): {url}")

        for attempt in Retrying(
            stop=stop_after_attempt(self.config.retry_max_attempts),
            wait=wait_exponential(
                multiplier=1,
                min=self.config.retry_wait_initial_seconds,
                max=self.config.retry_wait_max_seconds,
            ),
            retry=retry_if_exception_type((PlaywrightTimeoutError,)),
            reraise=True,
        ):
            with attempt:
                try:
                    with sync_playwright() as p:
                        browser = p.chromium.launch(headless=True)
                        context = browser.new_context(user_agent=self.config.user_agent)
                        page = context.new_page()
                        try:
                            page.goto(
                                url,
                                timeout=timeout
                                * 1000,  # Playwright expects milliseconds
                                wait_until="domcontentloaded",
                            )
                            content = page.content()

                            # Clean up resources
                            context.close()
                            browser.close()

                            return WebContent(url=url, content=content, status_code=200)
                        except Exception as e:
                            # Ensure cleanup on error
                            context.close()
                            browser.close()
                            raise e
                except Exception as e:
                    logger.error(f"Playwright error for URL {url}: {e}")
                    raise

    def extract_emails(self, content: str) -> list[str]:
        """
        Extract email addresses from web content.

        Args:
            content: HTML content to extract emails from

        Returns:
            List of email addresses found
        """
        # Simple email regex pattern
        import re

        email_pattern = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"
        emails = re.findall(email_pattern, content)
        return list(set(emails))  # Remove duplicates

    def extract_links(self, content: str) -> list[str]:
        """
        Extract all links from web content.

        Args:
            content: HTML content to extract links from

        Returns:
            List of URLs found
        """
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(content, "html.parser")
        links = []
        for link in soup.find_all("a", href=True):
            href = link["href"]
            if href and not href.startswith("#"):
                links.append(href)
        return links


# Global instance for easy access
web_client = WebClient()
