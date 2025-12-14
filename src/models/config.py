"""
Configuration models for OptoLeads.

Pydantic models for configuration sections (scrapers, LLM, etc).
"""

from typing import List, Dict
from pydantic import BaseModel, Field


class ScraperSharedConfig(BaseModel):
    """Shared configuration for all scrapers."""

    user_agent: str = "ResearcherPipelineBot/1.0 (+http://goodbot.de/botinfo)"
    requests_timeout_seconds: int = 15
    playwright_timeout_milliseconds: int = 30000
    retry_max_attempts: int = 3
    retry_wait_initial_seconds: int = 2
    retry_wait_max_seconds: int = 10


class PubMedScraperConfig(BaseModel):
    """PubMed scraper configuration."""

    email: str
    query: str
    max_results: int = 100
    max_age_months: int = 24


class ArxivScraperConfig(BaseModel):
    """ArXiv scraper configuration."""

    query: str
    max_articles: int = 100
    sort_by: str = "SubmittedDate"
    sort_order: str = "DESCENDING"


class EuropePMCScraperConfig(BaseModel):
    """EuropePMC scraper configuration."""

    query: str
    max_results: int = 100
    max_age_months: int = 12
    result_type: str = "core"


class ScrapersConfig(BaseModel):
    """Configuration for all scrapers."""

    shared: ScraperSharedConfig
    pubmed: PubMedScraperConfig
    arxiv: ArxivScraperConfig
    europe_pmc: EuropePMCScraperConfig


class ProcessModelsConfig(BaseModel):
    """LLM models for specific processes."""

    article_evaluation: str = "gemini-1.5-pro-latest"
    personnel_extraction: str = "qwen/qwen3-30b-a3b"
    fit_scoring: str = "meta-llama/llama-3.3-70b-instruct"
    lab_discovery: str = "mistralai/ministral-14b-2512"


class LLMConfig(BaseModel):
    """LLM provider configuration."""

    # Default provider
    default_provider: str = Field(
        default="gemini", description="Default LLM provider (gemini, openrouter, lm_studio)"
    )

    # Gemini
    gemini_model_name: str = "gemini-1.5-flash-latest"
    gemini_api_call_delay_seconds: float = 2.5

    # OpenRouter
    openrouter_api_base: str = "https://openrouter.ai/api/v1"
    openrouter_model_name: str = "qwen/qwen3-30b-a3b"
    openrouter_preferred_free_models: List[str] = Field(
        default_factory=lambda: [
            "qwen/qwen3-235b-a22b:free",
            "google/gemma-3-27b-it:free",
            "openai/gpt-oss-120b:free",
            "z-ai/glm-4.5-air:free",
        ]
    )

    # LM Studio
    lm_studio_enabled: bool = False
    lm_studio_host: str = "http://localhost:1234"
    lm_studio_model_name: str = "mistralai/ministral-3-14b-reasoning"

    # Process-specific models
    process_models: ProcessModelsConfig = Field(default_factory=ProcessModelsConfig)

    # General settings
    api_call_delay_seconds: float = 0.05
    free_only_mode: bool = False


class DatabaseCollectionsConfig(BaseModel):
    """Database collection name mappings."""

    candidate_urls: str = "candidate_lab_urls"
    extracted_personnel: str = "leads"
    articles: str = "articles"
    authors: str = "leads"
    leads: str = "leads"
    organizations: str = "organizations"
    research_articles: str = "articles"
    processed_urls: str = "processed_urls"
    llm_usage: str = "llm_usage"


class DatabaseConfig(BaseModel):
    """Database configuration."""

    name: str = "optobiolabs_leads"
    collections: DatabaseCollectionsConfig = Field(
        default_factory=DatabaseCollectionsConfig
    )


class ScoringWeightsConfig(BaseModel):
    """Data completeness scoring weights."""

    email: int = 40
    job_title: int = 25
    linkedin_profile: int = 15
    phone: int = 5
    address: int = 5
    publications: int = 5
    research_areas: int = 5


class ScoringConfig(BaseModel):
    """Scoring configuration."""

    data_completeness_weights: ScoringWeightsConfig = Field(
        default_factory=ScoringWeightsConfig
    )
    fit_score_questions: List[str] = Field(
        default_factory=lambda: [
            "Does the researcher's work focus on optogenetics or related fields?",
            "Is the researcher affiliated with a top-tier university or research institute?",
            "Does the researcher have recent publications in the field?",
            "Is the researcher's research relevant to commercial applications?",
        ]
    )
    topic_synonyms: Dict[str, List[str]] = Field(
        default_factory=lambda: {
            "optogenetics": [
                "optogenetics",
                "optogenetic",
                "channelrhodopsin",
                "opsin",
                "opsins",
                "optical stimulation",
            ],
            "chemogenetics": [
                "chemogenetics",
                "DREADDs",
                "designer receptors",
                "clozapine n-oxide",
                "CNO",
            ],
        }
    )


class FeatureFlagsConfig(BaseModel):
    """Feature flags."""

    profile_discovery_enabled: bool = True
    connection_detection_enabled: bool = True
    organization_linking_enabled: bool = True
    relationship_detection_enabled: bool = True
    organization_extraction_enabled: bool = True


class AppConfig(BaseModel):
    """
    Complete application configuration.

    Loaded from config.json and environment variables.
    """

    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    scrapers: ScrapersConfig
    llm: LLMConfig = Field(default_factory=LLMConfig)
    scoring: ScoringConfig = Field(default_factory=ScoringConfig)
    feature_flags: FeatureFlagsConfig = Field(default_factory=FeatureFlagsConfig)

    class Config:
        extra = "allow"  # Allow additional fields from config.json
