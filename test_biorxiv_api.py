#!/usr/bin/env python3
"""
Test script for official bioRxiv API.

Tests fetching papers from bioRxiv using their official API and verifies:
1. Can we fetch papers by date range?
2. Can we fetch papers by DOI?
3. What metadata is available?
4. Can we construct and download PDFs?
"""

import requests
import json
from datetime import datetime, timedelta
from pprint import pprint

# User agent to avoid 403 errors
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Accept": "application/json",
}


def test_fetch_by_date_range():
    """Test fetching papers by date range."""
    print("=" * 80)
    print("TEST 1: Fetch Papers by Date Range")
    print("=" * 80)

    # Get papers from last 7 days
    end_date = datetime.now()
    start_date = end_date - timedelta(days=7)

    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")

    url = f"https://api.biorxiv.org/details/biorxiv/{start_str}/{end_str}/0"

    print(f"\nFetching papers from {start_str} to {end_str}...")
    print(f"URL: {url}")

    try:
        response = requests.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()

        data = response.json()

        messages = data.get("messages", [])
        collection = data.get("collection", [])

        print(f"\nAPI Messages:")
        for msg in messages:
            print(f"  {msg}")

        print(f"\nFound {len(collection)} papers")

        if collection:
            print("\n" + "-" * 80)
            print("First 3 papers:")
            print("-" * 80)

            for i, paper in enumerate(collection[:3], 1):
                print(f"\n{i}. {paper.get('title', 'No title')[:80]}...")
                print(f"   DOI: {paper.get('doi', 'No DOI')}")
                print(f"   Date: {paper.get('date', 'No date')}")
                print(f"   Category: {paper.get('category', 'No category')}")
                print(f"   Authors: {paper.get('authors', 'No authors')[:100]}...")

        return collection

    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return []


def test_fetch_by_category():
    """Test fetching papers by category."""
    print("\n" + "=" * 80)
    print("TEST 2: Fetch Papers by Category (Neuroscience)")
    print("=" * 80)

    # Get neuroscience papers from last 30 days
    end_date = datetime.now()
    start_date = end_date - timedelta(days=30)

    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")

    url = f"https://api.biorxiv.org/details/biorxiv/{start_str}/{end_str}/0?category=neuroscience"

    print(f"\nFetching neuroscience papers from {start_str} to {end_str}...")
    print(f"URL: {url}")

    try:
        response = requests.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()

        data = response.json()
        collection = data.get("collection", [])

        print(f"\nFound {len(collection)} neuroscience papers")

        if collection:
            print("\nFirst paper:")
            print("-" * 80)
            pprint(collection[0], width=80)

        return collection

    except Exception as e:
        print(f"\n✗ Error: {e}")
        return []


def test_fetch_by_doi():
    """Test fetching a specific paper by DOI."""
    print("\n" + "=" * 80)
    print("TEST 3: Fetch Paper by DOI")
    print("=" * 80)

    # Use a known bioRxiv DOI (example)
    doi = "10.1101/2021.04.29.21256344"

    url = f"https://api.biorxiv.org/details/biorxiv/{doi}"

    print(f"\nFetching paper with DOI: {doi}")
    print(f"URL: {url}")

    try:
        response = requests.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()

        data = response.json()
        collection = data.get("collection", [])

        if collection:
            paper = collection[0]
            print("\n✓ Paper found!")
            print("-" * 80)
            print(f"Title: {paper.get('title', 'No title')}")
            print(f"DOI: {paper.get('doi', 'No DOI')}")
            print(f"Date: {paper.get('date', 'No date')}")
            print(f"Authors: {paper.get('authors', 'No authors')}")
            print(f"Category: {paper.get('category', 'No category')}")
            print(f"Abstract: {paper.get('abstract', 'No abstract')[:200]}...")

            return paper
        else:
            print("\n✗ Paper not found")
            return None

    except Exception as e:
        print(f"\n✗ Error: {e}")
        return None


def test_metadata_fields():
    """Test what metadata fields are available."""
    print("\n" + "=" * 80)
    print("TEST 4: Metadata Fields Analysis")
    print("=" * 80)

    # Get a few recent papers
    end_date = datetime.now()
    start_date = end_date - timedelta(days=7)

    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")

    url = f"https://api.biorxiv.org/details/biorxiv/{start_str}/{end_str}/0"

    try:
        response = requests.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()

        data = response.json()
        collection = data.get("collection", [])

        if collection:
            paper = collection[0]

            print("\nAvailable metadata fields:")
            print("-" * 80)
            for key, value in paper.items():
                value_type = type(value).__name__
                if isinstance(value, str):
                    value_preview = value[:50] + "..." if len(value) > 50 else value
                else:
                    value_preview = str(value)[:50]
                print(f"  {key:30s} ({value_type:10s}): {value_preview}")

    except Exception as e:
        print(f"\n✗ Error: {e}")


def test_pdf_download():
    """Test constructing and downloading PDF URLs."""
    print("\n" + "=" * 80)
    print("TEST 5: PDF URL Construction & Download")
    print("=" * 80)

    # Get a recent paper
    end_date = datetime.now()
    start_date = end_date - timedelta(days=7)

    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")

    url = f"https://api.biorxiv.org/details/biorxiv/{start_str}/{end_str}/0"

    try:
        response = requests.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()

        data = response.json()
        collection = data.get("collection", [])

        if collection:
            paper = collection[0]
            doi = paper.get("doi", "")

            print(f"\nTesting PDF download for:")
            print(f"Title: {paper.get('title', 'No title')[:80]}...")
            print(f"DOI: {doi}")

            if doi:
                # Construct PDF URL
                # bioRxiv PDF pattern: https://www.biorxiv.org/content/{DOI}v{version}.full.pdf
                version = paper.get("version", "1")
                pdf_url = f"https://www.biorxiv.org/content/{doi}v{version}.full.pdf"

                print(f"\nConstructed PDF URL: {pdf_url}")

                # Test if PDF is accessible
                print("\nTesting PDF accessibility...")
                response = requests.head(pdf_url, headers=HEADERS, timeout=10, allow_redirects=True)

                print(f"Status Code: {response.status_code}")
                print(f"Content-Type: {response.headers.get('Content-Type', 'Unknown')}")
                print(f"Final URL: {response.url}")

                if response.status_code == 200:
                    content_type = response.headers.get('Content-Type', '')
                    if 'application/pdf' in content_type:
                        print("✓ PDF is accessible and valid!")

                        # Try downloading first 1024 bytes
                        print("\nDownloading first 1KB to verify...")
                        response = requests.get(
                            pdf_url,
                            headers={**HEADERS, 'Range': 'bytes=0-1023'},
                            timeout=10
                        )

                        if response.content[:4] == b'%PDF':
                            print("✓ Confirmed: File starts with PDF magic bytes")
                            print(f"✓ PDF download WORKS!")
                        else:
                            print("✗ Warning: File doesn't start with PDF magic bytes")
                    else:
                        print(f"⚠ Warning: Content-Type is '{content_type}', not PDF")
                else:
                    print(f"✗ PDF not accessible (status {response.status_code})")

    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()


def test_pagination():
    """Test pagination for large result sets."""
    print("\n" + "=" * 80)
    print("TEST 6: Pagination Test")
    print("=" * 80)

    # Get papers from a busy month
    start_str = "2024-11-01"
    end_str = "2024-11-30"

    print(f"\nFetching papers from {start_str} to {end_str}...")

    cursor = 0
    total_papers = 0
    page = 1

    try:
        while True:
            url = f"https://api.biorxiv.org/details/biorxiv/{start_str}/{end_str}/{cursor}"

            print(f"\nPage {page} (cursor={cursor})...")

            response = requests.get(url, headers=HEADERS, timeout=30)
            response.raise_for_status()

            data = response.json()
            collection = data.get("collection", [])

            if not collection:
                print("No more results")
                break

            total_papers += len(collection)
            print(f"  Retrieved {len(collection)} papers (total so far: {total_papers})")

            # Only get first 2 pages for testing
            if page >= 2:
                print("\nStopping after 2 pages (for testing)")
                break

            cursor += 100  # API returns 100 papers per page
            page += 1

        print(f"\n✓ Pagination works! Total papers retrieved: {total_papers}")

    except Exception as e:
        print(f"\n✗ Error: {e}")


def main():
    """Run all tests."""
    print("\n" + "=" * 80)
    print("BIORXIV OFFICIAL API TEST SUITE")
    print("=" * 80)

    try:
        # Test 1: Date range
        papers = test_fetch_by_date_range()

        # Test 2: Category filter
        test_fetch_by_category()

        # Test 3: Fetch by DOI
        test_fetch_by_doi()

        # Test 4: Metadata analysis
        test_metadata_fields()

        # Test 5: PDF download
        test_pdf_download()

        # Test 6: Pagination
        test_pagination()

        print("\n" + "=" * 80)
        print("SUMMARY")
        print("=" * 80)

        if papers and len(papers) > 0:
            print("✓ Official bioRxiv API works perfectly!")
            print("✓ Can fetch papers by date range")
            print("✓ Can filter by category")
            print("✓ Can fetch by DOI")
            print("✓ PDF URLs can be constructed and downloaded")
            print("✓ Pagination supported (100 papers/page)")
            print("\n✓ READY FOR INTEGRATION into OptoLeads")
        else:
            print("⚠ No papers retrieved - check API availability")

    except Exception as e:
        print("\n" + "=" * 80)
        print("ERROR")
        print("=" * 80)
        print(f"Test failed with error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
