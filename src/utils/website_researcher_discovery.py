"""
Website researcher discovery utility.

This module provides functionality to crawl university websites and discover
researcher profiles, faculty directories, and lab pages.
"""

import logging
import re
import time
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from utils.web_utils import (
    extract_academic_profile_links,
    fetch_page_content_requests,
    fetch_page_content_playwright,
)
from infrastructure.database.mongodb_client import get_db

logger = logging.getLogger(__name__)


def discover_researchers_from_website(
    base_url: str,
    max_depth: int = 2,
    max_results: int = 100,
    include_patterns: Optional[List[str]] = None,
    exclude_patterns: Optional[List[str]] = None,
    parallel: bool = True,
    max_workers: int = 3,
    crawl_delay: float = 1.0,
) -> Dict[str, Any]:
    """
    Discover researchers by crawling university websites.

    Args:
        base_url: Base URL to start crawling from
        max_depth: Maximum crawl depth
        max_results: Maximum number of researcher candidates to find
        include_patterns: URL patterns to include
        exclude_patterns: URL patterns to exclude
        parallel: Enable parallel processing
        max_workers: Maximum concurrent workers
        crawl_delay: Delay between requests

    Returns:
        Dictionary with discovery results
    """
    start_time = time.time()

    try:
        # Check robots.txt
        if not _check_robots_txt(base_url):
            logger.warning(f"Robots.txt disallows crawling for {base_url}")

        # Initialize crawler state
        crawler = WebsiteCrawler(
            base_url=base_url,
            max_depth=max_depth,
            max_results=max_results,
            include_patterns=include_patterns or [],
            exclude_patterns=exclude_patterns or [],
            crawl_delay=crawl_delay,
        )

        # Perform crawling
        researcher_candidates = crawler.crawl()

        # Store results in database
        stored_count = _store_researcher_candidates(researcher_candidates)

        duration_ms = int((time.time() - start_time) * 1000)

        result = {
            "pages_crawled": crawler.pages_crawled,
            "researchers_found": len(researcher_candidates),
            "stored": stored_count,
            "failed": len(researcher_candidates) - stored_count,
            "duration_ms": duration_ms,
        }

        logger.info(f"Website researcher discovery completed: {result}")
        return result

    except Exception as e:
        logger.error(f"Error in website researcher discovery: {e}")
        raise


class WebsiteCrawler:
    """Website crawler for discovering researcher profiles."""

    def __init__(
        self,
        base_url: str,
        max_depth: int = 2,
        max_results: int = 100,
        include_patterns: List[str] = None,
        exclude_patterns: List[str] = None,
        crawl_delay: float = 1.0,
    ):
        self.base_url = base_url
        self.max_depth = max_depth
        self.max_results = max_results
        self.include_patterns = include_patterns or []
        self.exclude_patterns = exclude_patterns or []
        self.crawl_delay = crawl_delay

        self.visited_urls: Set[str] = set()
        self.researcher_candidates: List[Dict[str, Any]] = []
        self.pages_crawled = 0

        # Parse base domain for filtering
        self.base_domain = urlparse(base_url).netloc

    def crawl(self) -> List[Dict[str, Any]]:
        """Perform the crawling operation."""
        urls_to_visit = [(self.base_url, 0)]  # (url, depth)

        while urls_to_visit and len(self.researcher_candidates) < self.max_results:
            current_url, depth = urls_to_visit.pop(0)

            if depth > self.max_depth:
                continue

            if current_url in self.visited_urls:
                continue

            try:
                # Crawl the current page
                new_urls, candidates = self._crawl_page(current_url, depth)

                # Add new researcher candidates
                self.researcher_candidates.extend(candidates)

                # Add new URLs to visit (if within depth limit)
                if depth < self.max_depth:
                    for new_url in new_urls:
                        if new_url not in self.visited_urls:
                            urls_to_visit.append((new_url, depth + 1))

                # Respect crawl delay
                time.sleep(self.crawl_delay)

            except Exception as e:
                logger.error(f"Error crawling {current_url}: {e}")
                continue

        return self.researcher_candidates[: self.max_results]

    def _crawl_page(
        self, url: str, depth: int
    ) -> tuple[List[str], List[Dict[str, Any]]]:
        """Crawl a single page and extract links and researcher candidates."""
        self.visited_urls.add(url)
        self.pages_crawled += 1

        logger.debug(f"Crawling page (depth {depth}): {url}")

        # Fetch page content
        html_content = None
        try:
            html_content = fetch_page_content_requests(url)
        except Exception:
            try:
                html_content = fetch_page_content_playwright(url)
            except Exception as e:
                logger.error(f"Failed to fetch {url}: {e}")
                return [], []

        if not html_content:
            return [], []

        # Extract links for further crawling
        new_urls = self._extract_crawlable_links(html_content, url)

        # Extract researcher candidates
        candidates = self._extract_researcher_candidates(html_content, url)

        return new_urls, candidates

    def _extract_crawlable_links(self, html_content: str, base_url: str) -> List[str]:
        """Extract links suitable for further crawling."""
        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(html_content, "html.parser")
            links = []

            for a_tag in soup.find_all("a", href=True):
                href = a_tag["href"]

                # Convert relative URLs to absolute
                absolute_url = urljoin(base_url, href)
                parsed_url = urlparse(absolute_url)

                # Only crawl URLs from the same domain
                if parsed_url.netloc != self.base_domain:
                    continue

                # Apply include/exclude patterns
                if not self._should_crawl_url(absolute_url):
                    continue

                # Look for promising directory patterns
                if self._is_promising_directory(absolute_url):
                    links.append(absolute_url)

            return list(set(links))  # Remove duplicates

        except Exception as e:
            logger.error(f"Error extracting crawlable links: {e}")
            return []

    def _extract_researcher_candidates(
        self, html_content: str, url: str
    ) -> List[Dict[str, Any]]:
        """Extract researcher candidates from a page."""
        candidates = []

        try:
            # Extract academic profile links
            profile_links = extract_academic_profile_links(html_content, url)

            for link_info in profile_links:
                candidate = {
                    "name": self._extract_name_from_link(link_info),
                    "url": link_info["url"],
                    "source_page": url,
                    "link_text": link_info["text"],
                    "context": link_info["context"],
                    "discovery_method": "website_crawl",
                    "discovery_date": time.time(),
                    "status": "pending",
                }
                candidates.append(candidate)

            return candidates

        except Exception as e:
            logger.error(f"Error extracting researcher candidates: {e}")
            return []

    def _should_crawl_url(self, url: str) -> bool:
        """Check if URL should be crawled based on patterns."""
        # Apply exclude patterns
        for pattern in self.exclude_patterns:
            if re.search(pattern, url, re.IGNORECASE):
                return False

        # Apply include patterns (if any)
        if self.include_patterns:
            for pattern in self.include_patterns:
                if re.search(pattern, url, re.IGNORECASE):
                    return True
            return False  # No include pattern matched

        return True

    def _is_promising_directory(self, url: str) -> bool:
        """Check if URL points to a promising directory for researchers."""
        promising_patterns = [
            r"/faculty",
            r"/staff",
            r"/people",
            r"/members",
            r"/researchers",
            r"/professors",
            r"/labs?",
            r"/groups?",
            r"/departments?",
            r"/directory",
        ]

        for pattern in promising_patterns:
            if re.search(pattern, url, re.IGNORECASE):
                return True

        return False

    def _extract_name_from_link(self, link_info: Dict[str, str]) -> str:
        """Extract a researcher name from link information."""
        text = link_info["text"]

        # Clean up the text
        text = re.sub(r"\s+", " ", text).strip()

        # Look for name patterns
        name_patterns = [
            r"Dr\.?\s+([A-Z][a-z]+\s+[A-Z][a-z]+)",
            r"Prof\.?\s+([A-Z][a-z]+\s+[A-Z][a-z]+)",
            r"([A-Z][a-z]+\s+[A-Z][a-z]+)",
        ]

        for pattern in name_patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)

        # Fallback to the original text if no pattern matches
        return text[:100]  # Limit length


def _check_robots_txt(base_url: str) -> bool:
    """Check if crawling is allowed by robots.txt."""
    try:
        parsed_url = urlparse(base_url)
        robots_url = f"{parsed_url.scheme}://{parsed_url.netloc}/robots.txt"

        rp = RobotFileParser()
        rp.set_url(robots_url)
        rp.read()

        return rp.can_fetch("*", base_url)

    except Exception as e:
        logger.warning(f"Could not check robots.txt for {base_url}: {e}")
        return True  # Allow crawling if robots.txt check fails


def _store_researcher_candidates(candidates: List[Dict[str, Any]]) -> int:
    """Store researcher candidates in the database."""
    if not candidates:
        return 0

    try:
        db = get_db()
        collection = db.get_collection("researcher_candidates")

        stored_count = 0
        for candidate in candidates:
            try:
                # Check if candidate already exists
                existing = collection.find_one(
                    {"url": candidate["url"], "name": candidate["name"]}
                )

                if not existing:
                    collection.insert_one(candidate)
                    stored_count += 1
                else:
                    logger.debug(f"Candidate already exists: {candidate['name']}")

            except Exception as e:
                logger.error(
                    f"Error storing candidate {candidate.get('name', 'unknown')}: {e}"
                )

        logger.info(f"Stored {stored_count} new researcher candidates")
        return stored_count

    except Exception as e:
        logger.error(f"Error storing researcher candidates: {e}")
        return 0


if __name__ == "__main__":
    # Test the website discovery
    result = discover_researchers_from_website(
        base_url="https://www.example-university.edu",
        max_depth=2,
        max_results=10,
        crawl_delay=1.0,
    )
    print(f"Website discovery result: {result}")
