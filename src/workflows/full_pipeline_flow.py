"""
Prefect flow for running the complete OptoLeads pipeline end-to-end.

This flow orchestrates the entire lead discovery, enrichment, and scoring pipeline
from academic paper fetching to final lead scoring.
"""

from typing import Dict, Any, List, Optional

from workflows.fetch_papers_flow import fetch_papers_flow
from workflows.discovery_flow import discover_researcher_flow, batch_discovery_flow
from workflows.extraction_flow import batch_extract_personnel_flow
from workflows.enrichment_flow import batch_enrich_linkedin_flow
from workflows.scoring_flow import batch_score_leads_flow
from operations.search import SearchEngine
from operations.database import find_leads, save_lead
from models.lead import Lead


def full_pipeline_flow(
    query: str = "optogenetics",
    max_papers: int = 10,
    max_discoveries: int = 5,
    search_engine: SearchEngine = "auto",
    use_llm_extraction: bool = True,
    target_topic: str = "optogenetics",
) -> Dict[str, Any]:
    """
    Run the complete OptoLeads pipeline end-to-end.

    Pipeline stages:
    1. Fetch academic papers from ArXiv, PubMed, EuropePMC
    2. Extract author information from papers
    3. Discover lab websites and LinkedIn profiles
    4. Extract personnel from lab websites
    5. Enrich leads with LinkedIn profiles
    6. Score leads for fit and completeness

    Args:
        query: Search query for academic papers
        max_papers: Maximum papers to fetch per source
        max_discoveries: Maximum researchers to discover
        search_engine: Search engine to use for discovery
        use_llm_extraction: Whether to use LLM for personnel extraction
        target_topic: Target topic for fit scoring

    Returns:
        Dict with:
            - papers: Paper fetching results
            - discoveries: Discovery results
            - extractions: Extraction results
            - enrichments: LinkedIn enrichment results
            - scoring: Scoring results
            - summary: Overall pipeline summary

    Example:
        >>> result = full_pipeline_flow(
        ...     query="optogenetics",
        ...     max_papers=10,
        ...     max_discoveries=5
        ... )
        >>> print(f"Papers fetched: {result['summary']['total_papers']}")
        >>> print(f"Leads created: {result['summary']['total_leads']}")
        >>> print(f"Leads scored: {result['summary']['leads_scored']}")
    """
    # Stage 1: Fetch academic papers
    papers_result = fetch_papers_flow(
        query=query,
        max_articles_per_source=max_papers,
    )

    # Stage 2: Extract potential researchers from papers
    # (This would typically involve parsing article authors, but we'll use existing leads)
    # For demo purposes, find recent leads to process
    recent_leads = find_leads(
        query={},
        limit=max_discoveries,
        sort=[("created_at", -1)],
    )

    # Stage 3: Discover lab websites and LinkedIn profiles
    if recent_leads and len(recent_leads) > 0:
        researchers = []
        for lead in recent_leads[:max_discoveries]:
            researchers.append({
                "name": lead.get("name"),
                "affiliation": lead.get("affiliation"),
                "keywords": lead.get("research_interests", [])
                if isinstance(lead.get("research_interests"), list)
                else [],
            })

        discoveries = batch_discovery_flow(
            researchers=researchers,
            engine=search_engine,
            verify=True,
        )
    else:
        discoveries = []

    # Stage 4: Extract personnel from discovered lab websites
    extraction_urls = []
    for discovery in discoveries:
        if "lab_urls" in discovery and discovery["lab_urls"]:
            # Take the top lab URL
            best_lab = discovery["lab_urls"][0]
            extraction_urls.append({
                "url": best_lab.get("url"),
                "lab_name": f"{discovery.get('name')} Lab",
            })

    extractions = []
    if extraction_urls:
        extractions = batch_extract_personnel_flow(
            urls=extraction_urls[:5],  # Limit to top 5 to avoid overload
            use_llm=use_llm_extraction,
        )

    # Stage 5: Enrich leads with LinkedIn profiles
    enrichment_leads = []
    for lead in recent_leads[:max_discoveries]:
        if not lead.get("social", {}).get("linkedin"):
            enrichment_leads.append({
                "lead_id": str(lead["_id"]),
                "name": lead.get("name"),
                "affiliation": lead.get("affiliation"),
            })

    enrichments = {}
    if enrichment_leads:
        enrichments = batch_enrich_linkedin_flow(
            leads=enrichment_leads,
            engine=search_engine,
            save_to_db=True,
        )

    # Stage 6: Score leads for fit and completeness
    lead_ids = [str(lead["_id"]) for lead in recent_leads[:max_discoveries]]
    scoring_results = batch_score_leads_flow(
        lead_ids=lead_ids,
        calculate_fit=True,
        calculate_completeness=True,
        target_topic=target_topic,
        save_to_db=True,
    )

    # Compute summary statistics
    summary = {
        "total_papers": papers_result.get("summary", {}).get("total_articles", 0),
        "total_discoveries": len(discoveries),
        "total_extractions": len(extractions),
        "leads_enriched": enrichments.get("enriched", 0) if enrichments else 0,
        "leads_scored": scoring_results.get("successful", 0),
        "pipeline_success": True,
    }

    return {
        "papers": papers_result,
        "discoveries": discoveries,
        "extractions": extractions,
        "enrichments": enrichments,
        "scoring": scoring_results,
        "summary": summary,
    }


def discovery_to_scoring_pipeline(
    researchers: List[Dict[str, str]],
    search_engine: SearchEngine = "auto",
    extract_personnel: bool = True,
    enrich_linkedin: bool = True,
    target_topic: str = "optogenetics",
) -> Dict[str, Any]:
    """
    Run pipeline from researcher discovery to scoring.

    This is useful when you already have a list of researchers to process.

    Pipeline stages:
    1. Discover lab websites and LinkedIn profiles
    2. Extract personnel from lab websites (optional)
    3. Enrich with LinkedIn profiles (optional)
    4. Score for fit and completeness

    Args:
        researchers: List of dicts with keys:
            - name: Researcher name
            - affiliation: University/organization
            - keywords: Optional research keywords
        search_engine: Search engine to use
        extract_personnel: Whether to extract personnel from lab websites
        enrich_linkedin: Whether to enrich with LinkedIn
        target_topic: Target topic for fit scoring

    Returns:
        Dict with pipeline results

    Example:
        >>> researchers = [
        ...     {"name": "Jane Doe", "affiliation": "MIT", "keywords": ["AI"]},
        ... ]
        >>> result = discovery_to_scoring_pipeline(
        ...     researchers=researchers,
        ...     extract_personnel=True
        ... )
    """
    # Stage 1: Discover
    discoveries = batch_discovery_flow(
        researchers=researchers,
        engine=search_engine,
        verify=True,
    )

    # Stage 2: Extract personnel from lab websites
    extractions = []
    if extract_personnel:
        extraction_urls = []
        for discovery in discoveries:
            if "lab_urls" in discovery and discovery["lab_urls"]:
                best_lab = discovery["lab_urls"][0]
                extraction_urls.append({
                    "url": best_lab.get("url"),
                    "lab_name": f"{discovery.get('name')} Lab",
                })

        if extraction_urls:
            extractions = batch_extract_personnel_flow(
                urls=extraction_urls[:5],
                use_llm=True,
            )

    # Stage 3: Create/update leads in database
    lead_ids = []
    for i, researcher in enumerate(researchers):
        # Check if lead exists
        existing_leads = find_leads(
            query={"name": researcher["name"], "affiliation": researcher["affiliation"]},
            limit=1,
        )

        if existing_leads and len(existing_leads) > 0:
            lead_ids.append(str(existing_leads[0]["_id"]))
        else:
            # Create new lead
            lead = Lead(
                name=researcher["name"],
                email=researcher.get("email", ""),
                affiliation=researcher["affiliation"],
            )
            lead_id = save_lead(lead.to_mongo())
            lead_ids.append(lead_id)

    # Stage 4: Enrich with LinkedIn
    enrichments = {}
    if enrich_linkedin and lead_ids:
        enrichment_leads = [
            {
                "lead_id": lead_ids[i],
                "name": researchers[i]["name"],
                "affiliation": researchers[i]["affiliation"],
            }
            for i in range(len(lead_ids))
        ]

        enrichments = batch_enrich_linkedin_flow(
            leads=enrichment_leads,
            engine=search_engine,
            save_to_db=True,
        )

    # Stage 5: Score leads
    scoring_results = batch_score_leads_flow(
        lead_ids=lead_ids,
        calculate_fit=True,
        calculate_completeness=True,
        target_topic=target_topic,
        save_to_db=True,
    )

    return {
        "discoveries": discoveries,
        "extractions": extractions,
        "enrichments": enrichments,
        "scoring": scoring_results,
        "lead_ids": lead_ids,
    }


def quick_pipeline_flow(
    researcher_name: str,
    affiliation: str,
    keywords: Optional[List[str]] = None,
    search_engine: SearchEngine = "auto",
) -> Dict[str, Any]:
    """
    Quick pipeline for processing a single researcher.

    This flow discovers, enriches, and scores a single researcher quickly.

    Args:
        researcher_name: Full name of the researcher
        affiliation: University or organization
        keywords: Research keywords
        search_engine: Search engine to use

    Returns:
        Dict with all results for the researcher

    Example:
        >>> result = quick_pipeline_flow(
        ...     "Karl Deisseroth",
        ...     "Stanford University",
        ...     keywords=["optogenetics"]
        ... )
        >>> print(f"Fit score: {result['scoring']['fit_score']}")
    """
    # Discover
    discovery = discover_researcher_flow(
        researcher_name=researcher_name,
        affiliation=affiliation,
        keywords=keywords,
        engine=search_engine,
        verify=True,
    )

    # Create or find lead
    existing_leads = find_leads(
        query={"name": researcher_name, "affiliation": affiliation},
        limit=1,
    )

    if existing_leads and len(existing_leads) > 0:
        lead_id = str(existing_leads[0]["_id"])
    else:
        lead = Lead(name=researcher_name, email="", affiliation=affiliation)
        lead_id = save_lead(lead.to_mongo())

    # Enrich with LinkedIn
    enrichment = None
    if discovery.get("linkedin_profiles"):
        from src.flows.enrichment_flow import enrich_lead_with_linkedin_flow

        enrichment = enrich_lead_with_linkedin_flow(
            lead_id=lead_id,
            lead_name=researcher_name,
            affiliation=affiliation,
            engine=search_engine,
            save_to_db=True,
        )

    # Score
    from src.flows.scoring_flow import score_lead_flow

    scoring = score_lead_flow(
        lead_id=lead_id,
        calculate_fit=True,
        calculate_completeness=True,
        save_to_db=True,
    )

    return {
        "discovery": discovery,
        "enrichment": enrichment,
        "scoring": scoring,
        "lead_id": lead_id,
    }
