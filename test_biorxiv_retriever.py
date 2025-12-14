#!/usr/bin/env python3
"""
Test script for biorxiv_retriever package.

Tests fetching optogenetics papers from bioRxiv and checks:
1. Can we search and get results?
2. What metadata is available?
3. Are PDF URLs included?
4. Can we download PDFs?
"""

from biorxiv_retriever import BiorxivRetriever
import json
from pprint import pprint

def test_basic_search():
    """Test basic search functionality."""
    print("=" * 80)
    print("TEST 1: Basic Search - 'optogenetics'")
    print("=" * 80)

    br = BiorxivRetriever()

    # Search for optogenetics papers (limit to 5 for testing)
    print("\nSearching for 'optogenetics' papers (limit 5)...")
    papers = br.query('optogenetics', metadata=True, full_text=False)

    # Limit to first 5 for testing
    papers = papers[:5] if len(papers) > 5 else papers

    print(f"\nFound {len(papers)} papers (showing first 5)")
    print("\n" + "-" * 80)

    for i, paper in enumerate(papers, 1):
        print(f"\n{i}. {paper.get('title', 'No title')}")
        print(f"   URL: {paper.get('biorxiv_url', 'No URL')}")
        print(f"   Posted: {paper.get('posted', 'No date')}")
        print(f"   Abstract length: {len(paper.get('abstract', ''))} chars")

        # Check for PDF URL
        biorxiv_url = paper.get('biorxiv_url', '')
        if biorxiv_url:
            # bioRxiv PDF URLs are typically: {url}.full.pdf
            pdf_url = f"{biorxiv_url}.full.pdf"
            print(f"   PDF URL (constructed): {pdf_url}")

    return papers


def test_metadata_detail():
    """Test what metadata fields are available."""
    print("\n" + "=" * 80)
    print("TEST 2: Detailed Metadata Analysis")
    print("=" * 80)

    br = BiorxivRetriever()
    papers = br.query('optogenetics channelrhodopsin', metadata=True, full_text=False)

    if papers:
        print("\nAnalyzing first paper metadata...")
        print("\nAvailable fields:")
        print(json.dumps(papers[0], indent=2)[:1000] + "...")

        print("\n\nKey fields:")
        for key in papers[0].keys():
            value = papers[0][key]
            if isinstance(value, str):
                value_preview = value[:100] + "..." if len(value) > 100 else value
            else:
                value_preview = value
            print(f"  - {key}: {type(value).__name__} = {value_preview}")


def test_pdf_download():
    """Test if we can construct and verify PDF URLs."""
    print("\n" + "=" * 80)
    print("TEST 3: PDF URL Construction & Availability")
    print("=" * 80)

    import requests

    br = BiorxivRetriever()
    papers = br.query('optogenetics', metadata=True, full_text=False)

    if papers:
        paper = papers[0]
        biorxiv_url = paper.get('biorxiv_url', '')

        print(f"\nTesting PDF download for:")
        print(f"Title: {paper.get('title', 'No title')[:80]}...")
        print(f"URL: {biorxiv_url}")

        if biorxiv_url:
            # Construct PDF URL
            pdf_url = f"{biorxiv_url}.full.pdf"

            print(f"\nConstructed PDF URL: {pdf_url}")

            # Test if PDF is accessible
            try:
                response = requests.head(pdf_url, timeout=10, allow_redirects=True)
                print(f"\nPDF Status Code: {response.status_code}")
                print(f"Content-Type: {response.headers.get('Content-Type', 'Unknown')}")

                if response.status_code == 200:
                    print("✓ PDF is accessible!")
                    content_type = response.headers.get('Content-Type', '')
                    if 'application/pdf' in content_type:
                        print("✓ Content-Type confirms it's a PDF")
                    else:
                        print(f"⚠ Warning: Content-Type is '{content_type}', not PDF")
                else:
                    print(f"✗ PDF not accessible (status {response.status_code})")
            except Exception as e:
                print(f"✗ Error accessing PDF: {e}")


def test_rxivist_engine():
    """Test alternative Rxivist search engine."""
    print("\n" + "=" * 80)
    print("TEST 4: Rxivist Search Engine (alternative)")
    print("=" * 80)

    try:
        br = BiorxivRetriever(search_engine='rxivist')
        papers = br.query('optogenetics', metadata=True, full_text=False)

        print(f"\nFound {len(papers)} papers via Rxivist")
        if papers:
            print("\nFirst paper:")
            pprint(papers[0])
    except Exception as e:
        print(f"\n⚠ Rxivist test failed: {e}")
        print("(This is optional - default search engine should work)")


def main():
    """Run all tests."""
    print("\n" + "=" * 80)
    print("BIORXIV RETRIEVER TEST SUITE")
    print("=" * 80)

    try:
        # Test 1: Basic search
        papers = test_basic_search()

        # Test 2: Metadata analysis
        test_metadata_detail()

        # Test 3: PDF download
        test_pdf_download()

        # Test 4: Alternative search engine
        test_rxivist_engine()

        print("\n" + "=" * 80)
        print("SUMMARY")
        print("=" * 80)
        print("✓ All tests completed")
        print("\nRecommendation:")
        if papers and len(papers) > 0:
            print("✓ biorxiv_retriever works well for OptoLeads use case")
            print("✓ Ready for integration into main codebase")
        else:
            print("⚠ No papers found - may need to adjust query or check API")

    except Exception as e:
        print("\n" + "=" * 80)
        print("ERROR")
        print("=" * 80)
        print(f"Test failed with error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
