"""
Domain blocklist manager for filtering out non-research websites.

Maintains a growing list of domains that can never contain research lab websites,
stored both in a file and MongoDB for persistence and growth over time.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# Initial hardcoded blocklist - domains that can NEVER host research content
INITIAL_BLOCKLIST = {
    # E-commerce
    "amazon.com": "e-commerce",
    "walmart.com": "e-commerce",
    "ebay.com": "e-commerce",
    "alibaba.com": "e-commerce",
    "aliexpress.com": "e-commerce",
    "etsy.com": "e-commerce",
    "shopify.com": "e-commerce",
    "target.com": "e-commerce",
    "bestbuy.com": "e-commerce",

    # Social Media
    "facebook.com": "social-media",
    "twitter.com": "social-media",
    "x.com": "social-media",
    "instagram.com": "social-media",
    "tiktok.com": "social-media",
    "snapchat.com": "social-media",
    "pinterest.com": "social-media",
    "tumblr.com": "social-media",

    # News/Media
    "cnn.com": "news-media",
    "bbc.com": "news-media",
    "nytimes.com": "news-media",
    "huffpost.com": "news-media",
    "buzzfeed.com": "lifestyle",
    "theguardian.com": "news-media",

    # Travel/Tourism
    "tripadvisor.com": "travel",
    "booking.com": "travel",
    "expedia.com": "travel",
    "airbnb.com": "travel",
    "hotels.com": "travel",

    # Entertainment/Streaming
    "netflix.com": "entertainment",
    "spotify.com": "entertainment",
    "hulu.com": "entertainment",
    "twitch.tv": "entertainment",
    "youtube.com": "entertainment",

    # Job Boards
    "indeed.com": "job-board",
    "glassdoor.com": "job-board",
    "monster.com": "job-board",
    "ziprecruiter.com": "job-board",

    # Q&A / Forums (general)
    "zhihu.com": "forum",
    "quora.com": "forum",
    "baidu.com": "search-engine",

    # Lifestyle/Recipe
    "allrecipes.com": "lifestyle",
    "food.com": "lifestyle",
    "wikihow.com": "how-to",

    # Generic business
    "yelp.com": "business-directory",
    "yellowpages.com": "business-directory",
    "crunchbase.com": "business-directory",
}


class DomainBlocklist:
    """Manages a growing blocklist of non-research domains."""

    def __init__(self, blocklist_file: Path = None, use_mongodb: bool = True):
        """Initialize the domain blocklist.

        Args:
            blocklist_file: Path to JSON file for storing blocklist
            use_mongodb: Whether to also store in MongoDB
        """
        if blocklist_file is None:
            blocklist_file = Path("data/domain_blocklist.json")

        self.blocklist_file = blocklist_file
        self.use_mongodb = use_mongodb
        self.domains: Dict[str, str] = {}  # domain -> category

        # Load existing blocklist
        self._load()

    def _load(self):
        """Load blocklist from file and MongoDB."""
        # Start with hardcoded list
        self.domains = INITIAL_BLOCKLIST.copy()

        # Load from file if exists
        if self.blocklist_file.exists():
            try:
                with open(self.blocklist_file, 'r') as f:
                    file_domains = json.load(f)
                self.domains.update(file_domains)
                logger.info(f"Loaded {len(file_domains)} domains from {self.blocklist_file}")
            except Exception as e:
                logger.warning(f"Failed to load blocklist from file: {e}")

        # Load from MongoDB if enabled
        if self.use_mongodb:
            try:
                from shared.mongo_handler import get_collection
                collection = get_collection("domain_blocklist")
                mongo_domains = {
                    doc["domain"]: doc["category"]
                    for doc in collection.find({}, {"domain": 1, "category": 1})
                }
                self.domains.update(mongo_domains)
                logger.info(f"Loaded {len(mongo_domains)} domains from MongoDB")
            except Exception as e:
                logger.warning(f"Failed to load blocklist from MongoDB: {e}")

        logger.info(f"Total blocked domains: {len(self.domains)}")

    def _save(self):
        """Save blocklist to file and MongoDB."""
        # Save to file
        try:
            self.blocklist_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.blocklist_file, 'w') as f:
                json.dump(self.domains, f, indent=2, sort_keys=True)
            logger.debug(f"Saved {len(self.domains)} domains to {self.blocklist_file}")
        except Exception as e:
            logger.error(f"Failed to save blocklist to file: {e}")

        # Save to MongoDB if enabled
        if self.use_mongodb:
            try:
                from shared.mongo_handler import get_collection
                collection = get_collection("domain_blocklist")

                # Upsert all domains
                for domain, category in self.domains.items():
                    collection.update_one(
                        {"domain": domain},
                        {"$set": {"category": category, "source": "system"}},
                        upsert=True
                    )
                logger.debug(f"Saved {len(self.domains)} domains to MongoDB")
            except Exception as e:
                logger.error(f"Failed to save blocklist to MongoDB: {e}")

    def is_blocked(self, url: str) -> bool:
        """Check if a URL's domain is blocked.

        Args:
            url: URL to check

        Returns:
            True if domain is blocked
        """
        domain = self._extract_domain(url)
        return domain in self.domains

    def get_category(self, url: str) -> str:
        """Get the category of a blocked domain.

        Args:
            url: URL to check

        Returns:
            Category string, or None if not blocked
        """
        domain = self._extract_domain(url)
        return self.domains.get(domain)

    def add_domain(self, url: str, category: str):
        """Add a domain to the blocklist.

        Args:
            url: URL or domain to add
            category: Category (e.g., 'e-commerce', 'social-media')
        """
        domain = self._extract_domain(url)

        if domain and domain not in self.domains:
            self.domains[domain] = category
            self._save()
            logger.info(f"Added domain to blocklist: {domain} ({category})")

    def filter_urls(self, urls: List[str]) -> List[str]:
        """Filter out blocked URLs from a list.

        Args:
            urls: List of URLs to filter

        Returns:
            List of URLs that are not blocked
        """
        filtered = []
        blocked_count = 0

        for url in urls:
            if self.is_blocked(url):
                domain = self._extract_domain(url)
                category = self.domains.get(domain, "unknown")
                logger.debug(f"Blocked URL: {url} (domain: {domain}, category: {category})")
                blocked_count += 1
            else:
                filtered.append(url)

        if blocked_count > 0:
            logger.info(f"Filtered out {blocked_count}/{len(urls)} blocked URLs")

        return filtered

    def _extract_domain(self, url: str) -> str:
        """Extract the base domain from a URL.

        Args:
            url: URL to parse

        Returns:
            Base domain (e.g., 'example.com')
        """
        try:
            parsed = urlparse(url if url.startswith('http') else f'http://{url}')
            domain = parsed.netloc or parsed.path

            # Remove www. prefix
            if domain.startswith('www.'):
                domain = domain[4:]

            # Remove port if present
            if ':' in domain:
                domain = domain.split(':')[0]

            return domain.lower()
        except Exception as e:
            logger.warning(f"Failed to extract domain from '{url}': {e}")
            return ""

    def get_stats(self) -> Dict[str, int]:
        """Get statistics about the blocklist.

        Returns:
            Dictionary with category counts
        """
        stats = {}
        for category in self.domains.values():
            stats[category] = stats.get(category, 0) + 1
        return stats


# Global instance
_blocklist: DomainBlocklist = None


def get_blocklist() -> DomainBlocklist:
    """Get the global domain blocklist instance."""
    global _blocklist
    if _blocklist is None:
        _blocklist = DomainBlocklist()
    return _blocklist
