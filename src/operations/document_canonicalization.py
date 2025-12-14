"""
Document canonicalization: Merge multi-source enriched papers into canonical format.

This module implements the merge strategy for combining data from:
- Semantic Scholar (citations, fields of study, author profiles)
- PubMed (affiliations, contact info, MeSH terms)
- OpenAlex (topics, ROR IDs, funding, OA status)

Follows the merge philosophy:
1. Identity fields: Validate they match (DOI, PMID, title)
2. Consensus fields: Expect agreement, flag conflicts (year, author count)
3. Union fields: Combine all unique values (keywords, topics, MeSH)
4. Priority fields: One source is authoritative (abstract: PubMed > S2)
5. Source-specific fields: Only one source has it (hIndex from S2)
"""

import logging
import re
import hashlib
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
from collections import defaultdict

logger = logging.getLogger(__name__)


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def normalize_string(s: str) -> str:
    """Normalize string for comparison (lowercase, strip punctuation, collapse whitespace)."""
    if not s:
        return ""
    # Lowercase
    s = s.lower()
    # Remove punctuation
    s = re.sub(r'[^\w\s]', '', s)
    # Collapse whitespace
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def normalize_name(name: str) -> str:
    """Normalize author name for matching."""
    if not name:
        return ""
    # Remove periods, commas
    name = name.replace(".", "").replace(",", "")
    # Collapse whitespace
    name = re.sub(r'\s+', ' ', name).strip()
    return name.lower()


def extract_last_name(name: str) -> str:
    """Extract last name from full name."""
    if not name:
        return ""
    parts = name.strip().split()
    if len(parts) == 0:
        return ""
    # Usually last part is last name
    return parts[-1].lower()


def extract_first_initial(name: str) -> str:
    """Extract first initial from name."""
    if not name:
        return ""
    parts = name.strip().split()
    if len(parts) == 0:
        return ""
    return parts[0][0].lower() if parts[0] else ""


def generate_canonical_id(paper: Dict[str, Any]) -> str:
    """
    Generate a canonical ID for a paper.

    Priority order:
    1. Semantic Scholar paperId
    2. DOI (from any source)
    3. PMID (PubMed ID)
    4. Hash of normalized title

    Args:
        paper: Paper dict with various identifiers

    Returns:
        Canonical ID string
    """
    # 1. Try Semantic Scholar paperId
    if paper.get("paperId"):
        return paper["paperId"]

    # 2. Try DOI from various sources
    doi = None
    if paper.get("doi"):
        doi = paper["doi"]
    elif paper.get("semantic_scholar", {}).get("externalIds", {}).get("DOI"):
        doi = paper["semantic_scholar"]["externalIds"]["DOI"]
    elif paper.get("openalex", {}).get("doi"):
        doi = paper["openalex"]["doi"]
    elif paper.get("identifiers", {}).get("doi"):
        doi = paper["identifiers"]["doi"]

    if doi:
        # Normalize DOI: remove URL prefix if present
        doi = doi.replace("https://doi.org/", "").replace("http://doi.org/", "")
        return f"doi:{doi}"

    # 3. Try PMID
    pmid = None
    if paper.get("pmid"):
        pmid = paper["pmid"]
    elif paper.get("semantic_scholar", {}).get("externalIds", {}).get("PubMed"):
        pmid = paper["semantic_scholar"]["externalIds"]["PubMed"]
    elif paper.get("pubmed", {}).get("pmid"):
        pmid = paper["pubmed"]["pmid"]
    elif paper.get("identifiers", {}).get("pmid"):
        pmid = paper["identifiers"]["pmid"]

    if pmid:
        return f"pmid:{pmid}"

    # 4. Fallback: Generate hash from title
    title = None
    if paper.get("title"):
        title = paper["title"]
    elif paper.get("semantic_scholar", {}).get("title"):
        title = paper["semantic_scholar"]["title"]
    elif paper.get("openalex", {}).get("title"):
        title = paper["openalex"]["title"]
    elif paper.get("pubmed", {}).get("title"):
        title = paper["pubmed"]["title"]

    if title:
        # Normalize title and create hash
        normalized_title = normalize_string(title)
        title_hash = hashlib.md5(normalized_title.encode()).hexdigest()[:16]
        return f"title:{title_hash}"

    # 5. Last resort: Use searxng_url if available
    if paper.get("searxng_url"):
        url_hash = hashlib.md5(paper["searxng_url"].encode()).hexdigest()[:16]
        return f"url:{url_hash}"

    # This should never happen, but if it does, generate a random ID
    logger.warning("Paper has no identifiers at all, generating random canonical_id")
    import uuid
    return f"random:{uuid.uuid4().hex[:16]}"


def parse_date(date_str: str) -> Tuple[Optional[int], Optional[str], Optional[str]]:
    """
    Parse date string to (year, iso_date, precision).

    Args:
        date_str: Date in various formats

    Returns:
        (year, iso_date, precision) where precision is "year", "month", or "day"
    """
    if not date_str:
        return None, None, None

    # Handle "2025-Dec-09" format (PubMed)
    if re.match(r'\d{4}-[A-Za-z]{3}-\d{2}', date_str):
        try:
            dt = datetime.strptime(date_str, "%Y-%b-%d")
            return dt.year, dt.strftime("%Y-%m-%d"), "day"
        except:
            pass

    # Handle ISO formats
    if re.match(r'\d{4}-\d{2}-\d{2}', date_str):
        try:
            year = int(date_str[:4])
            return year, date_str, "day"
        except:
            pass

    if re.match(r'\d{4}-\d{2}', date_str):
        try:
            year = int(date_str[:4])
            return year, date_str, "month"
        except:
            pass

    if re.match(r'\d{4}', date_str):
        try:
            year = int(date_str)
            return year, date_str, "year"
        except:
            pass

    return None, None, None


# =============================================================================
# AUTHOR MERGING
# =============================================================================

def calculate_author_match_score(
    author_s2: Dict[str, Any],
    author_pm: Dict[str, Any],
    author_oa: Dict[str, Any],
) -> Tuple[float, List[str]]:
    """
    Calculate confidence score for author matching across sources.

    Args:
        author_s2: Author from Semantic Scholar
        author_pm: Author from PubMed
        author_oa: Author from OpenAlex

    Returns:
        (confidence_score, match_signals) where confidence is 0.0-1.0
    """
    score = 0.0
    signals = []

    # Strong signals
    # ORCID match (strongest signal)
    orcid_s2 = author_s2.get("semantic_scholar", {}).get("externalIds", {}).get("ORCID") if author_s2 else None
    orcid_oa = author_oa.get("orcid") if author_oa else None

    if orcid_s2 and orcid_oa and orcid_s2 == orcid_oa:
        score += 1.0
        signals.append("orcid_match")

    # Exact name match (after normalization)
    name_s2 = normalize_name(author_s2.get("name", "")) if author_s2 else ""
    name_pm = normalize_name(author_pm.get("name", "")) if author_pm else ""
    name_oa = normalize_name(author_oa.get("display_name", "")) if author_oa else ""

    exact_matches = 0
    if name_s2 and name_pm and name_s2 == name_pm:
        exact_matches += 1
    if name_s2 and name_oa and name_s2 == name_oa:
        exact_matches += 1
    if name_pm and name_oa and name_pm == name_oa:
        exact_matches += 1

    if exact_matches >= 2:
        score += 0.8
        signals.append("name_exact")
    elif exact_matches == 1:
        score += 0.4
        signals.append("name_partial")

    # Medium signals
    # Last name + first initial match
    last_s2 = extract_last_name(author_s2.get("name", "")) if author_s2 else ""
    last_pm = extract_last_name(author_pm.get("name", "")) if author_pm else ""
    last_oa = extract_last_name(author_oa.get("display_name", "")) if author_oa else ""

    first_init_s2 = extract_first_initial(author_s2.get("name", "")) if author_s2 else ""
    first_init_pm = extract_first_initial(author_pm.get("name", "")) if author_pm else ""
    first_init_oa = extract_first_initial(author_oa.get("display_name", "")) if author_oa else ""

    last_matches = 0
    init_matches = 0

    if last_s2 and last_pm and last_s2 == last_pm:
        last_matches += 1
    if last_s2 and last_oa and last_s2 == last_oa:
        last_matches += 1
    if last_pm and last_oa and last_pm == last_oa:
        last_matches += 1

    if first_init_s2 and first_init_pm and first_init_s2 == first_init_pm:
        init_matches += 1
    if first_init_s2 and first_init_oa and first_init_s2 == first_init_oa:
        init_matches += 1
    if first_init_pm and first_init_oa and first_init_pm == first_init_oa:
        init_matches += 1

    if last_matches >= 2 and init_matches >= 2:
        score += 0.5
        signals.append("last_name_initial")

    # Determine confidence level
    if score >= 0.8:
        confidence = "high"
    elif score >= 0.4:
        confidence = "medium"
    else:
        confidence = "low"

    return score, signals


def merge_authors(
    s2_authors: List[Dict[str, Any]],
    pm_authors: List[Dict[str, Any]],
    oa_authorships: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Merge author lists from all sources using positional matching + confidence scoring.

    Args:
        s2_authors: Authors from Semantic Scholar
        pm_authors: Authors from PubMed
        oa_authorships: Authorships from OpenAlex

    Returns:
        (merged_authors, merge_details) where merge_details documents the matching process
    """
    # Validate array lengths
    lengths = {
        "semantic_scholar": len(s2_authors),
        "pubmed": len(pm_authors),
        "openalex": len(oa_authorships),
    }

    max_length = max(lengths.values())
    merge_details = []

    # Warn if lengths differ significantly
    non_zero_lengths = [l for l in lengths.values() if l > 0]
    if non_zero_lengths and (max(lengths.values()) - min(non_zero_lengths) > 2):
        logger.warning(
            f"Author list lengths differ significantly: S2={lengths['semantic_scholar']}, "
            f"PM={lengths['pubmed']}, OA={lengths['openalex']}"
        )

    merged_authors = []

    # Positional matching
    for position in range(max_length):
        author_s2 = s2_authors[position] if position < len(s2_authors) else None
        author_pm = pm_authors[position] if position < len(pm_authors) else None
        author_oa_ship = oa_authorships[position] if position < len(oa_authorships) else None
        author_oa = author_oa_ship.get("author") if author_oa_ship else None

        # Calculate match confidence
        score, signals = calculate_author_match_score(author_s2, author_pm, author_oa)

        # Determine confidence level
        if score >= 0.8:
            confidence = "high"
        elif score >= 0.4:
            confidence = "medium"
        else:
            confidence = "low"

        # Build merged author object
        merged_author = {
            "position": position,
            "author_position": author_oa_ship.get("author_position") if author_oa_ship else None,
            "is_corresponding": author_oa_ship.get("is_corresponding", False) if author_oa_ship else False,
        }

        # Name (prefer most complete)
        names = []
        if author_s2:
            names.append(author_s2.get("name"))
        if author_pm:
            names.append(author_pm.get("name"))
        if author_oa:
            names.append(author_oa.get("display_name"))

        names = [n for n in names if n]
        if names:
            # Pick longest as canonical
            merged_author["name"] = max(names, key=len)
            if len(set(names)) > 1:
                merged_author["name_variants"] = list(set(names))

        # Identifiers
        merged_author["identifiers"] = {}
        if author_oa and author_oa.get("orcid"):
            merged_author["identifiers"]["orcid"] = author_oa["orcid"]
        if author_s2 and author_s2.get("authorId"):
            merged_author["identifiers"]["semantic_scholar_id"] = author_s2["authorId"]
        if author_oa and author_oa.get("id"):
            merged_author["identifiers"]["openalex_id"] = author_oa["id"]

        # Affiliations (union from all sources)
        merged_author["affiliations"] = []

        if author_pm and author_pm.get("affiliations"):
            for aff in author_pm["affiliations"]:
                merged_author["affiliations"].append({
                    "name": aff,
                    "source": "pubmed",
                })

        if author_oa_ship and author_oa_ship.get("institutions"):
            for inst in author_oa_ship["institutions"]:
                merged_author["affiliations"].append({
                    "name": inst.get("display_name"),
                    "institution": inst.get("display_name"),
                    "country": inst.get("country_code"),
                    "ror_id": inst.get("ror"),
                    "source": "openalex",
                })

        # Contact info (from PubMed or email extraction)
        # Priority: 1) Email extraction (from S2 author), 2) PubMed emails
        if author_s2 and author_s2.get("email"):
            merged_author["email"] = author_s2["email"]
            # Preserve email extraction metadata
            if author_s2.get("email_confidence"):
                merged_author["email_confidence"] = author_s2["email_confidence"]
            if author_s2.get("email_match_method"):
                merged_author["email_match_method"] = author_s2["email_match_method"]
        elif author_pm and author_pm.get("emails"):
            merged_author["email"] = author_pm["emails"][0]
            merged_author["email_source"] = "pubmed"

        # Metrics (from Semantic Scholar)
        if author_s2 and author_s2.get("semantic_scholar"):
            s2_data = author_s2["semantic_scholar"]
            merged_author["metrics"] = {
                "h_index": s2_data.get("hIndex"),
                "paper_count": s2_data.get("paperCount"),
                "citation_count": s2_data.get("citationCount"),
            }

        # Merge metadata
        merged_author["merge_confidence"] = confidence
        merged_author["merge_signals"] = signals

        merged_authors.append(merged_author)

        # Track merge details
        sources_matched = []
        if author_s2:
            sources_matched.append("semantic_scholar")
        if author_pm:
            sources_matched.append("pubmed")
        if author_oa:
            sources_matched.append("openalex")

        merge_details.append({
            "position": position,
            "sources_matched": sources_matched,
            "confidence": confidence,
            "signals": signals,
        })

    return merged_authors, merge_details


# =============================================================================
# FIELD MERGING STRATEGIES
# =============================================================================

def merge_identifiers(paper: Dict[str, Any]) -> Dict[str, str]:
    """Extract and validate identifiers from all sources."""
    identifiers = {}

    # DOI (validate they match)
    # Note: DOIs are case-insensitive, so normalize to lowercase
    dois = []
    if paper.get("semantic_scholar", {}).get("externalIds", {}).get("DOI"):
        doi = paper["semantic_scholar"]["externalIds"]["DOI"]
        dois.append(doi.lower() if doi else None)
    if paper.get("pubmed", {}).get("doi"):
        doi = paper["pubmed"]["doi"]
        dois.append(doi.lower() if doi else None)
    if paper.get("openalex", {}).get("doi"):
        # Normalize OpenAlex DOI (remove https://doi.org/ prefix and lowercase)
        doi = paper["openalex"]["doi"].replace("https://doi.org/", "")
        dois.append(doi.lower() if doi else None)

    # Remove None values
    dois = [d for d in dois if d]

    # Check for conflicts (after normalization)
    unique_dois = list(set(dois))
    if len(unique_dois) > 1:
        logger.warning(f"DOI conflict: {unique_dois}")

    identifiers["doi"] = unique_dois[0] if unique_dois else None

    # PMID
    pmid = (
        paper.get("identifiers", {}).get("pmid") or
        paper.get("pubmed", {}).get("pmid") or
        paper.get("semantic_scholar", {}).get("externalIds", {}).get("PubMed")
    )
    identifiers["pmid"] = str(pmid) if pmid else None

    # PMC ID
    pmcid = (
        paper.get("identifiers", {}).get("pmcid") or
        paper.get("pubmed", {}).get("pmc_id") or
        paper.get("semantic_scholar", {}).get("externalIds", {}).get("PubMedCentral")
    )
    identifiers["pmcid"] = str(pmcid) if pmcid else None

    # ArXiv
    arxiv = (
        paper.get("identifiers", {}).get("arxiv") or
        paper.get("semantic_scholar", {}).get("externalIds", {}).get("ArXiv")
    )
    identifiers["arxiv"] = str(arxiv) if arxiv else None

    # Semantic Scholar
    identifiers["semantic_scholar_id"] = paper.get("semantic_scholar", {}).get("paperId")
    identifiers["semantic_scholar_corpus_id"] = paper.get("semantic_scholar", {}).get("corpusId")

    # OpenAlex
    identifiers["openalex_id"] = paper.get("openalex", {}).get("id")

    return identifiers


def merge_title(paper: Dict[str, Any]) -> Tuple[str, List[str], List[Dict[str, Any]]]:
    """
    Merge titles from all sources, detect conflicts.

    Returns:
        (canonical_title, variants, conflicts)
    """
    titles = {}

    if paper.get("semantic_scholar", {}).get("title"):
        titles["semantic_scholar"] = paper["semantic_scholar"]["title"]
    if paper.get("pubmed", {}).get("title"):
        titles["pubmed"] = paper["pubmed"]["title"]
    if paper.get("openalex", {}).get("title"):
        titles["openalex"] = paper["openalex"]["title"]
    if paper.get("searxng_title"):
        titles["searxng"] = paper["searxng_title"]

    if not titles:
        return None, [], []

    # Normalize and compare
    normalized = {source: normalize_string(title) for source, title in titles.items()}

    # Find conflicts
    unique_normalized = set(normalized.values())
    conflicts = []

    if len(unique_normalized) > 1:
        conflicts.append({
            "field": "title",
            "values": titles,
            "resolution": "prefer_longest",
        })
        logger.debug(f"Title variants detected: {list(titles.values())}")

    # Pick canonical (prefer PubMed for biomedical, or longest)
    if "pubmed" in titles:
        canonical = titles["pubmed"]
    else:
        canonical = max(titles.values(), key=len)

    variants = [t for t in titles.values() if t != canonical]

    return canonical, variants, conflicts


def merge_abstract(paper: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """
    Merge abstracts with priority: PubMed > Semantic Scholar > OpenAlex.

    Returns:
        (abstract, source)
    """
    # Priority: PubMed > S2 > OpenAlex
    if paper.get("pubmed", {}).get("abstract"):
        return paper["pubmed"]["abstract"], "pubmed"
    elif paper.get("semantic_scholar", {}).get("abstract"):
        return paper["semantic_scholar"]["abstract"], "semantic_scholar"
    # OpenAlex uses inverted index format, skip for now
    return None, None


def merge_publication_date(paper: Dict[str, Any]) -> Tuple[Optional[int], Optional[str], Optional[str], List[Dict[str, Any]]]:
    """
    Merge publication dates from all sources.

    Returns:
        (year, iso_date, precision, conflicts)
    """
    dates = {}

    # PubMed
    pm_date = paper.get("pubmed", {}).get("publication_date")
    if pm_date:
        year, iso_date, precision = parse_date(pm_date)
        if year:
            dates["pubmed"] = (year, iso_date, precision)

    # Semantic Scholar
    s2_year = paper.get("semantic_scholar", {}).get("year")
    s2_date = paper.get("semantic_scholar", {}).get("publicationDate")
    if s2_date:
        year, iso_date, precision = parse_date(s2_date)
        if year:
            dates["semantic_scholar"] = (year, iso_date, precision)
    elif s2_year:
        dates["semantic_scholar"] = (s2_year, str(s2_year), "year")

    # OpenAlex
    oa_year = paper.get("openalex", {}).get("publication_year")
    oa_date = paper.get("openalex", {}).get("publication_date")
    if oa_date:
        year, iso_date, precision = parse_date(oa_date)
        if year:
            dates["openalex"] = (year, iso_date, precision)
    elif oa_year:
        dates["openalex"] = (oa_year, str(oa_year), "year")

    if not dates:
        return None, None, None, []

    # Check for year conflicts
    years = {source: data[0] for source, data in dates.items()}
    unique_years = set(years.values())

    conflicts = []
    if len(unique_years) > 1:
        conflicts.append({
            "field": "publication_year",
            "values": years,
            "resolution": "most_precise",
        })
        logger.warning(f"Publication year conflict: {years}")

    # Use most precise date
    sorted_dates = sorted(dates.items(), key=lambda x: {"day": 3, "month": 2, "year": 1}.get(x[1][2], 0), reverse=True)
    best_source, (year, iso_date, precision) = sorted_dates[0]

    return year, iso_date, precision, conflicts


def merge_classification(paper: Dict[str, Any]) -> Dict[str, Any]:
    """Merge all classification data (topics, keywords, MeSH, fields of study)."""
    classification = {}

    # OpenAlex topics (hierarchical)
    if paper.get("openalex", {}).get("topics"):
        classification["topics"] = paper["openalex"]["topics"]
    if paper.get("openalex", {}).get("primary_topic"):
        classification["primary_topic"] = paper["openalex"]["primary_topic"]

    # Semantic Scholar fields of study
    if paper.get("semantic_scholar", {}).get("s2FieldsOfStudy"):
        classification["fields_of_study"] = paper["semantic_scholar"]["s2FieldsOfStudy"]

    # Keywords (union from OpenAlex + S2)
    keywords = []
    if paper.get("openalex", {}).get("keywords"):
        for kw in paper["openalex"]["keywords"]:
            keywords.append({
                "term": kw.get("keyword"),
                "source": "openalex",
                "score": kw.get("score"),
                "id": kw.get("id"),
            })

    # Deduplicate
    seen = set()
    unique_keywords = []
    for kw in keywords:
        normalized = normalize_string(kw["term"])
        if normalized and normalized not in seen:
            seen.add(normalized)
            unique_keywords.append(kw)

    if unique_keywords:
        classification["keywords"] = unique_keywords

    # MeSH terms (from PubMed, but OpenAlex also has them)
    mesh_terms = paper.get("openalex", {}).get("mesh", [])
    if mesh_terms:
        classification["mesh_terms"] = mesh_terms

    # OpenAlex concepts (legacy)
    if paper.get("openalex", {}).get("concepts"):
        classification["concepts"] = paper["openalex"]["concepts"]

    # SDGs
    if paper.get("openalex", {}).get("sustainable_development_goals"):
        classification["sdgs"] = paper["openalex"]["sustainable_development_goals"]

    return classification


def _check_for_severe_conflicts(canonical: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Check if canonical paper has severe conflicts requiring manual resolution.

    Severe conflicts include:
    - Multiple different DOIs
    - Publication year differs by >1 year
    - Significantly different author counts (>30% difference)

    Args:
        canonical: Canonicalized paper document

    Returns:
        List of severe conflict descriptions, empty if no severe conflicts
    """
    severe_conflicts = []

    # Check for DOI conflicts (multiple different DOIs is severe)
    doi_variants = canonical.get("identifiers", {}).get("doi_variants", [])
    if len(doi_variants) > 1:
        severe_conflicts.append({
            "field": "doi",
            "type": "multiple_values",
            "values": doi_variants,
            "reason": "Paper has multiple different DOIs from different sources"
        })

    # Check for publication year conflicts (>1 year difference)
    year_conflicts = [c for c in canonical.get("merge_metadata", {}).get("conflicts", [])
                      if c.get("field") == "publication_year"]
    if year_conflicts:
        years = year_conflicts[0].get("values", {})
        year_values = [y for y in years.values() if y]
        if year_values and (max(year_values) - min(year_values) > 1):
            severe_conflicts.append({
                "field": "publication_year",
                "type": "value_mismatch",
                "values": years,
                "reason": f"Publication year differs by {max(year_values) - min(year_values)} years"
            })

    # Check for significant author count discrepancies (>30% difference)
    author_merge = canonical.get("merge_metadata", {}).get("author_merge_details", [])
    if author_merge:
        # Extract author counts from source data (safely handle missing data)
        author_counts = {}
        source_data = canonical.get("source_data") or {}

        s2_data = source_data.get("semantic_scholar") or {}
        pm_data = source_data.get("pubmed") or {}
        oa_data = source_data.get("openalex") or {}

        if s2_data.get("authors"):
            author_counts["semantic_scholar"] = len(s2_data["authors"])
        if pm_data.get("authors"):
            author_counts["pubmed"] = len(pm_data["authors"])
        if oa_data.get("authorships"):
            author_counts["openalex"] = len(oa_data["authorships"])

        if author_counts:
            counts = [c for c in author_counts.values() if c > 0]
            if counts and len(counts) > 1:
                max_count = max(counts)
                min_count = min(counts)
                if max_count > 0 and (max_count - min_count) / max_count > 0.3:
                    severe_conflicts.append({
                        "field": "authors",
                        "type": "count_mismatch",
                        "values": author_counts,
                        "reason": f"Author counts differ significantly: {author_counts}"
                    })

    return severe_conflicts


def canonicalize_paper(paper: Dict[str, Any]) -> Dict[str, Any]:
    """
    Canonicalize a multi-source enriched paper into the unified schema.

    Args:
        paper: Paper with semantic_scholar, pubmed, openalex data

    Returns:
        Canonical paper document
    """
    canonical = {
        "_id": paper.get("_id"),
        "canonical_id": generate_canonical_id(paper),
        "enrichment": {
            "sources": paper.get("enrichment_sources", []),
            "fetched_at": {},
            "merged_at": datetime.utcnow(),
        },
        "merge_metadata": {
            "conflicts": [],
            "warnings": [],
        },
    }

    # Identifiers
    canonical["identifiers"] = merge_identifiers(paper)

    # URLs
    canonical["urls"] = {
        "semantic_scholar": paper.get("semantic_scholar", {}).get("url"),
        "pubmed": paper.get("identifiers", {}).get("url"),
        "openalex": paper.get("openalex", {}).get("id"),
        "pdf": (
            paper.get("openalex", {}).get("open_access", {}).get("oa_url") or
            paper.get("semantic_scholar", {}).get("openAccessPdf", {}).get("url")
        ),
    }

    # Title
    title, title_variants, title_conflicts = merge_title(paper)
    canonical["title"] = title
    if title_variants:
        canonical["title_variants"] = title_variants
    canonical["merge_metadata"]["conflicts"].extend(title_conflicts)

    # Abstract
    abstract, abstract_source = merge_abstract(paper)
    canonical["abstract"] = abstract
    canonical["abstract_source"] = abstract_source

    # TLDR (S2 only)
    tldr = paper.get("semantic_scholar", {}).get("tldr", {})
    if tldr and tldr.get("text"):
        canonical["tldr"] = tldr["text"]

    # Language (OpenAlex)
    canonical["language"] = paper.get("openalex", {}).get("language")

    # Authors
    s2_authors = paper.get("authors", [])
    pm_authors = paper.get("pubmed", {}).get("authors", [])
    oa_authorships = paper.get("openalex", {}).get("authorships", [])

    merged_authors, merge_details = merge_authors(s2_authors, pm_authors, oa_authorships)
    canonical["authors"] = merged_authors
    canonical["author_count"] = len(merged_authors)
    canonical["merge_metadata"]["author_merge_details"] = merge_details

    # Publication details
    year, iso_date, precision, date_conflicts = merge_publication_date(paper)
    canonical["publication"] = {
        "year": year,
        "date": iso_date,
        "date_precision": precision,
    }
    canonical["merge_metadata"]["conflicts"].extend(date_conflicts)

    # Journal/Venue
    journal_names = []
    if paper.get("pubmed", {}).get("journal"):
        journal_names.append(paper["pubmed"]["journal"])
    if paper.get("semantic_scholar", {}).get("venue"):
        journal_names.append(paper["semantic_scholar"]["venue"])

    # Handle OpenAlex source (can be None)
    oa_primary_location = paper.get("openalex", {}).get("primary_location", {})
    oa_source = oa_primary_location.get("source") if oa_primary_location else None
    if oa_source and oa_source.get("display_name"):
        journal_names.append(oa_source["display_name"])

    if journal_names:
        canonical["publication"]["journal"] = journal_names[0]
        if len(set(journal_names)) > 1:
            canonical["publication"]["journal_variants"] = list(set(journal_names))

    # Biblio
    oa_biblio = paper.get("openalex", {}).get("biblio", {})
    canonical["publication"]["volume"] = oa_biblio.get("volume")
    canonical["publication"]["issue"] = oa_biblio.get("issue")
    canonical["publication"]["first_page"] = oa_biblio.get("first_page")
    canonical["publication"]["last_page"] = oa_biblio.get("last_page")

    # Publication types
    types = []
    if paper.get("openalex", {}).get("type"):
        types.append(paper["openalex"]["type"])
    if paper.get("semantic_scholar", {}).get("publicationTypes"):
        types.extend(paper["semantic_scholar"]["publicationTypes"])
    canonical["publication"]["types"] = list(set(types))

    # Classification
    canonical["classification"] = merge_classification(paper)

    # Open Access
    oa_info = paper.get("openalex", {}).get("open_access", {})
    canonical["open_access"] = {
        "is_oa": oa_info.get("is_oa", False),
        "status": oa_info.get("oa_status"),
        "pdf_url": oa_info.get("oa_url"),
        "pdf_source": "openalex" if oa_info.get("oa_url") else None,
    }

    # Locations (OpenAlex)
    if paper.get("openalex", {}).get("locations"):
        canonical["open_access"]["locations"] = paper["openalex"]["locations"]

    # Metrics (source-attributed)
    canonical["metrics"] = {
        "semantic_scholar": {
            "citation_count": paper.get("semantic_scholar", {}).get("citationCount"),
            "influential_citation_count": paper.get("semantic_scholar", {}).get("influentialCitationCount"),
            "reference_count": paper.get("semantic_scholar", {}).get("referenceCount"),
        },
        "openalex": {
            "cited_by_count": paper.get("openalex", {}).get("cited_by_count"),
            "fwci": paper.get("openalex", {}).get("fwci"),
            # Handle citation_normalized_percentile (can be None)
            "citation_normalized_percentile": (
                paper.get("openalex", {}).get("citation_normalized_percentile").get("value")
                if paper.get("openalex", {}).get("citation_normalized_percentile")
                else None
            ),
            "is_in_top_1_percent": (
                paper.get("openalex", {}).get("citation_normalized_percentile").get("is_in_top_1_percent")
                if paper.get("openalex", {}).get("citation_normalized_percentile")
                else None
            ),
            "is_in_top_10_percent": (
                paper.get("openalex", {}).get("citation_normalized_percentile").get("is_in_top_10_percent")
                if paper.get("openalex", {}).get("citation_normalized_percentile")
                else None
            ),
        },
    }

    # References
    canonical["references"] = {
        "count": paper.get("semantic_scholar", {}).get("referenceCount"),
        "referenced_works": paper.get("openalex", {}).get("referenced_works", []),
    }
    canonical["related_works"] = paper.get("openalex", {}).get("related_works", [])

    # Funding (OpenAlex)
    if paper.get("openalex", {}).get("funders"):
        canonical["funding"] = {
            "funders": paper["openalex"]["funders"],
            "awards": paper.get("openalex", {}).get("awards", []),
        }

    # Status flags
    canonical["status"] = {
        "is_retracted": paper.get("openalex", {}).get("is_retracted", False),
        "is_paratext": paper.get("openalex", {}).get("is_paratext"),
    }

    # Preserve raw source data for reference
    canonical["source_data"] = {
        "pubmed": paper.get("pubmed"),
        "semantic_scholar": paper.get("semantic_scholar"),
        "openalex": paper.get("openalex"),
    }

    # Preserve email extraction data (from PDF processing)
    if paper.get("email_extraction"):
        canonical["email_extraction"] = paper["email_extraction"]

    # Preserve PDF metadata
    if paper.get("pdf_filepath"):
        canonical["pdf_metadata"] = {
            "filepath": paper.get("pdf_filepath"),
            "downloaded_at": paper.get("pdf_downloaded_at"),
            "download_method": paper.get("pdf_download_method"),
        }

    # Check for severe conflicts that require manual resolution
    severe_conflicts = _check_for_severe_conflicts(canonical)
    if severe_conflicts:
        canonical["merge_status"] = "conflict"
        canonical["canonical_conflict"] = {
            "type": "multi_source_conflict",
            "severity": "high",
            "conflicts": severe_conflicts,
            "detected_at": datetime.utcnow(),
        }
        logger.info(f"Paper {canonical['canonical_id']} marked for conflict resolution: {len(severe_conflicts)} severe conflicts")

    return canonical


def canonicalize_papers(papers: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """
    Canonicalize a batch of enriched papers.

    Args:
        papers: List of enriched papers

    Returns:
        (canonical_papers, stats)
    """
    canonical_papers = []
    stats = {
        "total": len(papers),
        "canonicalized": 0,
        "errors": 0,
        "conflicts_detected": 0,
    }

    for paper in papers:
        try:
            canonical = canonicalize_paper(paper)
            canonical_papers.append(canonical)
            stats["canonicalized"] += 1

            if canonical["merge_metadata"]["conflicts"]:
                stats["conflicts_detected"] += 1

        except Exception as e:
            logger.error(f"Error canonicalizing paper {paper.get('paperId')}: {e}", exc_info=True)
            stats["errors"] += 1

    logger.info(
        f"Canonicalized {stats['canonicalized']}/{stats['total']} papers "
        f"({stats['conflicts_detected']} with conflicts)"
    )

    return canonical_papers, stats
