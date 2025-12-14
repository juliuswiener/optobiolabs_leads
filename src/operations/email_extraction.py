"""
Email extraction from PDFs and author matching.

This module extracts email addresses from downloaded PDFs and matches them
to paper authors using similarity scoring. Uncertain matches are flagged
as conflicts for manual resolution.

Also includes optogenetics keyword detection for identifying relevant papers.
"""

import re
import logging
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional, Set
from difflib import SequenceMatcher

logger = logging.getLogger(__name__)

# Suppress verbose PDF parsing warnings from pdfminer
logging.getLogger("pdfminer").setLevel(logging.ERROR)
logging.getLogger("pdfplumber").setLevel(logging.ERROR)


# Optogenetics keyword categories
OPTOGENETICS_TOOLS = [
    r'\bChR2\b',
    r'\bchannelrhodopsin[-\s]?2?\b',
    r'\bChR2\(H134R\)\b',
    r'\bChronos\b',
    r'\bChrimson\b',
    r'\bChrimsonR\b',
    r'\bReaChR\b',
    r'\bC1V1\b',
    r'\bNpHR\b',
    r'\bhalorhodopsin\b',
    r'\bArch\b',
    r'\bArchT\b',
    r'\barchaerhodopsin\b',
    r'\bGtACR1?\b',
    r'\bGtACR2?\b',
    r'\banion\s+channelrhodopsin\b',
    r'\bcation\s+channelrhodopsin\b',
]

OPTOGENETICS_METHODS = [
    r'\boptogenetic\w*\b',
    r'\bphotostimulation\b',
    r'\bphoto\s+stimulation\b',
    r'\blight\s+stimulation\b',
    r'\blight[-\s]induced\b',
    r'\blaser\b',
    r'\bLED\b',
    r'\blight\s+delivery\b',
    r'\boptical\s+fiber\b',
    r'\bfiber\s+optic\b',
    r'\bfiber\s+cannula\b',
    r'\boptrode\b',
    r'\b473\s*nm\b',
    r'\b488\s*nm\b',
    r'\b532\s*nm\b',
    r'\b561\s*nm\b',
    r'\b590\s*nm\b',
    r'\b625\s*nm\b',
    r'\b635\s*nm\b',
    r'\bblue\s+light\b',
    r'\bgreen\s+light\b',
    r'\bred\s+light\b',
]

BIOLOGICAL_CONTEXT = [
    r'\bneuron\w*\b',
    r'\bneural\b',
    r'\bneuronal\b',
    r'\bbrain\b',
    r'\bcortex\b',
    r'\bcell\w*\b',
    r'\btissue\b',
    r'\bcircuit\b',
    r'\bsynaptic\b',
]

EXCLUSION_KEYWORDS = [
    r'\bDREADD\b',
    r'\bchemogenetic\w*\b',
    r'\bhM3Dq\b',
    r'\bhM4Di\b',
    r'\bCNO\b',
    r'\bphotobiomodulation\b',
    r'\blow[-\s]level\s+laser\b',
]


def extract_text_from_pdf(pdf_path: Path) -> str:
    """
    Extract text from a PDF file.

    Tries multiple PDF libraries in order of preference:
    1. pdfplumber (best text extraction)
    2. PyPDF2 (fallback)
    3. pypdf (fallback)

    Args:
        pdf_path: Path to PDF file

    Returns:
        Extracted text as string

    Raises:
        ImportError: If no PDF library is available
        Exception: If PDF reading fails
    """
    text = ""

    # Try pdfplumber first (best quality)
    try:
        import pdfplumber

        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        if text.strip():  # Only return if we got actual text
            return text
    except ImportError:
        pass
    except Exception as e:
        # Handle PDF parsing errors (color space, encryption, corruption)
        logger.debug(f"pdfplumber failed on {pdf_path}: {e}")
        pass

    # Try PyPDF2
    try:
        from PyPDF2 import PdfReader

        reader = PdfReader(pdf_path)
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        if text.strip():
            return text
    except ImportError:
        pass
    except Exception as e:
        logger.debug(f"PyPDF2 failed on {pdf_path}: {e}")
        pass

    # Try pypdf
    try:
        from pypdf import PdfReader

        reader = PdfReader(pdf_path)
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        if text.strip():
            return text
    except ImportError:
        pass
    except Exception as e:
        logger.debug(f"pypdf failed on {pdf_path}: {e}")
        pass

    # If we got here, either no library is installed or all failed to parse the PDF
    if not text.strip():
        raise Exception(
            f"Failed to extract text from PDF: {pdf_path}. "
            "All PDF libraries (pdfplumber, PyPDF2, pypdf) failed. "
            "PDF may be corrupted, encrypted, or use unsupported features."
        )

    return text


def extract_emails_from_text(text: str) -> List[str]:
    """
    Extract email addresses from text using regex.

    Args:
        text: Text to search for emails

    Returns:
        List of unique email addresses found (lowercased)
    """
    # Comprehensive email regex pattern
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'

    emails = re.findall(email_pattern, text)

    # Remove duplicates and normalize to lowercase
    seen = set()
    unique_emails = []
    for email in emails:
        email_lower = email.lower()
        if email_lower not in seen:
            seen.add(email_lower)
            unique_emails.append(email_lower)

    # Filter out generic/institutional emails
    filtered_emails = [
        e for e in unique_emails
        if not any(
            e.startswith(prefix)
            for prefix in ("info@", "contact@", "admin@", "support@", "editor@", "office@")
        )
    ]

    return filtered_emails


def search_optogenetics_keywords(text: str) -> Dict[str, Any]:
    """
    Search PDF text for optogenetics-related keywords.

    Boolean logic:
    (TOOLS) AND (METHODS) AND (BIOLOGICAL_CONTEXT) NOT (EXCLUSION)

    Args:
        text: Text extracted from PDF

    Returns:
        Dict with:
            - is_optogenetics_related: bool
            - tools_found: List of matched tool keywords
            - methods_found: List of matched method keywords
            - context_found: List of matched biological context keywords
            - exclusions_found: List of matched exclusion keywords
            - match_summary: Human-readable summary
    """
    if not text:
        return {
            "is_optogenetics_related": False,
            "tools_found": [],
            "methods_found": [],
            "context_found": [],
            "exclusions_found": [],
            "match_summary": "No text to analyze"
        }

    # Case-insensitive search
    text_lower = text.lower()

    # Search for tools
    tools_found = []
    for pattern in OPTOGENETICS_TOOLS:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            # Deduplicate and add
            unique_matches = list(set(m for m in matches))
            tools_found.extend(unique_matches)

    # Search for methods
    methods_found = []
    for pattern in OPTOGENETICS_METHODS:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            unique_matches = list(set(m for m in matches))
            methods_found.extend(unique_matches)

    # Search for biological context
    context_found = []
    for pattern in BIOLOGICAL_CONTEXT:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            unique_matches = list(set(m for m in matches))
            context_found.extend(unique_matches)

    # Search for exclusion keywords
    exclusions_found = []
    for pattern in EXCLUSION_KEYWORDS:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            unique_matches = list(set(m for m in matches))
            exclusions_found.extend(unique_matches)

    # Apply boolean logic: (TOOLS AND METHODS AND CONTEXT) NOT EXCLUSIONS
    has_tools = len(tools_found) > 0
    has_methods = len(methods_found) > 0
    has_context = len(context_found) > 0
    has_exclusions = len(exclusions_found) > 0

    # Match if all three categories present AND no exclusions
    is_optogenetics_related = has_tools and has_methods and has_context and not has_exclusions

    # Build summary
    if is_optogenetics_related:
        match_summary = f"Optogenetics paper: Found {len(tools_found)} tool(s), {len(methods_found)} method(s), {len(context_found)} context keyword(s)"
    elif has_exclusions:
        match_summary = f"Excluded: Found exclusion keywords ({', '.join(exclusions_found[:3])})"
    elif not has_tools:
        match_summary = "Not optogenetics: No optogenetic tools mentioned"
    elif not has_methods:
        match_summary = "Not optogenetics: No optogenetic methods mentioned"
    elif not has_context:
        match_summary = "Not optogenetics: No biological context mentioned"
    else:
        match_summary = "Not optogenetics"

    # Deduplicate and limit results (keep top 10 of each)
    tools_found = list(set(tools_found))[:10]
    methods_found = list(set(methods_found))[:10]
    context_found = list(set(context_found))[:10]
    exclusions_found = list(set(exclusions_found))[:10]

    return {
        "is_optogenetics_related": is_optogenetics_related,
        "tools_found": tools_found,
        "methods_found": methods_found,
        "context_found": context_found,
        "exclusions_found": exclusions_found,
        "match_summary": match_summary
    }


def extract_emails_from_pdf(pdf_path: str) -> Dict[str, Any]:
    """
    Extract emails from a PDF file.

    Args:
        pdf_path: Path to PDF file (string)

    Returns:
        Dict with:
            - success: Whether extraction succeeded
            - emails: List of email addresses
            - count: Number of emails found
            - error: Error message if extraction failed
    """
    result = {
        "success": False,
        "emails": [],
        "count": 0,
        "error": None
    }

    try:
        pdf_file = Path(pdf_path)
        if not pdf_file.exists():
            result["error"] = f"PDF file not found: {pdf_path}"
            return result

        # Extract text from PDF
        text = extract_text_from_pdf(pdf_file)

        # Extract emails from text
        emails = extract_emails_from_text(text)

        result["success"] = True
        result["emails"] = emails
        result["count"] = len(emails)

        logger.info(f"Extracted {len(emails)} emails from {pdf_file.name}")

    except Exception as e:
        result["error"] = str(e)
        logger.warning(f"Failed to extract emails from PDF: {e}")

    return result


def normalize_name(name: str) -> str:
    """
    Normalize a name for comparison.

    Args:
        name: Name string

    Returns:
        Normalized lowercase name with only alphanumeric characters
    """
    if not name:
        return ""
    # Convert to lowercase and remove non-alphanumeric characters
    normalized = re.sub(r'[^a-z0-9]', '', name.lower())
    return normalized


def calculate_similarity(str1: str, str2: str) -> float:
    """
    Calculate similarity ratio between two strings.

    Args:
        str1: First string
        str2: Second string

    Returns:
        Similarity ratio (0.0 to 1.0)
    """
    return SequenceMatcher(None, str1, str2).ratio()


def match_email_to_author(
    email: str,
    author: Dict[str, Any],
    similarity_threshold: float = 0.5
) -> Tuple[float, str, Dict[str, Any]]:
    """
    Match an email address to an author using similarity scoring.

    Tries multiple matching strategies:
    1. Last name match in email
    2. First + last name match in email
    3. Full name match in email

    Args:
        email: Email address
        author: Author dict with 'name' field
        similarity_threshold: Minimum similarity score to consider a match

    Returns:
        Tuple of (confidence_score, match_method, match_details)
        - confidence_score: 0.0 to 1.0 (higher = more confident)
        - match_method: Description of matching method used
        - match_details: Dict with matching details
    """
    author_name = author.get("name", "")
    if not author_name:
        return 0.0, "no_name", {}

    # Parse author name
    name_parts = author_name.split()
    if not name_parts:
        return 0.0, "no_name_parts", {}

    # Extract email local part (before @)
    email_local = email.split("@")[0].lower()
    email_local_normalized = normalize_name(email_local)

    # Get first name and last name
    first_name = name_parts[0] if len(name_parts) > 0 else ""
    last_name = name_parts[-1] if len(name_parts) > 0 else ""

    first_name_normalized = normalize_name(first_name)
    last_name_normalized = normalize_name(last_name)
    full_name_normalized = normalize_name(author_name)

    scores = []
    methods = []
    details = []

    # Strategy 1: Last name match
    if last_name_normalized:
        if last_name_normalized in email_local_normalized:
            # Exact substring match
            score = 1.0
            method = "lastname_exact"
            detail = {"matched": last_name, "in_email": email_local}
        else:
            # Similarity match
            score = calculate_similarity(last_name_normalized, email_local_normalized)
            method = "lastname_similarity"
            detail = {"matched": last_name, "similarity": score}

        scores.append(score)
        methods.append(method)
        details.append(detail)

    # Strategy 2: First + Last name match
    if first_name_normalized and last_name_normalized:
        # Try different combinations
        combinations = [
            first_name_normalized + last_name_normalized,  # johnsmith
            last_name_normalized + first_name_normalized,  # smithjohn
            first_name_normalized[0] + last_name_normalized,  # jsmith
            first_name_normalized + last_name_normalized[0],  # johns
        ]

        for combo in combinations:
            if combo in email_local_normalized:
                score = 1.0
                method = "firstname_lastname_exact"
                detail = {"matched": f"{first_name}+{last_name}", "combo": combo, "in_email": email_local}
                scores.append(score)
                methods.append(method)
                details.append(detail)
                break
        else:
            # Similarity match with full name
            score = calculate_similarity(first_name_normalized + last_name_normalized, email_local_normalized)
            method = "firstname_lastname_similarity"
            detail = {"matched": f"{first_name}+{last_name}", "similarity": score}
            scores.append(score)
            methods.append(method)
            details.append(detail)

    # Strategy 3: Full name match (all parts)
    if full_name_normalized:
        score = calculate_similarity(full_name_normalized, email_local_normalized)
        method = "fullname_similarity"
        detail = {"matched": author_name, "similarity": score}
        scores.append(score)
        methods.append(method)
        details.append(detail)

    # Get best score
    if not scores:
        return 0.0, "no_match", {}

    best_idx = max(range(len(scores)), key=lambda i: scores[i])
    best_score = scores[best_idx]
    best_method = methods[best_idx]
    best_detail = details[best_idx]

    return best_score, best_method, best_detail


def match_emails_to_authors(
    emails: List[str],
    authors: List[Dict[str, Any]],
    high_confidence_threshold: float = 0.8,
    medium_confidence_threshold: float = 0.5
) -> Dict[str, Any]:
    """
    Match extracted emails to paper authors.

    Args:
        emails: List of email addresses extracted from PDF
        authors: List of author dicts from paper metadata
        high_confidence_threshold: Score >= this is considered high confidence (auto-assign)
        medium_confidence_threshold: Score >= this is medium confidence (flag for review)

    Returns:
        Dict with:
            - matched_emails: List of high-confidence matches (auto-assigned)
            - uncertain_matches: List of medium-confidence matches (need review)
            - unmatched_emails: List of emails that couldn't be matched
            - authors_with_emails: Number of authors that got emails assigned
    """
    matched_emails = []
    uncertain_matches = []
    unmatched_emails = []

    # Track which authors have been assigned emails
    assigned_authors = set()

    for email in emails:
        # Try to match this email to all authors
        best_match = None
        best_score = 0.0
        best_method = None
        best_details = None
        best_author_idx = None

        for author_idx, author in enumerate(authors):
            # Skip if this author already has an email assigned
            author_id = author.get("authorId") or author.get("name")
            if author_id in assigned_authors:
                continue

            score, method, details = match_email_to_author(email, author)

            if score > best_score:
                best_score = score
                best_method = method
                best_details = details
                best_match = author
                best_author_idx = author_idx

        # Categorize the match based on confidence
        if best_score >= high_confidence_threshold and best_match:
            # High confidence - auto-assign
            matched_emails.append({
                "email": email,
                "author": best_match.get("name"),
                "author_id": best_match.get("authorId"),
                "author_index": best_author_idx,
                "confidence": best_score,
                "match_method": best_method,
                "match_details": best_details,
                "conflict": False
            })
            # Mark author as assigned
            author_id = best_match.get("authorId") or best_match.get("name")
            assigned_authors.add(author_id)

        elif best_score >= medium_confidence_threshold and best_match:
            # Medium confidence - flag for review
            # Provide top 3 candidate matches for user to choose
            candidates = []
            for author_idx, author in enumerate(authors):
                author_id = author.get("authorId") or author.get("name")
                if author_id in assigned_authors:
                    continue

                score, method, details = match_email_to_author(email, author)
                if score >= medium_confidence_threshold:
                    candidates.append({
                        "author": author.get("name"),
                        "author_id": author.get("authorId"),
                        "author_index": author_idx,
                        "confidence": score,
                        "match_method": method,
                        "match_details": details
                    })

            # Sort by confidence and take top 3
            candidates.sort(key=lambda x: x["confidence"], reverse=True)
            top_candidates = candidates[:3]

            uncertain_matches.append({
                "email": email,
                "candidates": top_candidates,
                "conflict": True,
                "conflict_type": "uncertain_author_match",
                "requires_manual_resolution": True
            })

        else:
            # Low confidence - can't match
            unmatched_emails.append({
                "email": email,
                "reason": "no_confident_match",
                "best_score": best_score if best_match else 0.0,
                "best_candidate": best_match.get("name") if best_match else None
            })

    logger.info(
        f"Email matching results: {len(matched_emails)} matched, "
        f"{len(uncertain_matches)} uncertain, {len(unmatched_emails)} unmatched"
    )

    return {
        "matched_emails": matched_emails,
        "uncertain_matches": uncertain_matches,
        "unmatched_emails": unmatched_emails,
        "authors_with_emails": len(assigned_authors)
    }


def process_pdf_for_email_extraction(
    pdf_filepath: str,
    paper: Dict[str, Any],
    high_confidence_threshold: float = 0.8,
    medium_confidence_threshold: float = 0.5,
    check_optogenetics: bool = True
) -> Dict[str, Any]:
    """
    Extract emails from PDF, match to authors, and check for optogenetics keywords.

    This is the main entry point for the PDF analysis workflow.

    Args:
        pdf_filepath: Path to downloaded PDF
        paper: Paper dict with 'authors' field
        high_confidence_threshold: Auto-assign threshold
        medium_confidence_threshold: Manual review threshold
        check_optogenetics: Whether to check for optogenetics keywords

    Returns:
        Dict with:
            - extraction_success: Whether email extraction succeeded
            - emails_extracted: Number of emails found in PDF
            - matched_emails: List of auto-assigned email-author matches
            - uncertain_matches: List of matches needing manual review
            - unmatched_emails: List of emails that couldn't be matched
            - classifications: Dict with classification results (e.g., optogenetics_keywords)
            - error: Error message if extraction failed
    """
    result = {
        "extraction_success": False,
        "emails_extracted": 0,
        "matched_emails": [],
        "uncertain_matches": [],
        "unmatched_emails": [],
        "classifications": {},
        "error": None
    }

    try:
        # Step 1: Extract text from PDF (used for both email and keyword extraction)
        pdf_path = Path(pdf_filepath)
        if not pdf_path.exists():
            result["error"] = f"PDF file not found: {pdf_filepath}"
            return result

        text = extract_text_from_pdf(pdf_path)

        # Step 2: Extract emails from text
        emails = extract_emails_from_text(text)

        result["extraction_success"] = True
        result["emails_extracted"] = len(emails)

        # Step 3: Check for optogenetics keywords (if enabled)
        if check_optogenetics:
            optogenetics_result = search_optogenetics_keywords(text)
            result["classifications"]["optogenetics_keywords"] = optogenetics_result
            logger.info(
                f"Optogenetics keyword search for {Path(pdf_filepath).name}: "
                f"{optogenetics_result['match_summary']}"
            )

        if len(emails) == 0:
            logger.info(f"No emails found in PDF: {pdf_filepath}")
            return result

        # Step 4: Get authors from paper
        authors = paper.get("authors", [])
        if not authors:
            logger.warning(f"No authors in paper metadata, cannot match emails")
            result["unmatched_emails"] = [
                {"email": e, "reason": "no_authors_in_paper"}
                for e in emails
            ]
            return result

        # Step 5: Match emails to authors
        matching_result = match_emails_to_authors(
            emails=emails,
            authors=authors,
            high_confidence_threshold=high_confidence_threshold,
            medium_confidence_threshold=medium_confidence_threshold
        )

        result["matched_emails"] = matching_result["matched_emails"]
        result["uncertain_matches"] = matching_result["uncertain_matches"]
        result["unmatched_emails"] = matching_result["unmatched_emails"]

        # Log summary
        logger.info(
            f"Email extraction for {Path(pdf_filepath).name}: "
            f"{len(matching_result['matched_emails'])} auto-assigned, "
            f"{len(matching_result['uncertain_matches'])} need review, "
            f"{len(matching_result['unmatched_emails'])} unmatched"
        )

    except Exception as e:
        result["error"] = str(e)
        logger.error(f"Error processing PDF: {e}")

    return result
