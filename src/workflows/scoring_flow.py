"""
Prefect flow for scoring leads based on fit and completeness.

This flow orchestrates lead scoring using both fit scoring (relevance to target topic)
and completeness scoring (data quality and availability).
"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from operations.database import find_leads, update_lead, get_lead_by_id
from shared.llm_service import LLMService


@dataclass
class FitScoreResult:
    """Result from fit scoring evaluation."""
    score: float
    details: Dict[str, Any]


# Default weights for completeness scoring
DEFAULT_COMPLETENESS_WEIGHTS = {
    "name": 10.0,
    "email": 20.0,
    "affiliation": 15.0,
    "social.linkedin": 10.0,
    "social.twitter": 5.0,
    "social.github": 5.0,
    "publications": 20.0,
    "research_interests": 10.0,
    "lab_website": 5.0,
}


def calculate_completeness_task(
    lead_data: Dict[str, Any],
    weights: Optional[Dict[str, float]] = None,
) -> float:
    """
    Calculate completeness score for a lead.

    Args:
        lead_data: Lead data dictionary
        weights: Field weights for scoring (default: DEFAULT_COMPLETENESS_WEIGHTS)

    Returns:
        Completeness score (0-100)
    """
    if weights is None:
        weights = DEFAULT_COMPLETENESS_WEIGHTS

    # Calculate completeness score based on data availability
    total_weight = sum(weights.values())
    earned_weight = 0.0

    for field, weight in weights.items():
        # Handle nested fields (e.g., "social.linkedin")
        if "." in field:
            parts = field.split(".")
            value = lead_data
            for part in parts:
                value = value.get(part, {}) if isinstance(value, dict) else None
                if value is None:
                    break
        else:
            value = lead_data.get(field)

        # Check if field has meaningful data
        if value:
            if isinstance(value, str) and value.strip():
                earned_weight += weight
            elif isinstance(value, (list, dict)) and len(value) > 0:
                earned_weight += weight
            elif isinstance(value, (int, float)):
                earned_weight += weight

    # Convert to 0-100 scale
    score = (earned_weight / total_weight) * 100 if total_weight > 0 else 0.0
    return round(score, 2)


def calculate_fit_task(
    lead_data: Dict[str, Any],
    target_topic: str = "optogenetics",
    topic_synonyms: Optional[List[str]] = None,
    network_context: Optional[Dict[str, Any]] = None,
) -> FitScoreResult:
    """
    Calculate fit score for a lead using LLM-based evaluation.

    Args:
        lead_data: Lead data dictionary
        target_topic: Target research topic
        topic_synonyms: Synonyms for the topic
        network_context: Optional network context for scoring

    Returns:
        FitScoreResult with score and details
    """
    if topic_synonyms is None:
        topic_synonyms = [
            "optogenetic",
            "channelrhodopsin",
            "halorhodopsin",
            "archaerhodopsin",
            "light-activated",
        ]

    # Get LLM service instance
    llm_service = LLMService()

    # Build prompt for LLM evaluation
    prompt = f"""Evaluate the fit of this researcher for work in {target_topic}.

Researcher Information:
- Name: {lead_data.get('name', 'Unknown')}
- Affiliation: {lead_data.get('affiliation', 'Unknown')}
- Research Interests: {', '.join(lead_data.get('research_interests', []))}
- Publications: {len(lead_data.get('publications', []))} listed
- Lab URL: {lead_data.get('lab_website', 'Not available')}

Topic Keywords: {', '.join(topic_synonyms)}

Rate the fit on a scale of 0-100 based on:
1. Direct relevance to {target_topic} research
2. Recent work in related fields
3. Institutional prestige and resources
4. Potential for collaboration

Respond with ONLY a JSON object:
{{"score": <0-100>, "reasoning": "<brief explanation>", "key_factors": ["factor1", "factor2"]}}"""

    try:
        # Call LLM
        response = llm_service.call_llm(
            prompt=prompt,
            context="fit_scoring",
            temperature=0.3,
        )

        # Parse JSON response
        import json
        result_data = json.loads(response.strip())

        score = float(result_data.get("score", 50.0))
        score = max(0.0, min(100.0, score))  # Clamp to 0-100

        details = {
            "reasoning": result_data.get("reasoning", "No reasoning provided"),
            "key_factors": result_data.get("key_factors", []),
            "target_topic": target_topic,
        }

        return FitScoreResult(score=score, details=details)

    except Exception as e:
        # Fallback: Basic keyword matching if LLM fails
        research_text = " ".join([
            lead_data.get("name", ""),
            lead_data.get("affiliation", ""),
            " ".join(lead_data.get("research_interests", [])),
        ]).lower()

        keyword_matches = sum(1 for keyword in topic_synonyms if keyword.lower() in research_text)
        fallback_score = min(keyword_matches * 20, 80)  # Max 80 for keyword matching

        return FitScoreResult(
            score=float(fallback_score),
            details={
                "reasoning": f"LLM unavailable, used keyword matching (error: {str(e)})",
                "key_factors": ["keyword_matching_fallback"],
                "target_topic": target_topic,
            }
        )


def score_lead_flow(
    lead_id: str,
    calculate_fit: bool = True,
    calculate_completeness: bool = True,
    target_topic: str = "optogenetics",
    topic_synonyms: Optional[List[str]] = None,
    save_to_db: bool = True,
) -> Dict[str, Any]:
    """
    Calculate fit and completeness scores for a lead.

    Args:
        lead_id: MongoDB ID of the lead
        calculate_fit: Whether to calculate fit score
        calculate_completeness: Whether to calculate completeness score
        target_topic: Target research topic for fit scoring
        topic_synonyms: Topic synonyms for fit scoring
        save_to_db: Whether to save scores to database

    Returns:
        Dict with:
            - lead_id: The lead ID
            - fit_score: Fit score (if calculated)
            - completeness_score: Completeness score (if calculated)
            - updated: Whether database was updated

    Example:
        >>> result = score_lead_flow(
        ...     lead_id="507f1f77bcf86cd799439011",
        ...     calculate_fit=True,
        ...     calculate_completeness=True,
        ...     save_to_db=True
        ... )
        >>> print(f"Fit: {result['fit_score']}, Completeness: {result['completeness_score']}")
    """
    # Get lead data
    lead_data = get_lead_by_id(lead_id)

    if not lead_data:
        return {
            "lead_id": lead_id,
            "error": "Lead not found",
        }

    # Calculate fit score (runs in parallel with completeness)
    fit_result = None
    if calculate_fit:
        fit_result = calculate_fit_task(
            lead_data=lead_data,
            target_topic=target_topic,
            topic_synonyms=topic_synonyms,
        )

    # Calculate completeness score (runs in parallel with fit)
    completeness_score = None
    if calculate_completeness:
        completeness_score = calculate_completeness_task(lead_data=lead_data)

    # Update database if requested
    updated = False
    if save_to_db:
        updates = {}
        if fit_result:
            updates["fit_score"] = fit_result.score
            updates["fit_score_details"] = fit_result.details
        if completeness_score is not None:
            updates["completeness_score"] = completeness_score

        if updates:
            update_success = update_lead(lead_id=lead_id, updates=updates)
            updated = update_success

    return {
        "lead_id": lead_id,
        "fit_score": fit_result.score if fit_result else None,
        "fit_details": fit_result.details if fit_result else None,
        "completeness_score": completeness_score,
        "updated": updated,
    }


def batch_score_leads_flow(
    lead_ids: List[str],
    calculate_fit: bool = True,
    calculate_completeness: bool = True,
    target_topic: str = "optogenetics",
    save_to_db: bool = True,
) -> Dict[str, Any]:
    """
    Calculate scores for multiple leads in parallel.

    Args:
        lead_ids: List of MongoDB lead IDs
        calculate_fit: Whether to calculate fit scores
        calculate_completeness: Whether to calculate completeness scores
        target_topic: Target research topic
        save_to_db: Whether to save scores to database

    Returns:
        Dict with:
            - total: Total leads processed
            - successful: Number successfully scored
            - failed: Number that failed
            - results: List of individual results

    Example:
        >>> lead_ids = ["abc123", "def456", "ghi789"]
        >>> result = batch_score_leads_flow(
        ...     lead_ids=lead_ids,
        ...     calculate_fit=True,
        ...     save_to_db=True
        ... )
        >>> print(f"Scored {result['successful']}/{result['total']} leads")
    """
    results = []
    successful_count = 0
    failed_count = 0

    for lead_id in lead_ids:
        try:
            result = score_lead_flow(
                lead_id=lead_id,
                calculate_fit=calculate_fit,
                calculate_completeness=calculate_completeness,
                target_topic=target_topic,
                save_to_db=save_to_db,
            )
            results.append(result)

            if "error" not in result:
                successful_count += 1
            else:
                failed_count += 1

        except Exception as e:
            results.append({
                "lead_id": lead_id,
                "error": str(e),
            })
            failed_count += 1

    return {
        "total": len(lead_ids),
        "successful": successful_count,
        "failed": failed_count,
        "results": results,
    }


def score_unscored_leads_flow(
    limit: int = 100,
    calculate_fit: bool = True,
    calculate_completeness: bool = True,
    target_topic: str = "optogenetics",
) -> Dict[str, Any]:
    """
    Find all leads without scores and score them.

    Args:
        limit: Maximum number of leads to process
        calculate_fit: Whether to calculate fit scores
        calculate_completeness: Whether to calculate completeness scores
        target_topic: Target research topic

    Returns:
        Dict with scoring summary

    Example:
        >>> result = score_unscored_leads_flow(limit=50)
        >>> print(f"Scored {result['successful']} of {result['total']} leads")
    """
    # Build query for unscored leads
    query_parts = []
    if calculate_fit:
        query_parts.append({"fit_score": {"$exists": False}})
    if calculate_completeness:
        query_parts.append({"completeness_score": {"$exists": False}})

    if not query_parts:
        return {
            "total": 0,
            "message": "No scoring options selected",
        }

    # Use $or to find leads missing either score
    query = {"$or": query_parts} if len(query_parts) > 1 else query_parts[0]

    # Find unscored leads
    leads_data = find_leads(query=query, limit=limit)

    if not leads_data:
        return {
            "total": 0,
            "successful": 0,
            "failed": 0,
            "message": "No unscored leads found",
        }

    # Extract lead IDs
    lead_ids = [str(lead["_id"]) for lead in leads_data]

    # Batch score
    result = batch_score_leads_flow(
        lead_ids=lead_ids,
        calculate_fit=calculate_fit,
        calculate_completeness=calculate_completeness,
        target_topic=target_topic,
        save_to_db=True,
    )

    return result


def rescore_all_leads_flow(
    limit: int = 1000,
    target_topic: str = "optogenetics",
) -> Dict[str, Any]:
    """
    Recalculate fit and completeness scores for all leads.

    This is useful after updating scoring algorithms or weights.

    Args:
        limit: Maximum number of leads to process
        target_topic: Target research topic

    Returns:
        Dict with rescoring summary

    Example:
        >>> result = rescore_all_leads_flow(limit=100)
        >>> print(f"Rescored {result['successful']} leads")
    """
    # Find all leads
    leads_data = find_leads(query={}, limit=limit)

    if not leads_data:
        return {
            "total": 0,
            "message": "No leads found",
        }

    # Extract lead IDs
    lead_ids = [str(lead["_id"]) for lead in leads_data]

    # Batch score
    result = batch_score_leads_flow(
        lead_ids=lead_ids,
        calculate_fit=True,
        calculate_completeness=True,
        target_topic=target_topic,
        save_to_db=True,
    )

    return result
