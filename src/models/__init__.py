"""Data models for OptoLeads."""

from .lead import Lead
from .nested import (
    CleanData,
    NameNormalization,
    AffiliationNormalization,
    ArticleReference,
    SearchMetadata,
    SearchSeed,
    DiscoveryDetails,
    ExtractedProfile,
    SocialMediaLink,
    ExtractionMetadata,
    ExtractionAttempt,
    SocialProfiles,
    LinkedInSelection,
    LinkedInCandidate,
    Demographics,
    FitScoreDetails,
    Seniority,
)

__all__ = [
    "Lead",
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
