"""Nested models for Lead schema."""

from .clean_data import CleanData, NameNormalization, AffiliationNormalization
from .article_reference import ArticleReference
from .search_metadata import SearchMetadata, SearchSeed
from .discovery_details import DiscoveryDetails
from .extracted_profile import ExtractedProfile, SocialMediaLink
from .extraction_metadata import ExtractionMetadata, ExtractionAttempt
from .social_profiles import SocialProfiles
from .linkedin_selection import LinkedInSelection, LinkedInCandidate
from .demographics import Demographics
from .fit_score_details import FitScoreDetails
from .seniority import Seniority

__all__ = [
    "CleanData",
    "NameNormalization",
    "AffiliationNormalization",
    "ArticleReference",
    "SearchMetadata",
    "SearchSeed",
    "DiscoveryDetails",
    "ExtractedProfile",
    "SocialMediaLink",
    "ExtractionMetadata",
    "ExtractionAttempt",
    "SocialProfiles",
    "LinkedInSelection",
    "LinkedInCandidate",
    "Demographics",
    "FitScoreDetails",
    "Seniority",
]
