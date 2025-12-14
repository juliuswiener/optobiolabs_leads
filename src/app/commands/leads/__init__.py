"""
Leads command group.
"""

import typer

from .score_lead import score_lead_command
from .find_linkedin import find_linkedin_command
from .generate_summary import generate_summary_command
from .summarize import example_summarize_command
from .view_relationships import (
    view_relationships_command,
    view_coauthors_command,
    view_lab_members_command,
    view_clusters_command,
    relationship_stats_command,
)
from .build_relationships import build_relationships_command

# Backward compatibility: import old rescore command
try:
    from .rescore import rescore_fit
    _RESCORE_AVAILABLE = True
except ImportError:
    rescore_fit = None  # type: ignore
    _RESCORE_AVAILABLE = False

# Optional: Ollama test command (only if dependency available)
try:
    from ..ollama_test import test_ollama  # type: ignore
    _OLLAMA_AVAILABLE = True
except Exception:  # ImportError or runtime errors in submodule dependencies
    test_ollama = None  # type: ignore
    _OLLAMA_AVAILABLE = False


leads_command_group = typer.Typer()

# Primary commands (modernized)
leads_command_group.command("score-lead")(score_lead_command)
leads_command_group.command("find-linkedin")(find_linkedin_command)
leads_command_group.command("generate-summary")(generate_summary_command)

# Relationship commands
leads_command_group.command("build-relationships")(build_relationships_command)
leads_command_group.command("view-relationships")(view_relationships_command)
leads_command_group.command("view-coauthors")(view_coauthors_command)
leads_command_group.command("view-lab-members")(view_lab_members_command)
leads_command_group.command("view-clusters")(view_clusters_command)
leads_command_group.command("relationship-stats")(relationship_stats_command)

# Backward compatibility aliases
if _RESCORE_AVAILABLE and callable(rescore_fit):
    leads_command_group.command("rescore-fit")(rescore_fit)
    leads_command_group.command("bulk-fit")(rescore_fit)

# Optional commands
leads_command_group.command("example-summarize")(example_summarize_command)
if _OLLAMA_AVAILABLE and callable(test_ollama):
    leads_command_group.command("ollama-test")(test_ollama)  # type: ignore[arg-type]

__all__ = [
    "leads_command_group",
    "score_lead_command",
    "find_linkedin_command",
    "generate_summary_command",
    "example_summarize_command",
    # Backward compatibility
    *(["rescore_fit"] if _RESCORE_AVAILABLE else []),
    # Optional commands
    *(["test_ollama"] if _OLLAMA_AVAILABLE else []),
]
