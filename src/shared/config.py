"""
Configuration loader for OptoLeads.

Loads configuration from config.json file.
"""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class EnvConfig:
    """Environment variables accessor."""

    def __getattr__(self, name: str) -> Optional[str]:
        """Get environment variable."""
        if name.startswith('_'):
            return object.__getattribute__(self, name)
        # Convert snake_case to SCREAMING_SNAKE_CASE
        env_name = name.upper()
        return os.getenv(env_name)


class Config:
    """Configuration container."""

    def __init__(self, config_path: Optional[Path] = None):
        """
        Load configuration from file.

        Args:
            config_path: Path to config.json file (defaults to project root)
        """
        if config_path is None:
            # Try to find config.json in project root
            current_dir = Path(__file__).parent
            while current_dir.parent != current_dir:
                config_file = current_dir / "config.json"
                if config_file.exists():
                    config_path = config_file
                    break
                current_dir = current_dir.parent

        if config_path is None or not config_path.exists():
            # Use default empty config
            self._config = {}
        else:
            with open(config_path, 'r') as f:
                self._config = json.load(f)

        # Environment variables accessor
        self._env = EnvConfig()

    def get(self, key: str, default: Any = None) -> Any:
        """
        Get configuration value.

        Args:
            key: Configuration key (supports dot notation like "database.host")
            default: Default value if key not found

        Returns:
            Configuration value or default
        """
        keys = key.split('.')
        value = self._config

        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
                if value is None:
                    return default
            else:
                return default

        return value if value is not None else default

    def __getitem__(self, key: str) -> Any:
        """Get configuration value (dict-style access)."""
        value = self.get(key)
        if value is None:
            raise KeyError(f"Configuration key not found: {key}")
        return value

    def __contains__(self, key: str) -> bool:
        """Check if configuration key exists."""
        return self.get(key) is not None

    def __getattr__(self, name: str) -> Any:
        """Get configuration value (attribute-style access)."""
        if name.startswith('_'):
            # Don't intercept private attributes
            return object.__getattribute__(self, name)

        # Special case: if accessing 'app', return self (for backwards compatibility)
        if name == 'app':
            return self

        # Special case: if accessing 'env', return environment config
        if name == 'env':
            return self._env

        value = self._config.get(name)
        if value is None:
            raise AttributeError(f"Configuration key not found: {name}")

        # If value is a dict, wrap it in ConfigDict for nested access
        if isinstance(value, dict):
            return ConfigDict(value)
        return value

    @property
    def raw(self) -> Dict[str, Any]:
        """Get raw configuration dictionary."""
        return self._config


class ConfigDict:
    """Wrapper for nested configuration dictionaries."""

    def __init__(self, data: Dict[str, Any]):
        self._data = data

    def __getattr__(self, name: str) -> Any:
        """Get nested configuration value."""
        if name.startswith('_'):
            return object.__getattribute__(self, name)

        value = self._data.get(name)
        if value is None:
            raise AttributeError(f"Configuration key not found: {name}")

        if isinstance(value, dict):
            return ConfigDict(value)
        return value

    def __getitem__(self, key: str) -> Any:
        """Get value (dict-style access)."""
        value = self._data.get(key)
        if value is None:
            raise KeyError(f"Configuration key not found: {key}")
        if isinstance(value, dict):
            return ConfigDict(value)
        return value

    def get(self, key: str, default: Any = None) -> Any:
        """Get value with default."""
        value = self._data.get(key, default)
        if isinstance(value, dict):
            return ConfigDict(value)
        return value


# Global config instance
config = Config()
