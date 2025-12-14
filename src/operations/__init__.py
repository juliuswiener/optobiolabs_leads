"""Prefect tasks for OptoLeads."""

# Package 2: LLM & Search
from .llm import (
    call_llm_task,
    call_llm_with_metadata_task,
    batch_call_llm_task,
)
from .searxng import (
    search_searxng,
    search_linkedin_searxng,
    search_lab_website_searxng,
)
from .search import (
    search_google_cse,
    search_with_fallback,
    search_linkedin_profile,
    search_lab_website,
    SearchEngine,
)

# Package 3: Academic Scraping & Core Tasks
from .academic_scraping import fetch_academic_papers
from .database import (
    get_lead_by_id,
    find_leads,
    save_lead,
    update_lead,
    bulk_insert_leads,
    get_article_by_id,
    find_articles,
    save_article,
    get_organization_by_id,
    find_organizations,
    save_organization,
    count_documents,
    get_database_stats,
)
from .discovery import (
    discover_lab_website,
    discover_linkedin_profile,
    search_researcher,
    verify_researcher,
    discover_researcher_batch,
)
from .extraction import (
    fetch_html,
    extract_emails_from_html,
    extract_text_from_html,
    extract_personnel_with_llm,
    extract_contact_info,
    fetch_and_extract_personnel,
)

__all__ = [
    # LLM tasks
    "call_llm_task",
    "call_llm_with_metadata_task",
    "batch_call_llm_task",
    # SearXNG tasks
    "search_searxng",
    "search_linkedin_searxng",
    "search_lab_website_searxng",
    # Search tasks
    "search_google_cse",
    "search_with_fallback",
    "search_linkedin_profile",
    "search_lab_website",
    "SearchEngine",
    # Academic scraping tasks
    "fetch_academic_papers",
    # Database tasks
    "get_lead_by_id",
    "find_leads",
    "save_lead",
    "update_lead",
    "bulk_insert_leads",
    "get_article_by_id",
    "find_articles",
    "save_article",
    "get_organization_by_id",
    "find_organizations",
    "save_organization",
    "count_documents",
    "get_database_stats",
    # Discovery tasks
    "discover_lab_website",
    "discover_linkedin_profile",
    "search_researcher",
    "verify_researcher",
    "discover_researcher_batch",
    # Extraction tasks
    "fetch_html",
    "extract_emails_from_html",
    "extract_text_from_html",
    "extract_personnel_with_llm",
    "extract_contact_info",
    "fetch_and_extract_personnel",
]
