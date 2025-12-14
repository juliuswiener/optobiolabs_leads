"""
Fetch commands package.
"""

import typer

# Multi-source enrichment commands
from .papers import fetch_papers
from .recommendations import fetch_recommendations_command

# Create the fetch command group
fetch_command_group = typer.Typer()

# Register commands
fetch_command_group.command("papers")(fetch_papers)
fetch_command_group.command("recommendations")(fetch_recommendations_command)

# Export commands for easy import
__all__ = [
    "fetch_papers",
    "fetch_recommendations_command",
    "fetch_command_group",
]
