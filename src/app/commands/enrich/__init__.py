"""
Enrich commands package.

Provides commands for enriching lead data with additional information
like LinkedIn profiles, contact details, etc.
"""

import typer

from .linkedin import enrich_linkedin, enrich_linkedin_by_ids

# Create the enrich command group
enrich_command_group = typer.Typer()

# Register commands
enrich_command_group.command("linkedin")(enrich_linkedin)
enrich_command_group.command("linkedin-by-ids")(enrich_linkedin_by_ids)

# Export
__all__ = [
    "enrich_linkedin",
    "enrich_linkedin_by_ids",
    "enrich_command_group",
]
