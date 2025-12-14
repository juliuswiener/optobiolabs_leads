#!/usr/bin/env python3
"""
Test script for NamSor API client.

Tests:
1. Basic name splitting (without country)
2. Geo-enhanced name splitting (with country)
3. Mixed batch (some with country, some without)
4. Error handling (empty names, invalid data)
"""

import sys
import logging
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

# Import directly to avoid triggering other dependencies
from operations import namsor_client
NamSorClient = namsor_client.NamSorClient

# Setup logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(levelname)-8s %(name)s: %(message)s'
)

logger = logging.getLogger(__name__)


def test_basic_split():
    """Test basic name splitting without country context."""
    print("\n" + "="*70)
    print("TEST 1: Basic Name Splitting (no country)")
    print("="*70)

    client = NamSorClient()

    names = [
        {"name": "Karl Deisseroth"},
        {"name": "Ed Boyden"},
        {"name": "Viviana Gradinaru"},
        {"name": "Feng Zhang"},
    ]

    logger.info("Testing basic split with 4 names...")
    results = client.split_names_batch(names, use_geo=False)

    print("\nResults:")
    for i, (name_dict, result) in enumerate(zip(names, results), 1):
        if result:
            print(f"{i}. {name_dict['name']:30s} → {result.first_name} | {result.last_name} (score: {result.score:.2f})")
        else:
            print(f"{i}. {name_dict['name']:30s} → FAILED")

    return all(r is not None for r in results)


def test_geo_split():
    """Test geo-enhanced name splitting with country context."""
    print("\n" + "="*70)
    print("TEST 2: Geo-Enhanced Name Splitting (with country)")
    print("="*70)

    client = NamSorClient()

    names = [
        {"name": "Karl Deisseroth", "countryIso2": "US"},
        {"name": "Ed Boyden", "countryIso2": "US"},
        {"name": "Ilka Diester", "countryIso2": "DE"},
        {"name": "Feng Zhang", "countryIso2": "US"},
    ]

    logger.info("Testing geo split with 4 names...")
    results = client.split_names_batch(names, use_geo=True)

    print("\nResults:")
    for i, (name_dict, result) in enumerate(zip(names, results), 1):
        if result:
            country = name_dict.get('countryIso2', 'N/A')
            print(f"{i}. {name_dict['name']:30s} ({country}) → {result.first_name} | {result.last_name} (score: {result.score:.2f})")
        else:
            print(f"{i}. {name_dict['name']:30s} → FAILED")

    return all(r is not None for r in results)


def test_mixed_batch():
    """Test mixed batch with some names having country and some not."""
    print("\n" + "="*70)
    print("TEST 3: Mixed Batch (some with country, some without)")
    print("="*70)

    client = NamSorClient()

    # Mixed: some have country, some don't
    names = [
        {"name": "Karl Deisseroth", "countryIso2": "US"},
        {"name": "Ed Boyden"},  # No country
        {"name": "Ilka Diester", "countryIso2": "DE"},
        {"name": "Feng Zhang"},  # No country
    ]

    logger.info("Testing mixed batch (will use basic endpoint since not all have country)...")
    results = client.split_names_batch(names, use_geo=False)

    print("\nResults:")
    for i, (name_dict, result) in enumerate(zip(names, results), 1):
        if result:
            country = name_dict.get('countryIso2', 'N/A')
            print(f"{i}. {name_dict['name']:30s} ({country}) → {result.first_name} | {result.last_name} (score: {result.score:.2f})")
        else:
            print(f"{i}. {name_dict['name']:30s} → FAILED")

    # Should have results (possibly None for failed names)
    return results is not None


def test_error_handling():
    """Test error handling with invalid/empty names."""
    print("\n" + "="*70)
    print("TEST 4: Error Handling (empty/invalid names)")
    print("="*70)

    client = NamSorClient()

    # Include some invalid names
    names = [
        {"name": "Karl Deisseroth", "countryIso2": "US"},
        {"name": ""},  # Empty name
        {"name": None},  # None name
        {"name": "   "},  # Whitespace only
        {"name": "Ed Boyden", "countryIso2": "US"},
    ]

    logger.info("Testing with invalid names (should filter them out)...")
    results = client.split_names_batch(names, use_geo=False)

    print("\nResults:")
    for i, (name_dict, result) in enumerate(zip(names, results), 1):
        name = name_dict.get('name', 'N/A')
        if result:
            print(f"{i}. {str(name):30s} → {result.first_name} | {result.last_name} (score: {result.score:.2f})")
        else:
            print(f"{i}. {str(name):30s} → SKIPPED/FAILED (expected)")

    # Should return 5 results (with None for invalid names)
    return len(results) == len(names)


def test_single_name():
    """Test single name split."""
    print("\n" + "="*70)
    print("TEST 5: Single Name Split")
    print("="*70)

    client = NamSorClient()

    test_names = [
        ("Karl Deisseroth", None),
        ("Ed Boyden", "US"),
        ("Ilka Diester", "DE"),
        ("Feng Zhang", "CN"),
    ]

    print("\nResults:")
    all_success = True
    for name, country in test_names:
        result = client.split_name(name, country)
        if result:
            country_str = f"({country})" if country else "(no country)"
            print(f"  {name:30s} {country_str:6s} → {result.first_name} | {result.last_name} (score: {result.score:.2f})")
        else:
            print(f"  {name:30s} → FAILED")
            all_success = False

    return all_success


def main():
    """Run all tests."""
    print("\n" + "="*70)
    print("NAMSOR CLIENT TEST SUITE")
    print("="*70)

    tests = [
        ("Basic Split", test_basic_split),
        ("Geo Split", test_geo_split),
        ("Mixed Batch", test_mixed_batch),
        ("Error Handling", test_error_handling),
        ("Single Name", test_single_name),
    ]

    results = {}
    for test_name, test_func in tests:
        try:
            success = test_func()
            results[test_name] = "✅ PASS" if success else "⚠️  PARTIAL"
        except Exception as e:
            logger.error(f"Test '{test_name}' failed with error: {e}", exc_info=True)
            results[test_name] = f"❌ FAIL: {e}"

    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    for test_name, result in results.items():
        print(f"{test_name:30s}: {result}")

    print("\n" + "="*70)

    # Exit code
    all_passed = all("✅" in r for r in results.values())
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
