"""
Maintenance commands for OptoLeads.
"""

import typer
from .db_stats import db_stats
from .ror_enrichment import ror_enrichment
from .ror_monitoring import ror_monitoring
from .search_ror_embeddings import search_ror_embeddings
from .create_ror_embeddings import create_ror_embeddings
from .migrate_legacy_data import migrate_legacy_data
from .process_lead_affiliations import process_lead_affiliations
from .openrouter_usage import openrouter_usage
from .openrouter_test import openrouter_test_call
from .reset_model_stats import reset_model_stats
from .model_stats import model_stats
from .search_usage import search_usage_command
from .db_health import db_health_command
from .canonicalize_papers import canonicalize_existing_papers_command
from .resolve_conflicts import resolve_conflicts
from .resolve_email_conflicts import resolve_email_conflicts_command
from .migrate_to_researchers import app as migrate_researchers_app
from .link_publications import link_publications_command
from .flatten_researcher_fields import flatten_researcher_fields_command
from .merge_leads_to_researchers import merge_leads_to_researchers_command

app = typer.Typer(name="maintenance", help="Maintenance and diagnostic commands")

# Register active maintenance commands
app.command("db-stats")(db_stats)
app.command("ror-enrichment")(ror_enrichment)
app.command("ror-monitoring")(ror_monitoring)
app.command("search-ror-embeddings")(search_ror_embeddings)
app.command("create-ror-embeddings")(create_ror_embeddings)
app.command("migrate-legacy-data")(migrate_legacy_data)
app.command("process-lead-affiliations")(process_lead_affiliations)
app.command("openrouter-usage")(openrouter_usage)
app.command("openrouter-test-call")(openrouter_test_call)
app.command("model-stats")(model_stats)
app.command("reset-model-stats")(reset_model_stats)
app.command("search-usage")(search_usage_command)
app.command("db-health")(db_health_command)
app.command("canonicalize-papers")(canonicalize_existing_papers_command)
app.command("resolve-conflicts")(resolve_conflicts)
app.command("resolve-email-conflicts")(resolve_email_conflicts_command)
app.command("link-publications")(link_publications_command)
app.command("flatten-researcher-fields")(flatten_researcher_fields_command)
app.command("merge-leads-to-researchers")(merge_leads_to_researchers_command)

# Add migrate-to-researchers as a sub-command group
app.add_typer(migrate_researchers_app, name="migrate-to-researchers")
