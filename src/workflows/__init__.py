"""Prefect flows for OptoLeads pipeline orchestration."""

# Fetch papers flows
from .fetch_papers_flow import (
    fetch_papers_flow,
    fetch_arxiv_flow,
    fetch_pubmed_flow,
    fetch_europepmc_flow,
)

# Discovery flows
from .discovery_flow import (
    discover_researcher_flow,
    discover_lab_flow,
    discover_linkedin_flow,
    verify_researcher_flow,
    batch_discovery_flow,
    search_and_verify_flow,
)

# Extraction flows
from .extraction_flow import (
    extract_personnel_flow,
    extract_contact_flow,
    batch_extract_personnel_flow,
    extract_emails_flow,
    full_extraction_pipeline_flow,
    extract_text_flow,
)

# Enrichment flows
from .enrichment_flow import (
    enrich_lead_with_linkedin_flow,
    batch_enrich_linkedin_flow,
    enrich_missing_linkedin_flow,
    discover_linkedin_profiles_flow,
)

# Scoring flows
from .scoring_flow import (
    score_lead_flow,
    batch_score_leads_flow,
    score_unscored_leads_flow,
    rescore_all_leads_flow,
)

# Full pipeline flows
from .full_pipeline_flow import (
    full_pipeline_flow,
    discovery_to_scoring_pipeline,
    quick_pipeline_flow,
)

# Maintenance flows
from .maintenance_flows import (
    database_statistics_flow,
    llm_cost_report_flow,
    data_quality_check_flow,
    cleanup_duplicates_flow,
    database_maintenance_flow,
)

__all__ = [
    # Fetch papers flows
    "fetch_papers_flow",
    "fetch_arxiv_flow",
    "fetch_pubmed_flow",
    "fetch_europepmc_flow",
    # Discovery flows
    "discover_researcher_flow",
    "discover_lab_flow",
    "discover_linkedin_flow",
    "verify_researcher_flow",
    "batch_discovery_flow",
    "search_and_verify_flow",
    # Extraction flows
    "extract_personnel_flow",
    "extract_contact_flow",
    "batch_extract_personnel_flow",
    "extract_emails_flow",
    "full_extraction_pipeline_flow",
    "extract_text_flow",
    # Enrichment flows
    "enrich_lead_with_linkedin_flow",
    "batch_enrich_linkedin_flow",
    "enrich_missing_linkedin_flow",
    "discover_linkedin_profiles_flow",
    # Scoring flows
    "score_lead_flow",
    "batch_score_leads_flow",
    "score_unscored_leads_flow",
    "rescore_all_leads_flow",
    # Full pipeline flows
    "full_pipeline_flow",
    "discovery_to_scoring_pipeline",
    "quick_pipeline_flow",
    # Maintenance flows
    "database_statistics_flow",
    "llm_cost_report_flow",
    "data_quality_check_flow",
    "cleanup_duplicates_flow",
    "database_maintenance_flow",
]
