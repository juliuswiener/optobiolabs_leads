"""
Scraper package for data collection from academic databases.

This package contains various scraper implementations for collecting research
articles from different academic databases like arXiv, PubMed, Europe PMC, etc.
"""

from .scraper_base import ScraperBase, ScraperError, ScraperConfigError, ScraperAPIError
from .arxiv_scraper import ArxivScraper
from .pubmed_scraper import PubMedScraper
from .europe_pmc_scraper import EuropePMCScraper
from .author_publications_scraper import AuthorPublicationsScraper
from .simple_parallel_scraper import SimpleParallelScraper

# from .async_scraper import AsyncArxivScraper, AsyncScraperBase  # Commented out for now
from .memory_efficient_scraper import MemoryEfficientArxivScraper

# Export all scrapers for easy import
__all__ = [
    "ScraperBase",
    "ScraperError",
    "ScraperConfigError",
    "ScraperAPIError",
    "ArxivScraper",
    "PubMedScraper",
    "EuropePMCScraper",
    "AuthorPublicationsScraper",
    "SimpleParallelScraper",
    # 'AsyncArxivScraper',
    # 'AsyncScraperBase',
    "MemoryEfficientArxivScraper",
]
