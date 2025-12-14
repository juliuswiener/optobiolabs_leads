"""
Application Settings with Credential Validation.

Loads configuration from environment variables and validates that required
API keys and credentials are present based on feature usage.
"""

import os
import json
from typing import Optional, Dict, Any
from pathlib import Path
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from models.config import AppConfig


class Settings(BaseSettings):
    """
    Application settings loaded from environment and validated.

    Validates that credentials are present for enabled features.
    """

    # MongoDB
    mongo_uri: str = Field(default="mongodb://localhost:27017/")
    mongo_db_name: str = Field(default="optobiolabs_leads")

    # LLM API Keys
    google_api_key: Optional[str] = Field(default=None, validation_alias="GOOGLE_API_KEY")
    gemini_api_key: Optional[str] = Field(default=None, validation_alias="GEMINI_API_KEY")
    openrouter_api_key: Optional[str] = Field(default=None, validation_alias="OPENROUTER_API_KEY")

    # Search API Keys
    google_cse_id: Optional[str] = Field(default=None, validation_alias="GOOGLE_CSE_ID")
    searxng_base_url: Optional[str] = Field(default=None, validation_alias="SEARXNG_BASE_URL")
    tavily_api_key: Optional[str] = Field(default=None, validation_alias="TAVILY_API_KEY")

    # Academic APIs
    pubmed_api_key: Optional[str] = Field(default=None, validation_alias="PUBMED_API_KEY")

    # Enrichment APIs
    proxycurl_api_key: Optional[str] = Field(default=None, validation_alias="PROXYCURL_API_KEY")
    namsor_api_key: Optional[str] = Field(default=None, validation_alias="NAMSOR_API_KEY")

    # ROR API
    ror_client_id: Optional[str] = Field(default=None, validation_alias="ROR_CLIENT_ID")

    # LM Studio
    lm_studio_host: str = Field(default="http://localhost:1234", validation_alias="LM_STUDIO_HOST")

    # Default LLM provider
    default_llm_provider: str = Field(default="gemini")

    # Default search engine
    default_search_engine: str = Field(default="google_cse")

    # Config file path
    config_file_path: Optional[str] = Field(default=None, validation_alias="OPTOLEADS_CONFIG_PATH")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("google_api_key", mode="after")
    @classmethod
    def validate_google_api_key(cls, v: Optional[str], info) -> Optional[str]:
        """
        Validate Google API key is set if using Gemini provider.
        """
        # Access default_llm_provider from info.data
        default_provider = info.data.get("default_llm_provider", "gemini")

        if default_provider == "gemini" and not v:
            # Also check gemini_api_key
            gemini_key = info.data.get("gemini_api_key")
            if not gemini_key:
                raise ValueError(
                    "GOOGLE_API_KEY or GEMINI_API_KEY is required when using Gemini provider. "
                    "Set default_llm_provider to 'openrouter' or 'lm_studio' if you want to use a different provider."
                )
        return v

    @field_validator("openrouter_api_key", mode="after")
    @classmethod
    def validate_openrouter_api_key(cls, v: Optional[str], info) -> Optional[str]:
        """
        Validate OpenRouter API key is set if using OpenRouter provider.
        """
        default_provider = info.data.get("default_llm_provider", "gemini")

        if default_provider == "openrouter" and not v:
            raise ValueError(
                "OPENROUTER_API_KEY is required when using OpenRouter provider. "
                "Set default_llm_provider to 'gemini' or 'lm_studio' if you want to use a different provider."
            )
        return v

    @field_validator("google_cse_id", mode="after")
    @classmethod
    def validate_search_credentials(cls, v: Optional[str], info) -> Optional[str]:
        """
        Validate search engine credentials are present.
        """
        default_search = info.data.get("default_search_engine", "google_cse")
        google_api_key = info.data.get("google_api_key")
        searxng_base = info.data.get("searxng_base_url")

        if default_search == "google_cse":
            if not v or not google_api_key:
                if not searxng_base:
                    raise ValueError(
                        "Google CSE requires both GOOGLE_API_KEY and GOOGLE_CSE_ID. "
                        "Alternatively, set SEARXNG_BASE_URL and default_search_engine='searxng'."
                    )
        return v

    @field_validator("mongo_uri", mode="after")
    @classmethod
    def validate_mongo_uri(cls, v: str) -> str:
        """
        Validate MongoDB URI format.
        """
        if not v.startswith("mongodb://") and not v.startswith("mongodb+srv://"):
            raise ValueError(
                "MONGO_URI must start with 'mongodb://' or 'mongodb+srv://'"
            )
        return v

    def get_llm_api_key(self, provider: Optional[str] = None) -> str:
        """
        Get API key for the specified LLM provider.

        Args:
            provider: LLM provider name (gemini, openrouter, lm_studio)
                     If None, uses default_llm_provider

        Returns:
            API key string

        Raises:
            ValueError: If provider requires API key but none is set
        """
        if provider is None:
            provider = self.default_llm_provider

        if provider == "gemini":
            key = self.google_api_key or self.gemini_api_key
            if not key:
                raise ValueError(
                    f"No API key set for provider '{provider}'. Set GOOGLE_API_KEY or GEMINI_API_KEY."
                )
            return key

        elif provider == "openrouter":
            if not self.openrouter_api_key:
                raise ValueError(
                    f"No API key set for provider '{provider}'. Set OPENROUTER_API_KEY."
                )
            return self.openrouter_api_key

        elif provider == "lm_studio":
            # LM Studio doesn't require an API key
            return ""

        else:
            raise ValueError(
                f"Unknown LLM provider: {provider}. Must be one of: gemini, openrouter, lm_studio"
            )

    def get_search_credentials(
        self, search_engine: Optional[str] = None
    ) -> Dict[str, str]:
        """
        Get credentials for the specified search engine.

        Args:
            search_engine: Search engine name (google_cse, searxng)
                          If None, uses default_search_engine

        Returns:
            Dict with credential keys

        Raises:
            ValueError: If search engine requires credentials but none are set
        """
        if search_engine is None:
            search_engine = self.default_search_engine

        if search_engine == "google_cse":
            if not self.google_api_key or not self.google_cse_id:
                raise ValueError(
                    "Google CSE requires both GOOGLE_API_KEY and GOOGLE_CSE_ID"
                )
            return {"api_key": self.google_api_key, "cse_id": self.google_cse_id}

        elif search_engine == "searxng":
            if not self.searxng_base_url:
                raise ValueError("SearXNG requires SEARXNG_BASE_URL")
            return {"base_url": self.searxng_base_url}

        else:
            raise ValueError(
                f"Unknown search engine: {search_engine}. Must be one of: google_cse, searxng"
            )


def load_config_file(file_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Load configuration from JSON file.

    Args:
        file_path: Path to config.json (default: ./config.json)

    Returns:
        Dict with configuration data
    """
    if file_path is None:
        file_path = os.getenv("OPTOLEADS_CONFIG_PATH", "config.json")

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {file_path}")

    with path.open("r") as f:
        return json.load(f)


def get_settings() -> Settings:
    """
    Get validated application settings.

    Returns:
        Settings instance

    Example:
        >>> from config.settings import get_settings
        >>> settings = get_settings()
        >>> api_key = settings.get_llm_api_key("gemini")
    """
    return Settings()


def get_app_config() -> AppConfig:
    """
    Get complete application configuration (settings + config.json).

    Returns:
        AppConfig instance

    Example:
        >>> from config.settings import get_app_config
        >>> config = get_app_config()
        >>> print(config.scrapers.arxiv.max_articles)
    """
    settings = get_settings()
    config_data = load_config_file(settings.config_file_path)

    return AppConfig(**config_data)


# Singleton instances
_settings: Optional[Settings] = None
_app_config: Optional[AppConfig] = None


def get_cached_settings() -> Settings:
    """
    Get cached settings instance (singleton pattern).

    Returns:
        Cached Settings instance
    """
    global _settings
    if _settings is None:
        _settings = get_settings()
    return _settings


def get_cached_app_config() -> AppConfig:
    """
    Get cached app config instance (singleton pattern).

    Returns:
        Cached AppConfig instance
    """
    global _app_config
    if _app_config is None:
        _app_config = get_app_config()
    return _app_config
