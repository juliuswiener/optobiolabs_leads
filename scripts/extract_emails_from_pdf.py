#!/usr/bin/env python3
"""
Extract email addresses from PDF files.

This script extracts all email addresses found in a PDF file and outputs them
in various formats (console, JSON, CSV).

Usage:
    python extract_emails_from_pdf.py input.pdf
    python extract_emails_from_pdf.py input.pdf --output emails.json
    python extract_emails_from_pdf.py input.pdf --format csv --output emails.csv
    python extract_emails_from_pdf.py *.pdf --output all_emails.json
"""

import re
import json
import csv
import sys
from pathlib import Path
from typing import List, Dict, Set, Any
import argparse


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
        return text
    except ImportError:
        pass

    # Try PyPDF2
    try:
        from PyPDF2 import PdfReader

        reader = PdfReader(pdf_path)
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        return text
    except ImportError:
        pass

    # Try pypdf
    try:
        from pypdf import PdfReader

        reader = PdfReader(pdf_path)
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        return text
    except ImportError:
        pass

    raise ImportError(
        "No PDF library available. Please install one of: pdfplumber, PyPDF2, pypdf\n"
        "  pip install pdfplumber  (recommended)\n"
        "  pip install PyPDF2\n"
        "  pip install pypdf"
    )


def extract_emails_from_text(text: str) -> List[str]:
    """
    Extract email addresses from text using regex.

    Args:
        text: Text to search for emails

    Returns:
        List of unique email addresses found
    """
    # Comprehensive email regex pattern
    # Matches most valid email formats
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'

    emails = re.findall(email_pattern, text)

    # Remove duplicates while preserving order
    seen = set()
    unique_emails = []
    for email in emails:
        email_lower = email.lower()
        if email_lower not in seen:
            seen.add(email_lower)
            unique_emails.append(email)

    return unique_emails


def extract_emails_from_pdf(pdf_path: Path) -> Dict[str, Any]:
    """
    Extract emails from a PDF file.

    Args:
        pdf_path: Path to PDF file

    Returns:
        Dict with:
            - file: PDF filename
            - path: Full path to PDF
            - emails: List of email addresses
            - count: Number of emails found
            - error: Error message if extraction failed
    """
    result = {
        "file": pdf_path.name,
        "path": str(pdf_path.absolute()),
        "emails": [],
        "count": 0,
        "error": None
    }

    try:
        # Extract text from PDF
        text = extract_text_from_pdf(pdf_path)

        # Extract emails from text
        emails = extract_emails_from_text(text)

        result["emails"] = emails
        result["count"] = len(emails)

    except Exception as e:
        result["error"] = str(e)

    return result


def process_pdf_files(
    pdf_paths: List[Path],
    output_path: Path = None,
    output_format: str = "console",
    verbose: bool = False
) -> List[Dict[str, Any]]:
    """
    Process multiple PDF files and extract emails.

    Args:
        pdf_paths: List of PDF file paths
        output_path: Optional output file path
        output_format: Output format (console, json, csv)
        verbose: Show detailed progress

    Returns:
        List of extraction results
    """
    results = []

    for pdf_path in pdf_paths:
        if verbose:
            print(f"Processing: {pdf_path.name}...", file=sys.stderr)

        result = extract_emails_from_pdf(pdf_path)
        results.append(result)

        if verbose:
            if result["error"]:
                print(f"  ❌ Error: {result['error']}", file=sys.stderr)
            else:
                print(f"  ✅ Found {result['count']} emails", file=sys.stderr)

    # Output results
    if output_format == "console":
        print_console_output(results)
    elif output_format == "json":
        output_json(results, output_path)
    elif output_format == "csv":
        output_csv(results, output_path)

    return results


def print_console_output(results: List[Dict[str, Any]]):
    """Print results to console in readable format."""
    total_emails = 0
    all_emails = set()

    for result in results:
        print(f"\n{'=' * 60}")
        print(f"File: {result['file']}")
        print(f"Path: {result['path']}")
        print(f"{'=' * 60}")

        if result["error"]:
            print(f"❌ Error: {result['error']}")
            continue

        if result["count"] == 0:
            print("No emails found")
        else:
            print(f"Found {result['count']} email(s):\n")
            for email in result["emails"]:
                print(f"  • {email}")
                all_emails.add(email.lower())
            total_emails += result["count"]

    # Summary
    if len(results) > 1:
        print(f"\n{'=' * 60}")
        print("SUMMARY")
        print(f"{'=' * 60}")
        print(f"Files processed: {len(results)}")
        print(f"Total emails found: {total_emails}")
        print(f"Unique emails: {len(all_emails)}")


def output_json(results: List[Dict[str, Any]], output_path: Path = None):
    """Output results as JSON."""
    output_data = {
        "files_processed": len(results),
        "total_emails": sum(r["count"] for r in results),
        "results": results
    }

    json_str = json.dumps(output_data, indent=2)

    if output_path:
        with open(output_path, 'w') as f:
            f.write(json_str)
        print(f"✅ Saved to: {output_path}")
    else:
        print(json_str)


def output_csv(results: List[Dict[str, Any]], output_path: Path = None):
    """Output results as CSV."""
    # Flatten results into rows
    rows = []
    for result in results:
        if result["error"]:
            rows.append({
                "file": result["file"],
                "path": result["path"],
                "email": "",
                "error": result["error"]
            })
        else:
            for email in result["emails"]:
                rows.append({
                    "file": result["file"],
                    "path": result["path"],
                    "email": email,
                    "error": ""
                })

    if not rows:
        print("No data to write")
        return

    fieldnames = ["file", "path", "email", "error"]

    if output_path:
        with open(output_path, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        print(f"✅ Saved to: {output_path}")
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Extract email addresses from PDF files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Extract from single PDF (console output)
  python extract_emails_from_pdf.py paper.pdf

  # Extract from multiple PDFs
  python extract_emails_from_pdf.py paper1.pdf paper2.pdf paper3.pdf

  # Extract from all PDFs in current directory
  python extract_emails_from_pdf.py *.pdf

  # Save to JSON
  python extract_emails_from_pdf.py paper.pdf --format json --output emails.json

  # Save to CSV
  python extract_emails_from_pdf.py *.pdf --format csv --output all_emails.csv

  # Verbose mode (show progress)
  python extract_emails_from_pdf.py *.pdf --verbose
        """
    )

    parser.add_argument(
        "pdf_files",
        nargs="+",
        help="PDF file(s) to process (supports wildcards)"
    )

    parser.add_argument(
        "-o", "--output",
        type=Path,
        help="Output file path (stdout if not specified)"
    )

    parser.add_argument(
        "-f", "--format",
        choices=["console", "json", "csv"],
        default="console",
        help="Output format (default: console)"
    )

    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Show detailed progress"
    )

    args = parser.parse_args()

    # Convert file arguments to Path objects and validate
    pdf_paths = []
    for file_arg in args.pdf_files:
        path = Path(file_arg)
        if not path.exists():
            print(f"Error: File not found: {path}", file=sys.stderr)
            sys.exit(1)
        if not path.suffix.lower() == ".pdf":
            print(f"Warning: Not a PDF file (skipping): {path}", file=sys.stderr)
            continue
        pdf_paths.append(path)

    if not pdf_paths:
        print("Error: No valid PDF files specified", file=sys.stderr)
        sys.exit(1)

    # Process PDFs
    try:
        results = process_pdf_files(
            pdf_paths,
            output_path=args.output,
            output_format=args.format,
            verbose=args.verbose
        )

        # Exit with error code if all extractions failed
        if all(r["error"] for r in results):
            sys.exit(1)

    except KeyboardInterrupt:
        print("\n\nInterrupted by user", file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
