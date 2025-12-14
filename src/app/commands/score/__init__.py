"""
Score commands package.

Provides commands for scoring leads based on fit and completeness.
"""

import typer

from .leads import score_leads, rescore_leads, score_by_ids

# Create the score command group
score_command_group = typer.Typer()

# Register commands
score_command_group.command("leads")(score_leads)
score_command_group.command("rescore")(rescore_leads)
score_command_group.command("by-ids")(score_by_ids)

# Export
__all__ = [
    "score_leads",
    "rescore_leads",
    "score_by_ids",
    "score_command_group",
]
