"""
Validate commands package.

Provides commands for validating OptoLeads configuration and system dependencies.
"""

import typer

from .config import validate_config, validate_system

# Create the validate command group
validate_command_group = typer.Typer()

# Register commands
validate_command_group.command("config")(validate_config)
validate_command_group.command("system")(validate_system)

# Export
__all__ = [
    "validate_config",
    "validate_system",
    "validate_command_group",
]
