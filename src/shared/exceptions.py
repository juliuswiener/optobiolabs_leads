"""
Custom exception classes for the Optoleads project.

This module defines custom exception classes that provide more specific
error handling and context for different types of failures in the system.
"""

from typing import Optional


class ScraperError(Exception):
    """Base exception class for scraper-related errors."""

    def __init__(self, message: str, scraper_name: Optional[str] = None):
        super().__init__(message)
        self.scraper_name = scraper_name


class ScraperConfigError(ScraperError):
    """Raised when there's an issue with scraper configuration."""

    def __init__(self, message: str, scraper_name: Optional[str] = None):
        super().__init__(message, scraper_name)


class ScraperAPIError(ScraperError):
    """Raised when there's an issue with API calls."""

    def __init__(self, message: str, scraper_name: Optional[str] = None):
        super().__init__(message, scraper_name)


class ScraperDatabaseError(ScraperError):
    """Raised when there's an issue with database operations."""

    def __init__(self, message: str, scraper_name: Optional[str] = None):
        super().__init__(message, scraper_name)


class ScraperTimeoutError(ScraperError):
    """Raised when a scraper operation times out."""

    def __init__(self, message: str, scraper_name: Optional[str] = None):
        super().__init__(message, scraper_name)
