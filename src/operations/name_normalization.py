"""
Name normalization for researcher documents.

This module normalizes researcher names from multiple sources (ORCID, PubMed,
Semantic Scholar, OpenAlex) into a standardized top-level 'person' object
following ORCID's schema, with all variants collected in 'other_names'.

Source Priority (highest to lowest):
1. ORCID (most authoritative)
2. Semantic Scholar (most comprehensive author data)
3. PubMed
4. OpenAlex

If first/last names are not separated, uses NamSor API for splitting.
"""

from __future__ import annotations

import logging
from typing import Dict, Any, List, Optional, Set
from operations.namsor_client import NamSorClient

logger = logging.getLogger(__name__)


def extract_orcid_person(researcher: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Extract person data from ORCID.

    Args:
        researcher: Researcher document

    Returns:
        Person object in ORCID schema format, or None
    """
    orcid_data = researcher.get("orcid_data", {})
    if not orcid_data:
        return None

    person_data = orcid_data.get("person", {})
    if not person_data:
        return None

    name_obj = person_data.get("name", {})
    if not name_obj:
        return None

    # Safely extract primary name components
    given_names_obj = name_obj.get("given-names")
    given_names = given_names_obj.get("value") if isinstance(given_names_obj, dict) else None

    family_name_obj = name_obj.get("family-name")
    family_name = family_name_obj.get("value") if isinstance(family_name_obj, dict) else None

    credit_name_obj = name_obj.get("credit-name")
    credit_name = credit_name_obj.get("value") if isinstance(credit_name_obj, dict) else None

    if not family_name:
        return None

    # Build person object - only include non-None values
    name_dict = {"family-name": {"value": family_name}}
    if given_names:
        name_dict["given-names"] = {"value": given_names}
    if credit_name:
        name_dict["credit-name"] = {"value": credit_name}

    person = {
        "name": name_dict,
        "source": "orcid"
    }

    return person


def extract_pubmed_person(researcher: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Extract person data from PubMed.

    Args:
        researcher: Researcher document

    Returns:
        Person object in ORCID-like schema, or None
    """
    pubmed_data = researcher.get("pubmed", {})
    if not pubmed_data:
        return None

    first_name = pubmed_data.get("first_name")
    last_name = pubmed_data.get("last_name")
    full_name = pubmed_data.get("name")

    # Need at least last name or full name
    if not last_name and not full_name:
        return None

    # Build person object - only include non-None values
    name_dict = {}
    if first_name:
        name_dict["given-names"] = {"value": first_name}
    if last_name:
        name_dict["family-name"] = {"value": last_name}
    if full_name:
        name_dict["credit-name"] = {"value": full_name}

    person = {
        "name": name_dict,
        "source": "pubmed"
    }

    return person


def extract_semantic_scholar_person(researcher: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Extract person data from Semantic Scholar.

    Args:
        researcher: Researcher document

    Returns:
        Person object in ORCID-like schema, or None
    """
    ss_data = researcher.get("semantic_scholar", {})
    if not ss_data:
        return None

    name = ss_data.get("name")
    if not name:
        return None

    # Semantic Scholar only provides full name, not split
    person = {
        "name": {
            "credit-name": {"value": name}
        },
        "source": "semantic_scholar"
    }

    return person


def extract_openalex_person(researcher: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Extract person data from OpenAlex.

    Args:
        researcher: Researcher document

    Returns:
        Person object in ORCID-like schema, or None
    """
    oa_data = researcher.get("openalex", {})
    if not oa_data:
        return None

    # Try parsed longest name first
    parsed_name = oa_data.get("parsed_longest_name", {})
    if parsed_name:
        first_name = parsed_name.get("first")
        last_name = parsed_name.get("last")

        if first_name or last_name:
            # Build person object - only include non-None values
            name_dict = {}
            if first_name:
                name_dict["given-names"] = {"value": first_name}
            if last_name:
                name_dict["family-name"] = {"value": last_name}
            if oa_data.get("display_name"):
                name_dict["credit-name"] = {"value": oa_data["display_name"]}

            person = {
                "name": name_dict,
                "source": "openalex"
            }
            return person

    # Fall back to display_name
    display_name = oa_data.get("display_name") or oa_data.get("longest_name")
    if display_name:
        person = {
            "name": {
                "credit-name": {"value": display_name}
            },
            "source": "openalex"
        }
        return person

    return None


def split_name_with_namsor(
    full_name: str,
    country_code: Optional[str] = None,
    namsor_client: Optional[NamSorClient] = None
) -> Optional[Dict[str, str]]:
    """
    Split a full name into first and last names using NamSor API.

    Args:
        full_name: Full name to split
        country_code: Optional ISO 3166-1 alpha-2 country code
        namsor_client: Optional NamSor client (creates new one if not provided)

    Returns:
        Dict with 'given-names' and 'family-name' keys, or None
    """
    try:
        if namsor_client is None:
            try:
                namsor_client = NamSorClient()
            except ValueError as e:
                # API key not available
                logger.debug(f"NamSor client initialization failed: {e}")
                return None

        result = namsor_client.split_name(full_name, country_code)

        if result and result.first_name and result.last_name:
            return {
                "given-names": result.first_name,
                "family-name": result.last_name,
                "namsor_score": result.score
            }

    except Exception as e:
        logger.debug(f"NamSor name splitting failed for '{full_name}': {e}")

    return None


def collect_name_variants(researcher: Dict[str, Any]) -> Set[str]:
    """
    Collect all name variants from all sources.

    Args:
        researcher: Researcher document

    Returns:
        Set of unique name strings
    """
    variants = set()

    # Top-level name
    if researcher.get("name"):
        variants.add(researcher["name"])

    # ORCID other names
    orcid_data = researcher.get("orcid_data", {})
    if orcid_data:
        person = orcid_data.get("person", {})
        other_names = person.get("other-names", {}).get("other-name", [])
        for other_name in other_names:
            if isinstance(other_name, dict):
                content = other_name.get("content")
                if content:
                    variants.add(content)

    # OpenAlex names
    oa_data = researcher.get("openalex", {})
    if oa_data:
        if oa_data.get("display_name"):
            variants.add(oa_data["display_name"])
        if oa_data.get("longest_name"):
            variants.add(oa_data["longest_name"])

    # Semantic Scholar name
    ss_data = researcher.get("semantic_scholar", {})
    if ss_data and ss_data.get("name"):
        variants.add(ss_data["name"])

    # PubMed names
    pm_data = researcher.get("pubmed", {})
    if pm_data:
        if pm_data.get("name"):
            variants.add(pm_data["name"])
        # Construct full name from first + last if available
        if pm_data.get("first_name") and pm_data.get("last_name"):
            variants.add(f"{pm_data['first_name']} {pm_data['last_name']}")

    return variants


def normalize_researcher_name(
    researcher: Dict[str, Any],
    use_namsor: bool = True,
    namsor_client: Optional[NamSorClient] = None
) -> Dict[str, Any]:
    """
    Normalize researcher name from multiple sources into standardized person object.

    Priority:
    1. ORCID (highest authority)
    2. Semantic Scholar (most comprehensive)
    3. PubMed
    4. OpenAlex (lowest authority)

    Args:
        researcher: Researcher document
        use_namsor: Whether to use NamSor API for name splitting when needed
        namsor_client: Optional NamSor client to reuse

    Returns:
        Dict with 'person' and 'other_names' keys
    """
    # Try sources in priority order: ORCID → Semantic Scholar → PubMed → OpenAlex
    person = None

    person = extract_orcid_person(researcher)
    if person:
        logger.debug(f"Using ORCID name for {researcher.get('name')}")
    else:
        person = extract_semantic_scholar_person(researcher)
        if person:
            logger.debug(f"Using Semantic Scholar name for {researcher.get('name')}")
        else:
            person = extract_pubmed_person(researcher)
            if person:
                logger.debug(f"Using PubMed name for {researcher.get('name')}")
            else:
                person = extract_openalex_person(researcher)
                if person:
                    logger.debug(f"Using OpenAlex name for {researcher.get('name')}")

    if not person:
        logger.warning(f"No valid name data found for researcher: {researcher.get('_id')}")
        return {}

    # If we don't have separated first/last names, try to split with NamSor
    name_obj = person["name"]

    # Safely extract name components (handle None values)
    given_names_obj = name_obj.get("given-names")
    given_names = given_names_obj.get("value") if isinstance(given_names_obj, dict) else None

    family_name_obj = name_obj.get("family-name")
    family_name = family_name_obj.get("value") if isinstance(family_name_obj, dict) else None

    credit_name_obj = name_obj.get("credit-name")
    credit_name = credit_name_obj.get("value") if isinstance(credit_name_obj, dict) else None

    if use_namsor and (not given_names or not family_name) and credit_name:
        # Get country code from affiliations if available
        country_code = None
        if researcher.get("affiliation_country"):
            country_code = researcher["affiliation_country"]

        logger.info(f"Attempting NamSor split for: {credit_name}")
        split_result = split_name_with_namsor(credit_name, country_code, namsor_client)

        if split_result:
            # Update with split names
            if not given_names:
                name_obj["given-names"] = {"value": split_result["given-names"]}
            if not family_name:
                name_obj["family-name"] = {"value": split_result["family-name"]}

            # Add NamSor metadata
            person["namsor_split"] = {
                "score": split_result.get("namsor_score"),
                "original_name": credit_name
            }

    # Collect all name variants (excluding the primary name)
    all_variants = collect_name_variants(researcher)

    # Build canonical name from person object (safely handle None values)
    canonical_given_obj = name_obj.get("given-names")
    canonical_given = canonical_given_obj.get("value") if isinstance(canonical_given_obj, dict) else None

    canonical_family_obj = name_obj.get("family-name")
    canonical_family = canonical_family_obj.get("value") if isinstance(canonical_family_obj, dict) else None

    canonical_credit_obj = name_obj.get("credit-name")
    canonical_credit = canonical_credit_obj.get("value") if isinstance(canonical_credit_obj, dict) else None

    # Remove primary name from variants
    canonical_names = set()
    if canonical_credit:
        canonical_names.add(canonical_credit)
    if canonical_given and canonical_family:
        canonical_names.add(f"{canonical_given} {canonical_family}")

    other_names = [{"content": name} for name in (all_variants - canonical_names) if name]

    return {
        "person": person,
        "other_names": other_names
    }
