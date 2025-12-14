"""
Prefect flows for lead analysis operations.

This module provides flows for generating summaries, analyzing lead quality,
and other analytical operations on research leads.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List


from prompts.person_summary import PersonSummary, build_summary_prompt_from_lead
from operations.database import find_leads, get_lead_by_id, update_lead
from operations.llm import generate_json_task

logger = logging.getLogger(__name__)


def generate_lead_summary_task(lead_id: str) -> Dict[str, Any]:
    """
    Generate a one-sentence summary for a lead using LLM.

    Args:
        lead_id: MongoDB lead ID

    Returns:
        Dict with:
            - lead_id: Lead ID
            - summary: Generated summary text
            - confidence: Confidence level (high/medium/low)
            - error: Error message if failed

    Example:
        >>> result = generate_lead_summary_task("abc123")
        >>> print(result["summary"])
    """
    try:
        # Get lead data
        lead_data = get_lead_by_id(lead_id)

        if not lead_data:
            return {
                "lead_id": lead_id,
                "error": "Lead not found",
            }

        # Build prompt
        prompt = build_summary_prompt_from_lead(lead_data)

        # Generate summary using LLM
        result = generate_json_task(
            prompt=prompt,
            response_model=PersonSummary,
            task_name="person_summary",
        )

        if result and result.summary:
            # Clean up summary - ensure it ends with a period
            summary = result.summary.strip()
            if summary and not summary.endswith("."):
                summary += "."

            return {
                "lead_id": lead_id,
                "summary": summary,
                "confidence": result.confidence or "medium",
            }
        else:
            logger.warning(f"LLM did not return valid summary for lead {lead_id}")
            return {
                "lead_id": lead_id,
                "error": "LLM did not return a valid summary",
            }

    except Exception as e:
        logger.error(f"Error generating summary for lead {lead_id}: {e}", exc_info=True)
        return {
            "lead_id": lead_id,
            "error": str(e),
        }


def generate_single_lead_summary_flow(
    lead_id: str,
    save_to_db: bool = True,
) -> Dict[str, Any]:
    """
    Generate a summary for a single lead and optionally save it.

    Args:
        lead_id: MongoDB lead ID
        save_to_db: Whether to save the summary to database

    Returns:
        Dict with summary result

    Example:
        >>> result = generate_single_lead_summary_flow("abc123")
        >>> print(f"Summary: {result['summary']}")
    """
    # Generate summary
    result = generate_lead_summary_task(lead_id)

    # Save to database if requested and successful
    if save_to_db and "summary" in result and "error" not in result:
        updates = {
            "summary": result["summary"],
            "summary_confidence": result.get("confidence", "medium"),
        }
        update_success = update_lead(lead_id=lead_id, updates=updates)

        if not update_success:
            result["warning"] = "Failed to save summary to database"

    return result


def batch_generate_lead_summaries_flow(
    lead_ids: List[str],
    save_to_db: bool = True,
) -> Dict[str, Any]:
    """
    Generate summaries for multiple leads in parallel.

    Args:
        lead_ids: List of MongoDB lead IDs
        save_to_db: Whether to save summaries to database

    Returns:
        Dict with:
            - total: Total leads processed
            - successful: Number successfully summarized
            - failed: Number that failed
            - results: List of individual results

    Example:
        >>> lead_ids = ["abc123", "def456", "ghi789"]
        >>> result = batch_generate_lead_summaries_flow(
        ...     lead_ids=lead_ids,
        ...     save_to_db=True
        ... )
        >>> print(f"Generated {result['successful']}/{result['total']} summaries")
    """
    results = []
    successful_count = 0
    failed_count = 0

    # Generate summaries in parallel
    for lead_id in lead_ids:
        try:
            result = generate_single_lead_summary_flow(
                lead_id=lead_id,
                save_to_db=save_to_db,
            )
            results.append(result)

            if "error" not in result:
                successful_count += 1
            else:
                failed_count += 1

        except Exception as e:
            logger.error(f"Failed to generate summary for lead {lead_id}: {e}")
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


def generate_missing_summaries_flow(
    limit: int = 100,
) -> Dict[str, Any]:
    """
    Find all leads without summaries and generate them.

    Args:
        limit: Maximum number of leads to process

    Returns:
        Dict with summary generation results

    Example:
        >>> result = generate_missing_summaries_flow(limit=50)
        >>> print(f"Generated {result['successful']} summaries")
    """
    # Find leads without summaries
    query = {"summary": {"$exists": False}}
    leads_data = find_leads(query=query, limit=limit)

    if not leads_data:
        return {
            "total": 0,
            "successful": 0,
            "failed": 0,
            "message": "No leads without summaries found",
        }

    # Extract lead IDs
    lead_ids = [str(lead["_id"]) for lead in leads_data]

    # Batch generate summaries
    result = batch_generate_lead_summaries_flow(
        lead_ids=lead_ids,
        save_to_db=True,
    )

    return result
