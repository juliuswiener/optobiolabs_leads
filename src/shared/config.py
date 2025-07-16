"""
Consolidated Configuration System for OptoBioLabs Leads Generation

This module provides a single source of truth for all configuration parameters,
loading from .env (sensitive data) and config.json (application settings).
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field, validator

# Load environment variables from .env file
load_dotenv()


class DatabaseConfig(BaseModel):
    """Database configuration schema"""

    name: str
    collections: Dict[str, str]


class ScrapersSharedConfig(BaseModel):
    """Shared scraper configuration"""

    user_agent: str
    requests_timeout_seconds: int
    playwright_timeout_milliseconds: int
    retry_max_attempts: int
    retry_wait_initial_seconds: int
    retry_wait_max_seconds: int
    html_tags_to_strip_entirely: List[str]
    playwright_error_log_dir: str


class PubmedConfig(BaseModel):
    """PubMed scraper configuration"""

    email: str
    query: str
    max_results: int
    max_age_months: int


class ArxivConfig(BaseModel):
    """ArXiv scraper configuration"""

    query: str
    max_articles: int
    sort_by: str
    sort_order: str


class AuthorPublicationsConfig(BaseModel):
    """Author publications scraper configuration"""

    max_articles_per_source: int


class ScrapersConfig(BaseModel):
    """All scraper configurations"""

    shared: ScrapersSharedConfig
    pubmed: PubmedConfig
    arxiv: ArxivConfig
    author_publications: AuthorPublicationsConfig


class ApiConfig(BaseModel):
    """API server configuration"""

    host: str
    port: int
    debug_mode: bool


class LlmConfig(BaseModel):
    """LLM service configuration"""

    gemini_model_name: str
    gemini_api_call_delay_seconds: float


class FeatureFlagsConfig(BaseModel):
    """Feature flags configuration"""

    profile_discovery_enabled: bool
    connection_detection_enabled: bool
    organization_linking_enabled: bool
    relationship_detection_enabled: bool
    organization_extraction_enabled: bool
    proxycurl_enable_person_enrichment: bool
    proxycurl_enable_company_enrichment: bool


class ProxycurlConfig(BaseModel):
    """ProxyCurl service configuration"""

    rate_limit_requests_per_minute: int
    timeout_seconds: int


class ProfileDiscoveryConfig(BaseModel):
    """Profile discovery service configuration"""

    min_confidence: float
    max_links_per_page: int


class ConnectionDetectionConfig(BaseModel):
    """Connection detection service configuration"""

    min_connection_confidence: float
    max_connections_per_person: int


class OrganizationLinkingConfig(BaseModel):
    """Organization linking service configuration"""

    min_organization_match_confidence: float
    max_organizations_per_person: int


class ServicesConfig(BaseModel):
    """All service configurations"""

    proxycurl: ProxycurlConfig
    profile_discovery: ProfileDiscoveryConfig
    connection_detection: ConnectionDetectionConfig
    organization_linking: OrganizationLinkingConfig


class ResearcherStatusConfig(BaseModel):
    """Researcher pipeline status configuration"""

    pending_discovery: str
    discovery_completed: str
    discovery_lab_url_found: str
    discovery_no_search_results: str
    discovery_no_lab_url_confirmed: str
    discovery_failed_no_name: str
    discovery_error: str


class CandidateStatusConfig(BaseModel):
    """Candidate pipeline status configuration"""

    pending_extraction: str
    extraction_successful: str
    extraction_llm_no_personnel: str
    extraction_skipped_no_emails: str
    extraction_failed_fetch_all: str
    extraction_failed_no_html: str
    extraction_failed_empty_markdown: str
    extraction_failed_llm: str
    extraction_failed_missing_url: str
    extraction_error: str
    profile_links_found: str
    no_profile_links_found: str


class PipelineStatusesConfig(BaseModel):
    """Pipeline status configurations"""

    researcher: ResearcherStatusConfig
    candidate: CandidateStatusConfig


class DataCompletenessWeights(BaseModel):
    """Data completeness scoring weights"""

    email: int
    job_title: int
    linkedin_profile: int
    phone: int
    address: int
    publications: int
    research_areas: int


class ScoringConfig(BaseModel):
    """Scoring system configuration"""

    data_completeness_weights: DataCompletenessWeights
    fit_score_questions: List[str]


class AppConfig(BaseModel):
    """Complete application configuration schema"""

    database: DatabaseConfig
    scrapers: ScrapersConfig
    api: ApiConfig
    llm: LlmConfig
    feature_flags: FeatureFlagsConfig
    services: ServicesConfig
    pipeline_statuses: PipelineStatusesConfig
    connection_types: Dict[str, str]
    organization_types: Dict[str, str]
    scoring: ScoringConfig


class EnvironmentConfig(BaseModel):
    """Environment variables configuration (sensitive data)"""

    mongo_uri: str
    google_api_key: Optional[str] = None
    google_cse_id: Optional[str] = None
    gemini_api_key: Optional[str] = None
    pubmed_api_key: Optional[str] = None
    exa_api_key: Optional[str] = None
    proxycurl_api_key: Optional[str] = None
    flask_secret_key: Optional[str] = None
    jwt_secret_key: Optional[str] = None


class ConsolidatedConfig:
    """
    Central configuration manager that loads and validates all configuration.
    Provides a single source of truth for all application settings.
    """

    def __init__(self, config_file_path: str = "config.json"):
        self.config_file_path = config_file_path
        self._app_config: Optional[AppConfig] = None
        self._env_config: Optional[EnvironmentConfig] = None
        self._load_configuration()

    def _load_environment_config(self) -> EnvironmentConfig:
        """Load and validate environment configuration from .env"""
        env_data = {
            "mongo_uri": os.getenv("MONGO_URI", "mongodb://localhost:27017/"),
            "google_api_key": os.getenv("GOOGLE_API_KEY"),
            "google_cse_id": os.getenv("GOOGLE_CSE_ID"),
            "gemini_api_key": os.getenv("GEMINI_API_KEY"),
            "pubmed_api_key": os.getenv("PUBMED_API_KEY"),
            "exa_api_key": os.getenv("EXA_API_KEY"),
            "proxycurl_api_key": os.getenv("PROXYCURL_API_KEY"),
            "flask_secret_key": os.getenv("FLASK_SECRET_KEY"),
            "jwt_secret_key": os.getenv("JWT_SECRET_KEY"),
        }

        try:
            return EnvironmentConfig(**env_data)
        except Exception as e:
            print(
                f"Error: Failed to validate environment configuration: {e}",
                file=sys.stderr,
            )
            sys.exit(1)

    def _load_app_config(self) -> AppConfig:
        """Load and validate application configuration from config.json"""
        config_path = Path(self.config_file_path)

        if not config_path.exists():
            print(
                f"Error: Configuration file not found at {config_path}", file=sys.stderr
            )
            sys.exit(1)

        try:
            with open(config_path, "r") as f:
                config_data = json.load(f)
            return AppConfig(**config_data)
        except json.JSONDecodeError as e:
            print(
                f"Error: Invalid JSON in configuration file {config_path}: {e}",
                file=sys.stderr,
            )
            sys.exit(1)
        except Exception as e:
            print(
                f"Error: Failed to validate application configuration: {e}",
                file=sys.stderr,
            )
            sys.exit(1)

    def _load_configuration(self):
        """Load both environment and application configurations"""
        self._env_config = self._load_environment_config()
        self._app_config = self._load_app_config()
        print("✅ Configuration loaded and validated successfully")

    @property
    def env(self) -> EnvironmentConfig:
        """Access environment configuration"""
        if self._env_config is None:
            raise RuntimeError("Environment configuration not loaded")
        return self._env_config

    @property
    def app(self) -> AppConfig:
        """Access application configuration"""
        if self._app_config is None:
            raise RuntimeError("Application configuration not loaded")
        return self._app_config


# Initialize the global configuration instance
try:
    config = ConsolidatedConfig()
except Exception as e:
    print(f"Fatal: Failed to initialize configuration: {e}", file=sys.stderr)
    sys.exit(1)

# =============================================================================
# CLEAN API FOR ACCESSING CONFIGURATION
# =============================================================================
# Use these functions and the config instance to access configuration in a clean way


def get_database_config() -> DatabaseConfig:
    """Get database configuration"""
    return config.app.database


def get_scrapers_config() -> ScrapersConfig:
    """Get scrapers configuration"""
    return config.app.scrapers


def get_api_config() -> ApiConfig:
    """Get API configuration"""
    return config.app.api


def get_feature_flags() -> FeatureFlagsConfig:
    """Get feature flags configuration"""
    return config.app.feature_flags


def get_services_config() -> ServicesConfig:
    """Get services configuration"""
    return config.app.services


def get_environment_config() -> EnvironmentConfig:
    """Get environment configuration (sensitive data)"""
    return config.env


def load_scoring_config():
    """Get scoring configuration (backward compatibility function)"""
    return {
        "data_completeness_weights": config.app.scoring.data_completeness_weights.dict(),
        "fit_score_questions": config.app.scoring.fit_score_questions,
    }


def reload_configuration():
    """Reload configuration from files (useful for testing)"""
    global config
    config = ConsolidatedConfig()


# =============================================================================
# BACKWARD COMPATIBILITY CONSTANTS
# =============================================================================
# These constants provide backward compatibility for tests and legacy code

# Scoring configuration constant for backward compatibility
SCORING_CONFIG = {
    "data_completeness_weights": config.app.scoring.data_completeness_weights.dict(),
    "fit_score_questions": config.app.scoring.fit_score_questions,
}

# Feature flags as direct attributes
CONNECTION_DETECTION_ENABLED = config.app.feature_flags.connection_detection_enabled
ORGANIZATION_LINKING_ENABLED = config.app.feature_flags.organization_linking_enabled
PROXYCURL_ENABLE_PERSON_ENRICHMENT = (
    config.app.feature_flags.proxycurl_enable_person_enrichment
)
PROXYCURL_ENABLE_COMPANY_ENRICHMENT = (
    config.app.feature_flags.proxycurl_enable_company_enrichment
)

# Connection and organization types for backward compatibility
CONNECTION_TYPES = config.app.connection_types
ORGANIZATION_TYPES = config.app.organization_types

# Environment variables as direct attributes
GOOGLE_API_KEY = config.env.google_api_key
PROXYCURL_API_KEY = config.env.proxycurl_api_key
GEMINI_MODEL_NAME = config.app.llm.gemini_model_name

# Collection names for backward compatibility
MONGO_CANDIDATES_COLLECTION = config.app.database.collections["candidate_urls"]
MONGO_ARTICLES_COLLECTION = config.app.database.collections["articles"]
MONGO_AUTHORS_COLLECTION = config.app.database.collections["authors"]

# Status constants for backward compatibility
STATUS_CANDIDATE_PENDING_EXTRACTION = (
    config.app.pipeline_statuses.candidate.pending_extraction
)

# Service configuration constants for backward compatibility
MIN_CONNECTION_CONFIDENCE = (
    config.app.services.connection_detection.min_connection_confidence
)
MIN_ORGANIZATION_MATCH_CONFIDENCE = (
    config.app.services.organization_linking.min_organization_match_confidence
)
PROXYCURL_RATE_LIMIT_REQUESTS_PER_MINUTE = (
    config.app.services.proxycurl.rate_limit_requests_per_minute
)
PROXYCURL_TIMEOUT_SECONDS = config.app.services.proxycurl.timeout_seconds

# Diagnostic logging for test validation
print(f"DEBUG: CONNECTION_TYPES loaded: {len(CONNECTION_TYPES)} types")
print(f"DEBUG: ORGANIZATION_TYPES loaded: {len(ORGANIZATION_TYPES)} types")
print(f"DEBUG: GOOGLE_API_KEY present: {GOOGLE_API_KEY is not None}")
