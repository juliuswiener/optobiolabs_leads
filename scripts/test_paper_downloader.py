#!/usr/bin/env python3
"""
Test script for the Paper Downloader service.

This script tests the paper download functionality using sample papers.
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from operations.paper_downloader import PaperDownloader, update_scihub_domains


def test_single_doi():
    """Test downloading a single paper by DOI."""
    print("\n" + "=" * 60)
    print("TEST 1: Download Single Paper by DOI")
    print("=" * 60)

    downloader = PaperDownloader(output_dir="./test_papers")

    # Test with a known DOI
    doi = "10.1038/nature14539"  # CRISPR paper
    print(f"\nDownloading paper with DOI: {doi}")

    result = downloader.download_by_doi(doi)

    if result.success:
        print(f"✅ SUCCESS!")
        print(f"   Downloaded to: {result.output_path}")
        print(f"   Attempts: {result.attempts}")
    else:
        print(f"❌ FAILED")
        print(f"   Error: {result.error}")
        print(f"   Attempts: {result.attempts}")

    return result.success


def test_single_pmid():
    """Test downloading a single paper by PMID."""
    print("\n" + "=" * 60)
    print("TEST 2: Download Single Paper by PMID")
    print("=" * 60)

    downloader = PaperDownloader(output_dir="./test_papers")

    # Test with a known PMID
    pmid = 31395057  # Random neuroscience paper
    print(f"\nDownloading paper with PMID: {pmid}")

    result = downloader.download_by_pmid(pmid)

    if result.success:
        print(f"✅ SUCCESS!")
        print(f"   Downloaded to: {result.output_path}")
        print(f"   Attempts: {result.attempts}")
    else:
        print(f"❌ FAILED")
        print(f"   Error: {result.error}")
        print(f"   Attempts: {result.attempts}")

    return result.success


def test_batch_download():
    """Test batch downloading multiple papers."""
    print("\n" + "=" * 60)
    print("TEST 3: Batch Download Multiple Papers")
    print("=" * 60)

    downloader = PaperDownloader(output_dir="./test_papers")

    # Test papers
    papers = [
        {"doi": "10.1038/nature14539", "title": "CRISPR Paper"},
        {"doi": "10.1126/science.1259855", "title": "Optogenetics Paper"},
        {"doi": "10.1038/nrn.2017.151", "title": "Neural Networks Review"}
    ]

    print(f"\nBatch downloading {len(papers)} papers...")

    result = downloader.batch_download(
        papers=papers,
        identifier_field="doi",
        output_subdir="batch_test"
    )

    print(f"\n{'=' * 60}")
    print("Batch Download Results")
    print(f"{'=' * 60}")
    print(f"Total: {result['total']}")
    print(f"Successful: {result['successful']}")
    print(f"Failed: {result['failed']}")
    print(f"Success Rate: {result['successful']/result['total']*100:.1f}%")

    return result['successful'] > 0


def test_domain_update():
    """Test updating SciHub domains."""
    print("\n" + "=" * 60)
    print("TEST 4: Update SciHub Domains")
    print("=" * 60)

    print("\nUpdating SciHub domains (crawl mode)...")
    update_scihub_domains(mode="crawl")

    print("\n✅ Domain update completed")
    return True


def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("PAPER DOWNLOADER SERVICE - TEST SUITE")
    print("=" * 60)

    tests = [
        ("Domain Update", test_domain_update),
        ("Single DOI Download", test_single_doi),
        ("Single PMID Download", test_single_pmid),
        ("Batch Download", test_batch_download),
    ]

    results = {}

    for test_name, test_func in tests:
        try:
            success = test_func()
            results[test_name] = "✅ PASSED" if success else "❌ FAILED"
        except Exception as e:
            print(f"\n❌ TEST FAILED WITH EXCEPTION: {e}")
            results[test_name] = f"❌ ERROR: {e}"

    # Final Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)

    for test_name, result in results.items():
        print(f"{test_name}: {result}")

    passed = sum(1 for r in results.values() if r.startswith("✅"))
    total = len(results)
    print(f"\nTotal: {passed}/{total} tests passed")


if __name__ == "__main__":
    main()
