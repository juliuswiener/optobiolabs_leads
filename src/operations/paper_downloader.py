"""
Paper Download Service using LibGen.

This module provides functions to download research papers from LibGen
using DOI, PMID, or title. It uses the libgen-api-enhanced library to handle downloads.

Features:
- Download by DOI, PMID, or title
- Batch downloads with progress tracking
- Automatic retry on failures
- Multiple mirror support
- Organized output directories
- Integration with OptoLeads database
"""

import os
import logging
import requests
from pathlib import Path
from typing import List, Dict, Any, Optional, Literal
from dataclasses import dataclass
import time
from bs4 import BeautifulSoup
from urllib.parse import urljoin

try:
    from libgen_api_enhanced import LibgenSearch
    LIBGEN_AVAILABLE = True
except ImportError:
    LIBGEN_AVAILABLE = False
    logger = logging.getLogger(__name__)
    logger.warning("libgen-api-enhanced not installed. Install with: pip install libgen-api-enhanced")

logger = logging.getLogger(__name__)

# Suppress verbose library warnings
logging.getLogger("libgen_api_enhanced").setLevel(logging.ERROR)
logging.getLogger("pdfminer").setLevel(logging.ERROR)
logging.getLogger("pdfplumber").setLevel(logging.ERROR)


@dataclass
class DownloadResult:
    """Result of a paper download attempt."""
    identifier: str
    identifier_type: Literal["doi", "pmid", "title"]
    success: bool
    output_path: Optional[str] = None
    error: Optional[str] = None
    attempts: int = 1


class PaperDownloader:
    """
    Service for downloading research papers from SciHub.

    Uses the scidownl library to download papers by DOI, PMID, or title.
    Provides batch download capabilities and automatic retry logic.
    """

    def __init__(
        self,
        output_dir: str = "/home/julius/98_storage/Optoleads",
        proxies: Optional[Dict[str, str]] = None,
        max_retries: int = 3,
        retry_delay: int = 2,
        save_to_db: bool = True,
        libgen_mirror: str = "li"
    ):
        """
        Initialize paper downloader.

        Args:
            output_dir: Base directory for downloaded papers (default: /home/julius/98_storage/Optoleads)
            proxies: Proxy configuration (currently not used with LibGen)
            max_retries: Maximum number of retry attempts on failure
            retry_delay: Delay in seconds between retry attempts
            save_to_db: Whether to save PDF filepaths to MongoDB
            libgen_mirror: LibGen mirror extension to use (li, bz, gs, etc.)
        """
        if not LIBGEN_AVAILABLE:
            raise ImportError(
                "libgen-api-enhanced is required but not installed. "
                "Install with: pip install libgen-api-enhanced"
            )

        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.proxies = proxies
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.save_to_db = save_to_db
        self.libgen_mirror = libgen_mirror

        # Initialize LibGen search
        self.libgen = LibgenSearch(mirror=libgen_mirror)

        logger.info(f"PaperDownloader initialized with output_dir: {self.output_dir}")
        logger.info(f"Using LibGen mirror: .{libgen_mirror}")
        logger.info(f"Save to DB: {self.save_to_db}")

    def download_by_doi(
        self,
        doi: str,
        output_path: Optional[str] = None,
        paper_metadata: Optional[Dict[str, Any]] = None
    ) -> DownloadResult:
        """
        Download a paper by DOI.

        Args:
            doi: DOI string (e.g., "10.1145/3375633" or "https://doi.org/10.1145/3375633")
            output_path: Optional custom output path
            paper_metadata: Optional paper metadata dict (should contain 'title' for better LibGen search)

        Returns:
            DownloadResult with download status

        Example:
            >>> downloader = PaperDownloader()
            >>> result = downloader.download_by_doi("10.1145/3375633", paper_metadata={"title": "Paper Title"})
            >>> if result.success:
            ...     print(f"Downloaded to: {result.output_path}")
        """
        return self._download_paper(
            identifier=doi,
            identifier_type="doi",
            output_path=output_path,
            paper_metadata=paper_metadata
        )

    def download_by_pmid(
        self,
        pmid: int,
        output_path: Optional[str] = None,
        paper_metadata: Optional[Dict[str, Any]] = None
    ) -> DownloadResult:
        """
        Download a paper by PMID.

        Args:
            pmid: PubMed ID (e.g., 31395057)
            output_path: Optional custom output path
            paper_metadata: Optional paper metadata dict (should contain 'title' for better LibGen search)

        Returns:
            DownloadResult with download status

        Example:
            >>> downloader = PaperDownloader()
            >>> result = downloader.download_by_pmid(31395057, paper_metadata={"title": "Paper Title"})
            >>> if result.success:
            ...     print(f"Downloaded to: {result.output_path}")
        """
        return self._download_paper(
            identifier=str(pmid),
            identifier_type="pmid",
            output_path=output_path,
            paper_metadata=paper_metadata
        )

    def download_by_title(
        self,
        title: str,
        output_path: Optional[str] = None,
        paper_metadata: Optional[Dict[str, Any]] = None
    ) -> DownloadResult:
        """
        Download a paper by title.

        Args:
            title: Paper title
            output_path: Optional custom output path
            paper_metadata: Optional paper metadata dict (not used for title search but kept for consistency)

        Returns:
            DownloadResult with download status

        Example:
            >>> downloader = PaperDownloader()
            >>> result = downloader.download_by_title(
            ...     "ImageNet Classification with Deep Convolutional Neural Networks"
            ... )
            >>> if result.success:
            ...     print(f"Downloaded to: {result.output_path}")
        """
        return self._download_paper(
            identifier=title,
            identifier_type="title",
            output_path=output_path,
            paper_metadata=paper_metadata
        )

    def _extract_publisher_specific_pdf(self, html_content: str, base_url: str) -> Optional[str]:
        """
        Extract PDF URL from meta tags in HTML.

        This method uses standardized meta tags (citation_pdf_url, DC.identifier)
        that most academic publishers include in their HTML. This is more reliable
        than hardcoded URL patterns which break when publishers change their CDN/URLs.

        Tested on 25 failed URLs with 20% success rate (best performing method).

        Args:
            html_content: HTML content to parse
            base_url: Base URL for resolving relative links

        Returns:
            Absolute URL to PDF if found, None otherwise
        """
        soup = BeautifulSoup(html_content, 'html.parser')

        # Strategy 1: citation_pdf_url meta tag (most common standard)
        # Used by: Frontiers, Nature, Springer, MDPI, and many others
        meta_tags = [
            {'name': 'citation_pdf_url'},
            {'property': 'citation_pdf_url'},
        ]

        for meta_attrs in meta_tags:
            pdf_meta = soup.find('meta', meta_attrs)
            if pdf_meta and pdf_meta.get('content'):
                pdf_url = pdf_meta['content']
                logger.debug(f"Found PDF URL in meta tag: {pdf_url}")
                return pdf_url

        # Strategy 2: Dublin Core identifier (alternative standard)
        dc_meta = soup.find('meta', {'name': 'DC.identifier'})
        if dc_meta and dc_meta.get('content'):
            content = dc_meta['content']
            if '.pdf' in content or 'pdf' in content.lower():
                logger.debug(f"Found PDF URL in DC.identifier: {content}")
                return content

        return None

    def _extract_pdf_link_from_html(self, html_content: str, base_url: str) -> Optional[str]:
        """
        Extract PDF download link from HTML page.

        Extraction strategy (in priority order):
        1. Meta tags (citation_pdf_url, DC.identifier) - MOST RELIABLE
        2. PDF.js embedded viewers (extracts the PDF URL from viewer parameters)
        3. JavaScript variables containing PDF URLs
        4. Direct PDF links in href attributes
        5. Data attributes with PDF URLs

        Args:
            html_content: HTML content to parse
            base_url: Base URL for resolving relative links

        Returns:
            Absolute URL to PDF if found, None otherwise
        """
        from urllib.parse import urlparse, parse_qs, unquote
        import re

        # Try meta tag extraction first (most reliable, tested at 20% success rate)
        meta_pdf = self._extract_publisher_specific_pdf(html_content, base_url)
        if meta_pdf:
            logger.debug(f"Found PDF URL in meta tags: {meta_pdf}")
            return meta_pdf

        found_links = []

        # Pattern 1: PDF.js viewer URL parameters
        # Examples:
        #   viewer.html?file=/path/to/document.pdf
        #   pdfjs/web/viewer.html?file=https://example.com/paper.pdf
        pdfjs_patterns = [
            r'viewer\.html\?file=([^"\'&\s]+)',  # viewer.html?file=...
            r'pdf(?:js)?/web/viewer\.html\?file=([^"\'&\s]+)',  # pdfjs/web/viewer.html?file=...
            r'viewer\.html\?url=([^"\'&\s]+)',  # viewer.html?url=...
        ]

        for pattern in pdfjs_patterns:
            matches = re.findall(pattern, html_content, re.IGNORECASE)
            for match in matches:
                # URL decode the match (PDF.js often URL-encodes the file parameter)
                decoded_url = unquote(match)
                absolute_url = urljoin(base_url, decoded_url)
                if absolute_url not in found_links:
                    found_links.append(absolute_url)
                    logger.debug(f"Found PDF.js embedded PDF: {absolute_url}")

        # Pattern 2: JavaScript variables with PDF URLs
        # Examples:
        #   var pdfUrl = "https://example.com/paper.pdf";
        #   PDFViewerApplication.open("https://example.com/paper.pdf");
        #   url: "https://example.com/paper.pdf"
        js_patterns = [
            r'(?:var|let|const)\s+(?:pdf)?[Uu]rl\s*=\s*["\']([^"\']+\.pdf[^"\']*)["\']',  # var pdfUrl = "..."
            r'PDFViewerApplication\.open\(["\']([^"\']+)["\']',  # PDFViewerApplication.open("...")
            r'[Uu]rl\s*:\s*["\']([^"\']+\.pdf[^"\']*)["\']',  # url: "..."
            r'src\s*:\s*["\']([^"\']+\.pdf[^"\']*)["\']',  # src: "..."
        ]

        for pattern in js_patterns:
            matches = re.findall(pattern, html_content, re.IGNORECASE)
            for match in matches:
                absolute_url = urljoin(base_url, match)
                if absolute_url not in found_links:
                    found_links.append(absolute_url)
                    logger.debug(f"Found PDF in JavaScript: {absolute_url}")

        # Pattern 3: Standard PDF links in HTML attributes
        html_patterns = [
            r'href=["\']([^"\']*\.pdf[^"\']*)["\']',  # href="...pdf..."
            r'href=["\']([^"\']*download[^"\']*pdf[^"\']*)["\']',  # href="...download...pdf..."
            r'data-pdf-url=["\']([^"\']+)["\']',  # data-pdf-url="..."
            r'data-download-url=["\']([^"\']+)["\']',  # data-download-url="..."
            r'data-src=["\']([^"\']+\.pdf[^"\']*)["\']',  # data-src="...pdf"
            r'src=["\']([^"\']+\.pdf[^"\']*)["\']',  # src="...pdf"
        ]

        for pattern in html_patterns:
            matches = re.findall(pattern, html_content, re.IGNORECASE)
            for match in matches:
                # Skip viewer.html URLs (already handled above)
                if 'viewer.html' in match.lower():
                    continue
                absolute_url = urljoin(base_url, match)
                if absolute_url not in found_links:
                    found_links.append(absolute_url)

        # Pattern 4: iframe embeds with PDF source
        # Example: <iframe src="/documents/paper.pdf">
        iframe_pattern = r'<iframe[^>]+src=["\']([^"\']+\.pdf[^"\']*)["\']'
        iframe_matches = re.findall(iframe_pattern, html_content, re.IGNORECASE)
        for match in iframe_matches:
            absolute_url = urljoin(base_url, match)
            if absolute_url not in found_links:
                found_links.append(absolute_url)
                logger.debug(f"Found PDF in iframe: {absolute_url}")

        if found_links:
            logger.debug(f"Found {len(found_links)} potential PDF link(s)")

        # Prefer links that explicitly have .pdf extension
        pdf_extension_links = [link for link in found_links if link.lower().endswith('.pdf')]
        if pdf_extension_links:
            return pdf_extension_links[0]

        # Fall back to any found link
        if found_links:
            return found_links[0]

        return None

    def _try_open_access_download(
        self,
        pdf_url: str,
        output_dir: Path,
        title: Optional[str] = None
    ) -> Optional[str]:
        """
        Try to download PDF from open access URL.

        Args:
            pdf_url: Direct URL to PDF
            output_dir: Directory to save the PDF
            title: Paper title for filename (optional)

        Returns:
            Path to downloaded PDF if successful, None otherwise
        """
        try:
            logger.info(f"Attempting to download from open access URL: {pdf_url}")

            # Download the PDF with redirects enabled
            response = requests.get(
                pdf_url,
                timeout=60,
                stream=True,
                allow_redirects=True,
                headers={
                    'User-Agent': 'Mozilla/5.0 (compatible; OptoLeads/1.0; +https://github.com/anthropics/optoleads)'
                }
            )
            response.raise_for_status()

            # Log redirect chain if any
            if response.history:
                logger.debug(f"Followed {len(response.history)} redirect(s)")
                for i, resp in enumerate(response.history):
                    logger.debug(f"  Redirect {i+1}: {resp.status_code} -> {resp.url}")
                logger.debug(f"  Final URL: {response.url}")

            # Check content type (but be lenient - some servers don't set it correctly)
            content_type = response.headers.get('content-type', '').lower()
            logger.debug(f"Content-Type: {content_type}")

            # Don't reject based on content-type alone - verify actual file content instead
            if content_type and 'html' in content_type:
                logger.warning(f"Open access URL returned HTML instead of PDF")
                logger.warning(f"  Original URL: {pdf_url}")
                logger.warning(f"  Final URL: {response.url}")
                logger.warning(f"  Content-Type: {content_type}")
                logger.info("  Attempting to find PDF link in HTML page...")

                # Try to find PDF link in the HTML
                try:
                    html_content = response.text
                    pdf_link = self._extract_pdf_link_from_html(html_content, response.url)

                    if pdf_link:
                        logger.info(f"  Found PDF link in HTML: {pdf_link}")
                        # Recursively try to download from the found PDF link
                        return self._try_open_access_download(pdf_link, output_dir, title)
                    else:
                        logger.warning("  No PDF link found in HTML - this is a landing page")
                        return None
                except Exception as e:
                    logger.debug(f"  Error parsing HTML for PDF links: {e}")
                    return None

            # Generate filename
            if title:
                filename = self._sanitize_filename(title) + ".pdf"
            else:
                # Extract filename from final URL (after redirects) or use generic name
                from urllib.parse import urlparse
                url_path = urlparse(response.url).path
                filename = Path(url_path).name if url_path else "paper.pdf"
                if not filename.endswith('.pdf'):
                    filename += '.pdf'

            pdf_path = output_dir / filename

            # Save the file
            bytes_written = 0
            with open(pdf_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:  # Filter out keep-alive chunks
                        f.write(chunk)
                        bytes_written += len(chunk)

            logger.debug(f"Downloaded {bytes_written:,} bytes")

            actual_pdf_path = str(pdf_path.absolute())

            # Verify the file is actually a PDF by checking magic bytes
            with open(pdf_path, 'rb') as f:
                header = f.read(4)
                if header != b'%PDF':
                    logger.warning(f"Open access download failed - Invalid PDF magic bytes")
                    logger.warning(f"  Original URL: {pdf_url}")
                    logger.warning(f"  Final URL: {response.url}")
                    logger.warning(
                        f"  File header: {header.hex()} (expected: {b'%PDF'.hex()})"
                    )

                    # Try to peek at the content to give better error message
                    f.seek(0)
                    preview = f.read(200).decode('utf-8', errors='ignore')
                    if preview.strip().startswith('<!DOCTYPE') or preview.strip().startswith('<html'):
                        logger.warning("  File appears to be HTML - URL might be a landing page")

                    pdf_path.unlink()  # Delete invalid file
                    return None

            # Additional validation: check file size
            file_size = pdf_path.stat().st_size
            if file_size < 1024:  # Less than 1KB is suspicious
                logger.warning(f"Open access download failed - File too small")
                logger.warning(f"  Original URL: {pdf_url}")
                logger.warning(f"  Final URL: {response.url}")
                logger.warning(f"  File size: {file_size} bytes (minimum: 1024 bytes)")
                pdf_path.unlink()
                return None

            logger.info(f"Successfully downloaded from open access: {pdf_path.name} ({file_size:,} bytes)")
            return actual_pdf_path

        except requests.exceptions.RequestException as e:
            logger.warning(f"Open access download request failed")
            logger.warning(f"  URL: {pdf_url}")
            logger.warning(f"  Error: {type(e).__name__}: {e}")
            return None
        except Exception as e:
            logger.warning(f"Open access download failed")
            logger.warning(f"  URL: {pdf_url}")
            logger.warning(f"  Error: {type(e).__name__}: {e}")
            return None

    def _download_paper(
        self,
        identifier: str,
        identifier_type: Literal["doi", "pmid", "title"],
        output_path: Optional[str] = None,
        paper_metadata: Optional[Dict[str, Any]] = None
    ) -> DownloadResult:
        """
        Internal method to download a paper with retry logic.

        Tries sources in this order:
        1. Open access PDF URL (if available in metadata)
        2. LibGen (fallback)

        Args:
            identifier: DOI, PMID, or title
            identifier_type: Type of identifier
            output_path: Optional custom output path
            paper_metadata: Optional paper metadata (should contain 'title' and optionally 'open_access.pdf_url')

        Returns:
            DownloadResult with download status
        """
        # Determine output directory
        if output_path is None:
            output_dir = self.output_dir
        else:
            output_dir = Path(output_path)

        # Ensure output directory exists
        output_dir.mkdir(parents=True, exist_ok=True)

        # Extract title for filename and LibGen search
        title = None
        if paper_metadata:
            title = (
                paper_metadata.get("title") or
                paper_metadata.get("searxng_title") or
                paper_metadata.get("semantic_scholar", {}).get("title")
            )

        # STEP 1: Try open access URL first (if available)
        open_access_url = None
        if paper_metadata:
            # Check multiple possible locations for PDF URL
            open_access_url = (
                paper_metadata.get("open_access", {}).get("pdf_url") or
                paper_metadata.get("openalex", {}).get("open_access", {}).get("oa_url") or
                paper_metadata.get("semantic_scholar", {}).get("openAccessPdf", {}).get("url")
            )

        if open_access_url:
            logger.info(f"Found open access PDF URL, trying download...")
            pdf_path = self._try_open_access_download(
                pdf_url=open_access_url,
                output_dir=output_dir,
                title=title
            )

            if pdf_path:
                # Save filepath to database if enabled
                if self.save_to_db:
                    self._save_filepath_to_db(
                        identifier=identifier,
                        identifier_type=identifier_type,
                        filepath=pdf_path
                    )

                return DownloadResult(
                    identifier=identifier,
                    identifier_type=identifier_type,
                    success=True,
                    output_path=pdf_path,
                    attempts=1
                )
            else:
                logger.info("Open access download failed, falling back to LibGen...")
        else:
            logger.debug("No open access URL found, using LibGen...")

        # STEP 2: Try LibGen as fallback
        # For DOI/PMID, we need to search by title since LibGen doesn't support DOI/PMID search
        search_query = title or identifier
        if identifier_type in ["doi", "pmid"]:
            if not search_query or search_query == identifier:
                logger.warning(f"No title available for LibGen search, using {identifier_type}: {identifier}")
            logger.info(f"Searching LibGen by title for {identifier_type}: {search_query[:60]}...")
        else:
            logger.info(f"Searching LibGen by title: {search_query[:60]}...")

        # Retry loop
        last_error = None
        for attempt in range(1, self.max_retries + 1):
            try:
                logger.debug(f"Download attempt {attempt}/{self.max_retries}")

                # Search LibGen for the paper
                results = self.libgen.search_title(search_query)

                if not results:
                    raise Exception(f"No results found on LibGen for: {search_query[:60]}...")

                # Take the first result (most relevant)
                book = results[0]
                logger.info(f"Found on LibGen: {book.title[:60]}... ({book.extension}, {book.size})")

                # Get direct download link
                book.resolve_direct_download_link()
                download_url = book.resolved_download_link

                if not download_url:
                    raise Exception("Could not resolve direct download link from LibGen")

                # Download the PDF
                logger.debug(f"Downloading from: {download_url}")
                response = requests.get(download_url, timeout=60, stream=True)
                response.raise_for_status()

                # Sanitize filename
                filename = self._sanitize_filename(book.title)
                if book.extension:
                    filename = f"{filename}.{book.extension}"
                else:
                    filename = f"{filename}.pdf"

                pdf_path = output_dir / filename

                # Save the file
                with open(pdf_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)

                actual_pdf_path = str(pdf_path.absolute())
                logger.info(f"Successfully downloaded: {pdf_path.name}")

                # Save filepath to database if enabled
                if self.save_to_db:
                    self._save_filepath_to_db(
                        identifier=identifier,
                        identifier_type=identifier_type,
                        filepath=actual_pdf_path
                    )

                return DownloadResult(
                    identifier=identifier,
                    identifier_type=identifier_type,
                    success=True,
                    output_path=actual_pdf_path,
                    attempts=attempt
                )

            except Exception as e:
                last_error = str(e)
                # Only log at DEBUG level for intermediate attempts
                if attempt < self.max_retries:
                    logger.debug(f"Download attempt {attempt} failed: {e}")
                    time.sleep(self.retry_delay)
                else:
                    # Log WARNING only on final failure
                    logger.warning(f"Download failed for {identifier} after {self.max_retries} attempts: {e}")
        return DownloadResult(
            identifier=identifier,
            identifier_type=identifier_type,
            success=False,
            error=last_error,
            attempts=self.max_retries
        )

    def _sanitize_filename(self, filename: str, max_length: int = 200) -> str:
        """
        Sanitize a filename by removing invalid characters.

        Args:
            filename: Original filename
            max_length: Maximum length for filename

        Returns:
            Sanitized filename
        """
        # Remove invalid characters
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            filename = filename.replace(char, '_')

        # Remove leading/trailing spaces and dots
        filename = filename.strip('. ')

        # Truncate to max length
        if len(filename) > max_length:
            filename = filename[:max_length]

        return filename

    def _save_filepath_to_db(
        self,
        identifier: str,
        identifier_type: Literal["doi", "pmid", "title"],
        filepath: str
    ):
        """
        Save PDF filepath to MongoDB articles collection.

        Updates the article document with the PDF file location.

        Args:
            identifier: DOI, PMID, or title used to identify the article
            identifier_type: Type of identifier
            filepath: Path to the downloaded PDF file
        """
        try:
            from db.connection import get_db

            db = get_db()
            articles_collection = db.articles

            # Build query based on identifier type
            if identifier_type == "doi":
                # Try to find by DOI (handle various formats)
                doi_clean = identifier.replace("https://doi.org/", "").replace("http://doi.org/", "")
                query = {
                    "$or": [
                        {"doi": identifier},
                        {"doi": doi_clean},
                        {"doi": f"https://doi.org/{doi_clean}"}
                    ]
                }
            elif identifier_type == "pmid":
                query = {"pmid": identifier}
            else:  # title
                query = {"title": {"$regex": identifier, "$options": "i"}}

            # Update document with PDF filepath
            result = articles_collection.update_one(
                query,
                {
                    "$set": {
                        "pdf_filepath": filepath,
                        "pdf_downloaded_at": time.time()
                    }
                }
            )

            if result.matched_count > 0:
                logger.debug(f"Saved PDF filepath to MongoDB for {identifier_type}={identifier}")
            else:
                # This is normal - article might not be in DB yet (added during canonicalization)
                logger.debug(
                    f"Article not yet in MongoDB for {identifier_type}={identifier}, "
                    f"filepath will be added during canonicalization"
                )

        except Exception as e:
            logger.error(f"Error saving filepath to MongoDB: {e}")

    def batch_download(
        self,
        papers: List[Dict[str, Any]],
        identifier_field: str = "doi",
        output_subdir: Optional[str] = None,
        continue_on_error: bool = True
    ) -> Dict[str, Any]:
        """
        Download multiple papers in batch.

        Args:
            papers: List of paper dicts with identifier field
            identifier_field: Field name containing identifier ("doi", "pmid", or "title")
            output_subdir: Optional subdirectory name within output_dir
            continue_on_error: Continue downloading even if some papers fail

        Returns:
            Dict with:
                - total: Total papers attempted
                - successful: Number of successful downloads
                - failed: Number of failed downloads
                - results: List of DownloadResult objects

        Example:
            >>> downloader = PaperDownloader()
            >>> papers = [
            ...     {"doi": "10.1145/3375633", "title": "Paper 1"},
            ...     {"doi": "10.1145/2785956.2787496", "title": "Paper 2"}
            ... ]
            >>> result = downloader.batch_download(papers, identifier_field="doi")
            >>> print(f"Downloaded {result['successful']}/{result['total']} papers")
        """
        # Determine output directory
        output_dir = self.output_dir
        if output_subdir:
            output_dir = output_dir / output_subdir
            output_dir.mkdir(parents=True, exist_ok=True)

        # Determine identifier type
        identifier_type_map = {
            "doi": "doi",
            "pmid": "pmid",
            "pubmed_id": "pmid",
            "title": "title"
        }
        identifier_type = identifier_type_map.get(identifier_field.lower(), "doi")

        results = []
        successful = 0
        failed = 0

        logger.info(f"Starting batch download of {len(papers)} papers")

        for i, paper in enumerate(papers, 1):
            identifier = paper.get(identifier_field)

            if not identifier:
                logger.warning(
                    f"Paper {i}/{len(papers)} missing {identifier_field} field, skipping"
                )
                failed += 1
                results.append(DownloadResult(
                    identifier="",
                    identifier_type=identifier_type,
                    success=False,
                    error=f"Missing {identifier_field} field"
                ))
                continue

            logger.info(f"\n[{i}/{len(papers)}] Processing: {identifier}")

            # Download paper
            result = self._download_paper(
                identifier=str(identifier),
                identifier_type=identifier_type,
                output_path=str(output_dir)
            )

            results.append(result)

            if result.success:
                successful += 1
                logger.info(f"✅ Success ({successful}/{i} so far)")
            else:
                failed += 1
                logger.error(f"❌ Failed ({failed}/{i} so far): {result.error}")

                if not continue_on_error:
                    logger.error("Stopping batch download due to error")
                    break

        # Summary
        summary = {
            "total": len(papers),
            "successful": successful,
            "failed": failed,
            "results": results
        }

        logger.info(f"\n{'=' * 60}")
        logger.info("Batch Download Summary")
        logger.info(f"{'=' * 60}")
        logger.info(f"Total: {summary['total']}")
        logger.info(f"Successful: {summary['successful']}")
        logger.info(f"Failed: {summary['failed']}")
        logger.info(f"Success Rate: {successful/len(papers)*100:.1f}%")

        return summary


def download_papers_for_lead(
    lead_id: str,
    papers: List[Dict[str, Any]],
    output_dir: str = "/home/julius/98_storage/Optoleads",
    identifier_field: str = "doi",
    save_to_db: bool = True
) -> Dict[str, Any]:
    """
    Download all papers associated with a lead.

    Args:
        lead_id: Lead ID for organizing downloads
        papers: List of paper dicts
        output_dir: Base output directory (default: /home/julius/98_storage/Optoleads)
        identifier_field: Field containing paper identifier
        save_to_db: Whether to save PDF filepaths to MongoDB

    Returns:
        Download summary dict

    Example:
        >>> papers = lead.get("publications", [])
        >>> result = download_papers_for_lead(
        ...     lead_id=str(lead["_id"]),
        ...     papers=papers
        ... )
    """
    downloader = PaperDownloader(output_dir=output_dir, save_to_db=save_to_db)

    # Create subdirectory for this lead
    result = downloader.batch_download(
        papers=papers,
        identifier_field=identifier_field,
        output_subdir=f"lead_{lead_id}"
    )

    return result


def download_papers_from_database(
    query: Dict[str, Any] = None,
    limit: int = None,
    output_dir: str = "/home/julius/98_storage/Optoleads",
    identifier_field: str = "doi",
    save_to_db: bool = True
) -> Dict[str, Any]:
    """
    Download papers from leads in the database.

    Args:
        query: MongoDB query to filter leads
        limit: Max number of leads to process
        output_dir: Base output directory (default: /home/julius/98_storage/Optoleads)
        identifier_field: Field containing paper identifier
        save_to_db: Whether to save PDF filepaths to MongoDB

    Returns:
        Overall summary dict

    Example:
        >>> # Download papers for all decision makers
        >>> result = download_papers_from_database(
        ...     query={"seniority": "decision_maker"},
        ...     limit=10
        ... )
    """
    from db.connection import get_db

    db = get_db()
    leads_collection = db.leads

    # Build query
    if query is None:
        query = {}

    # Only get leads with publications
    query["publications"] = {"$exists": True, "$ne": []}

    # Find leads
    cursor = leads_collection.find(query)
    if limit:
        cursor = cursor.limit(limit)

    leads = list(cursor)
    logger.info(f"Found {len(leads)} leads with publications")

    if not leads:
        return {
            "leads_processed": 0,
            "total_papers": 0,
            "successful_downloads": 0,
            "failed_downloads": 0
        }

    # Download papers for each lead
    downloader = PaperDownloader(output_dir=output_dir, save_to_db=save_to_db)

    total_successful = 0
    total_failed = 0
    total_papers = 0

    for i, lead in enumerate(leads, 1):
        lead_id = str(lead["_id"])
        publications = lead.get("publications", [])

        logger.info(f"\n[{i}/{len(leads)}] Processing lead: {lead.get('name', lead_id)}")
        logger.info(f"  Publications: {len(publications)}")

        if not publications:
            continue

        result = downloader.batch_download(
            papers=publications,
            identifier_field=identifier_field,
            output_subdir=f"lead_{lead_id}"
        )

        total_papers += result["total"]
        total_successful += result["successful"]
        total_failed += result["failed"]

    # Overall summary
    summary = {
        "leads_processed": len(leads),
        "total_papers": total_papers,
        "successful_downloads": total_successful,
        "failed_downloads": total_failed,
        "success_rate": f"{total_successful/total_papers*100:.1f}%" if total_papers > 0 else "0%"
    }

    logger.info(f"\n{'=' * 60}")
    logger.info("Overall Summary")
    logger.info(f"{'=' * 60}")
    for key, value in summary.items():
        logger.info(f"{key}: {value}")

    return summary


def update_scihub_domains(mode: Literal["crawl", "search"] = "crawl"):
    """
    Update available SciHub domains.

    This should be run periodically to ensure access to working SciHub domains.

    Args:
        mode: Update mode - "crawl" (fast, recommended) or "search" (slow, thorough)

    Example:
        >>> update_scihub_domains(mode="crawl")
    """
    import subprocess

    logger.info(f"Updating SciHub domains with mode: {mode}")

    try:
        result = subprocess.run(
            ["scidownl", "domain.update", "--mode", mode],
            capture_output=True,
            text=True,
            timeout=300  # 5 minute timeout
        )

        if result.returncode == 0:
            logger.info("Successfully updated SciHub domains")
            logger.info(result.stdout)
        else:
            logger.error(f"Failed to update domains: {result.stderr}")

    except subprocess.TimeoutExpired:
        logger.error("Domain update timed out after 5 minutes")
    except Exception as e:
        logger.error(f"Error updating domains: {e}")
