"""
PubMed enrichment for extracting affiliations and contact information.

Uses NCBI E-utilities API to fetch detailed author information including:
- Institutional affiliations
- Email addresses
- Phone numbers
- Postal addresses
"""

import re
import logging
import time
from typing import Dict, List, Any, Optional
from xml.etree import ElementTree as ET
import requests
import phonenumbers
from email_validator import validate_email, EmailNotValidError

logger = logging.getLogger(__name__)


class PubMedEnricher:
    """Enrich papers and authors with PubMed data."""

    BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

    def __init__(self, email: str, api_key: Optional[str] = None):
        """
        Initialize PubMed enricher.

        Args:
            email: Your email (required by NCBI)
            api_key: Optional NCBI API key for higher rate limits
        """
        self.email = email
        self.api_key = api_key
        self.session = requests.Session()

    def _make_request(self, endpoint: str, params: Dict[str, Any]) -> requests.Response:
        """
        Make request to NCBI E-utilities with rate limiting.

        Args:
            endpoint: API endpoint (efetch, esearch, etc.)
            params: Query parameters

        Returns:
            Response object
        """
        # Add required parameters
        params["email"] = self.email
        if self.api_key:
            params["api_key"] = self.api_key

        url = f"{self.BASE_URL}/{endpoint}.fcgi"

        # Rate limiting: 3 req/sec with API key, 1 req/sec without
        rate_limit = 0.33 if self.api_key else 1.0
        time.sleep(rate_limit)

        try:
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response
        except Exception as e:
            logger.error(f"PubMed API error: {e}")
            raise

    def get_article_details(self, pmid: str) -> Optional[Dict[str, Any]]:
        """
        Fetch detailed article information from PubMed.

        Args:
            pmid: PubMed ID

        Returns:
            Dict with article details including authors and affiliations
        """
        try:
            response = self._make_request(
                "efetch",
                {
                    "db": "pubmed",
                    "id": pmid,
                    "retmode": "xml",
                    "rettype": "full"
                }
            )

            # Parse XML response
            root = ET.fromstring(response.content)
            article = root.find(".//PubmedArticle")

            if article is None:
                logger.warning(f"No article found for PMID: {pmid}")
                return None

            return self._parse_article_xml(article, pmid)

        except Exception as e:
            logger.error(f"Error fetching PubMed article {pmid}: {e}")
            return None

    def _parse_article_xml(self, article: ET.Element, pmid: str) -> Dict[str, Any]:
        """
        Parse PubMed article XML to extract detailed information.

        Args:
            article: Article XML element
            pmid: PubMed ID

        Returns:
            Dict with parsed article data
        """
        data = {
            "pmid": pmid,
            "title": None,
            "abstract": None,
            "authors": [],
            "journal": None,
            "publication_date": None,
            "doi": None,
            "pmc_id": None,
        }

        # Extract title
        title_elem = article.find(".//ArticleTitle")
        if title_elem is not None:
            data["title"] = "".join(title_elem.itertext()).strip()

        # Extract abstract
        abstract_elem = article.find(".//Abstract/AbstractText")
        if abstract_elem is not None:
            data["abstract"] = "".join(abstract_elem.itertext()).strip()

        # Extract journal
        journal_elem = article.find(".//Journal/Title")
        if journal_elem is not None:
            data["journal"] = journal_elem.text

        # Extract DOI and PMC ID
        for article_id in article.findall(".//ArticleId"):
            id_type = article_id.get("IdType")
            if id_type == "doi":
                data["doi"] = article_id.text
            elif id_type == "pmc":
                data["pmc_id"] = article_id.text

        # Extract publication date
        pub_date = article.find(".//PubDate")
        if pub_date is not None:
            year = pub_date.find("Year")
            month = pub_date.find("Month")
            day = pub_date.find("Day")
            date_parts = []
            if year is not None:
                date_parts.append(year.text)
            if month is not None:
                date_parts.append(month.text)
            if day is not None:
                date_parts.append(day.text)
            data["publication_date"] = "-".join(date_parts) if date_parts else None

        # Extract authors with affiliations
        author_list = article.find(".//AuthorList")
        if author_list is not None:
            for author_elem in author_list.findall("Author"):
                author_data = self._parse_author(author_elem)
                if author_data:
                    data["authors"].append(author_data)

        return data

    def _parse_author(self, author_elem: ET.Element) -> Optional[Dict[str, Any]]:
        """
        Parse author element to extract name, affiliations, and contact info.

        Args:
            author_elem: Author XML element

        Returns:
            Dict with author data
        """
        author = {
            "name": None,
            "first_name": None,
            "last_name": None,
            "initials": None,
            "orcid": None,
            "affiliations": [],
            "emails": [],
            "phone_numbers": [],
            "postal_addresses": [],
        }

        # Extract name components
        last_name = author_elem.find("LastName")
        if last_name is not None:
            author["last_name"] = last_name.text

        fore_name = author_elem.find("ForeName")
        if fore_name is not None:
            author["first_name"] = fore_name.text

        initials = author_elem.find("Initials")
        if initials is not None:
            author["initials"] = initials.text

        # Construct full name
        if author["first_name"] and author["last_name"]:
            author["name"] = f"{author['first_name']} {author['last_name']}"
        elif author["last_name"]:
            author["name"] = author["last_name"]

        # Extract ORCID
        for identifier in author_elem.findall("Identifier"):
            if identifier.get("Source") == "ORCID":
                author["orcid"] = identifier.text

        # Extract affiliations
        for affiliation_elem in author_elem.findall("AffiliationInfo/Affiliation"):
            affiliation_text = "".join(affiliation_elem.itertext()).strip()
            if affiliation_text:
                # Parse affiliation for contact info
                parsed_affil = self._parse_affiliation(affiliation_text)
                author["affiliations"].append(parsed_affil["text"])

                # Extract any contact info from affiliation
                author["emails"].extend(parsed_affil["emails"])
                author["phone_numbers"].extend(parsed_affil["phone_numbers"])
                if parsed_affil["address"]:
                    author["postal_addresses"].append(parsed_affil["address"])

        # Deduplicate contact info
        author["emails"] = list(set(author["emails"]))
        author["phone_numbers"] = list(set(author["phone_numbers"]))

        return author if author["name"] else None

    def _parse_affiliation(self, affiliation_text: str) -> Dict[str, Any]:
        """
        Parse affiliation text to extract contact information using professional libraries.

        Uses:
        - phonenumbers library for robust phone number extraction
        - email-validator for validated email extraction

        Args:
            affiliation_text: Raw affiliation string

        Returns:
            Dict with text, emails, phone numbers, and address
        """
        result = {
            "text": affiliation_text,
            "emails": [],
            "phone_numbers": [],
            "address": None,
        }

        # Extract emails using regex then validate with email-validator
        # email-validator doesn't have a find() method, so we use regex then validate
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        potential_emails = re.findall(email_pattern, affiliation_text)

        for email in potential_emails:
            try:
                # Validate and normalize email
                validated = validate_email(email, check_deliverability=False)
                result["emails"].append(validated.normalized)
            except EmailNotValidError as e:
                logger.debug(f"Invalid email found in affiliation: {email} - {e}")
                # Still include it but log the issue
                result["emails"].append(email)

        # Extract phone numbers using phonenumbers library
        # Try multiple regions since we don't know the country
        regions_to_try = ["US", "GB", "DE", "FR", "CN", "JP", "AU", "CA", None]

        found_numbers = set()
        for region in regions_to_try:
            try:
                # PhoneNumberMatcher finds all phone numbers in text
                for match in phonenumbers.PhoneNumberMatcher(affiliation_text, region):
                    phone_number = match.number

                    # Validate the number
                    if phonenumbers.is_valid_number(phone_number):
                        # Format to E.164 international format (e.g., +14155552671)
                        formatted = phonenumbers.format_number(
                            phone_number,
                            phonenumbers.PhoneNumberFormat.E164
                        )
                        found_numbers.add(formatted)
                    else:
                        # Also try RFC3966 format for invalid numbers (might be partial)
                        try:
                            formatted = phonenumbers.format_number(
                                phone_number,
                                phonenumbers.PhoneNumberFormat.INTERNATIONAL
                            )
                            found_numbers.add(formatted)
                        except Exception:
                            pass
            except Exception as e:
                logger.debug(f"Phone extraction failed for region {region}: {e}")
                continue

        result["phone_numbers"] = sorted(list(found_numbers))

        # Remove duplicate emails
        result["emails"] = list(set(result["emails"]))

        return result

    def search_by_title(self, title: str, limit: int = 5) -> Optional[str]:
        """
        Search PubMed by title to find PMID.

        Args:
            title: Paper title to search for
            limit: Maximum results to return

        Returns:
            PMID string or None
        """
        if not title:
            return None

        try:
            # Use ESearch to find PMIDs matching the title
            response = self._make_request(
                "esearch",
                {
                    "db": "pubmed",
                    "term": f'"{title}"[Title]',
                    "retmax": limit,
                    "retmode": "json"
                }
            )

            # Parse JSON response
            result = response.json()
            id_list = result.get("esearchresult", {}).get("idlist", [])

            if id_list:
                pmid = id_list[0]  # Take first (best) match
                logger.debug(f"Found PMID via title search: {pmid}")
                return pmid

            logger.debug(f"No PMID found for title: {title[:50]}...")
            return None

        except Exception as e:
            logger.warning(f"PubMed title search failed for '{title[:50]}...': {e}")
            return None

    def enrich_paper(self, paper: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enrich a paper with PubMed data.

        Tries to match by: PMID → Title search

        Stores complete PubMed data separately without merging.
        LLM will handle deduplication later.

        Args:
            paper: Paper dict

        Returns:
            Enriched paper dict with separate 'pubmed' namespace
        """
        # Get PMID from external IDs
        pmid = None
        if "externalIds" in paper:
            pmid = paper["externalIds"].get("PubMed")
        elif "pmid" in paper:
            pmid = paper["pmid"]
        elif "identifiers" in paper:
            pmid = paper["identifiers"].get("pmid")

        # Fallback: Try title search if no PMID
        if not pmid:
            title = None
            if "title" in paper:
                title = paper["title"]
            elif "searxng_title" in paper:
                title = paper["searxng_title"]
            elif "semantic_scholar" in paper:
                title = paper["semantic_scholar"].get("title")

            if title:
                logger.info(f"Falling back to PubMed title search for: {title[:50]}...")
                pmid = self.search_by_title(title)

        if not pmid:
            logger.debug("No PMID found for paper, skipping PubMed enrichment")
            return paper

        # Fetch PubMed data
        pubmed_data = self.get_article_details(str(pmid))
        if not pubmed_data:
            return paper

        # Store complete PubMed data in separate namespace
        # DO NOT merge - preserve all data for LLM deduplication
        enriched = paper.copy()
        enriched["pubmed"] = pubmed_data
        enriched["enrichment_sources"] = enriched.get("enrichment_sources", [])
        if "pubmed" not in enriched["enrichment_sources"]:
            enriched["enrichment_sources"].append("pubmed")

        return enriched


def enrich_papers_with_pubmed(
    papers: List[Dict[str, Any]],
    email: str,
    api_key: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Enrich a list of papers with PubMed data.

    Args:
        papers: List of paper dicts
        email: Your email (required by NCBI)
        api_key: Optional NCBI API key

    Returns:
        List of enriched papers
    """
    enricher = PubMedEnricher(email, api_key)
    enriched_papers = []

    logger.info(f"Enriching {len(papers)} papers with PubMed data...")

    for i, paper in enumerate(papers, 1):
        try:
            enriched = enricher.enrich_paper(paper)
            enriched_papers.append(enriched)

            if "pubmed" in enriched:
                logger.info(f"[{i}/{len(papers)}] Enriched paper with PubMed data")
            else:
                logger.debug(f"[{i}/{len(papers)}] No PubMed enrichment available")

        except Exception as e:
            logger.error(f"Error enriching paper {i}: {e}")
            enriched_papers.append(paper)  # Keep original on error

    enriched_count = sum(1 for p in enriched_papers if "pubmed" in p)
    logger.info(f"PubMed enrichment complete: {enriched_count}/{len(papers)} papers enriched")

    return enriched_papers
