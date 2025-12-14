"""
Extract commands package.
"""

import typer

from .personnel import personnel_command

# Create the extract command group
extract_command_group = typer.Typer()
extract_command_group.add_typer(personnel_command, name="personnel")

# Export for easy import
__all__ = [
    "personnel_command",
    "extract_command_group",
]
