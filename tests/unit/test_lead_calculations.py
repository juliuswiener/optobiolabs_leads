"""
Quick test script for lead calculations.

Tests derived field calculations without requiring database access.
"""

from datetime import date, timedelta
from src.utils.lead_calculations import (
    calculate_publication_metrics,
    derive_seniority,
    calculate_data_quality_score,
    promote_extracted_profile_fields,
    enrich_lead_with_calculations,
)
from src.models.nested.seniority import Seniority


def test_publication_metrics():
    """Test publication metric calculations."""
    print("\n=== Testing Publication Metrics ===")

    # Create sample lead with publications
    lead = {
        "name": "Dr. Test Researcher",
        "publications": [
            {
                "article_mongo_id": "art1",
                "title": "Paper 1",
                "author_position": "first",
                "publication_date": date(2024, 1, 1),
            },
            {
                "article_mongo_id": "art2",
                "title": "Paper 2",
                "author_position": "last",
                "publication_date": date(2023, 6, 1),
            },
            {
                "article_mongo_id": "art3",
                "title": "Paper 3",
                "author_position": "middle",
                "publication_date": date(2022, 3, 1),
            },
        ]
    }

    metrics = calculate_publication_metrics(lead)

    print(f"Publication count: {metrics['publication_count']}")
    print(f"First author count: {metrics['first_author_count']}")
    print(f"Last author count: {metrics['last_author_count']}")
    print(f"Last publication date: {metrics['last_publication_date']}")
    print(f"Is active: {metrics['is_active']}")

    assert metrics['publication_count'] == 3, "Should count all 3 publications"
    assert metrics['first_author_count'] == 1, "Should count 1 first author"
    assert metrics['last_author_count'] == 1, "Should count 1 last author"
    assert metrics['is_active'] == True, "Should be active (published in 2024)"

    print("✓ Publication metrics test passed")


def test_seniority_derivation():
    """Test seniority classification."""
    print("\n=== Testing Seniority Derivation ===")

    # Test 1: Professor (decision maker)
    lead1 = {"job_title": "Professor of Biology", "last_author_count": 0}
    seniority1, signals1 = derive_seniority(lead1)
    print(f"\nTest 1 - Professor: {seniority1.value}")
    print(f"  Signals: {signals1}")
    assert seniority1 == Seniority.DECISION_MAKER

    # Test 2: PhD Student (junior)
    lead2 = {"job_title": "PhD Candidate", "first_author_count": 2, "last_author_count": 0}
    seniority2, signals2 = derive_seniority(lead2)
    print(f"\nTest 2 - PhD Student: {seniority2.value}")
    print(f"  Signals: {signals2}")
    assert seniority2 == Seniority.JUNIOR_INFLUENCER

    # Test 3: Postdoc (senior influencer)
    lead3 = {"job_title": "Postdoctoral Fellow", "first_author_count": 3, "last_author_count": 1}
    seniority3, signals3 = derive_seniority(lead3)
    print(f"\nTest 3 - Postdoc: {seniority3.value}")
    print(f"  Signals: {signals3}")
    assert seniority3 == Seniority.SENIOR_INFLUENCER

    # Test 4: Many last author papers (decision maker by publication pattern)
    lead4 = {"job_title": "Researcher", "last_author_count": 5}
    seniority4, signals4 = derive_seniority(lead4)
    print(f"\nTest 4 - Senior Researcher (5 last author): {seniority4.value}")
    print(f"  Signals: {signals4}")
    assert seniority4 == Seniority.DECISION_MAKER

    # Test 5: No information (unknown)
    lead5 = {"job_title": "", "first_author_count": 0, "last_author_count": 0}
    seniority5, signals5 = derive_seniority(lead5)
    print(f"\nTest 5 - No info: {seniority5.value}")
    print(f"  Signals: {signals5}")
    assert seniority5 == Seniority.UNKNOWN

    print("\n✓ Seniority derivation test passed")


def test_data_quality_score():
    """Test data quality scoring."""
    print("\n=== Testing Data Quality Score ===")

    # Test 1: High quality lead
    lead1 = {
        "email": "test@stanford.edu",
        "phone": "+1-650-555-1234",
        "seniority": Seniority.DECISION_MAKER.value,
        "job_title": "Professor",
        "research_areas": ["optogenetics", "neuroscience"],
        "department": "Bioengineering",
        "country": "US",
        "social": {"linkedin": "https://linkedin.com/in/test"},
        "is_active": True,
    }
    score1 = calculate_data_quality_score(lead1)
    print(f"\nHigh quality lead score: {score1}/100")
    assert score1 == 100, f"Expected 100, got {score1}"

    # Test 2: Low quality lead
    lead2 = {
        "name": "Unknown Researcher",
        "seniority": Seniority.UNKNOWN.value,
    }
    score2 = calculate_data_quality_score(lead2)
    print(f"Low quality lead score: {score2}/100")
    assert score2 == 5, f"Expected 5 (only is_active default), got {score2}"

    # Test 3: Medium quality lead
    lead3 = {
        "email": "researcher@uni.edu",
        "job_title": "Postdoc",
        "research_areas": ["biology"],
        "seniority": Seniority.SENIOR_INFLUENCER.value,
        "is_active": True,
    }
    score3 = calculate_data_quality_score(lead3)
    print(f"Medium quality lead score: {score3}/100")
    expected_score3 = 25 + 15 + 10 + 10 + 5  # email + seniority + title + research + active
    assert score3 == expected_score3, f"Expected {expected_score3}, got {score3}"

    print("\n✓ Data quality score test passed")


def test_field_promotion():
    """Test field promotion from extracted_profile."""
    print("\n=== Testing Field Promotion ===")

    lead = {
        "name": "Dr. Test",
        "extracted_profile": {
            "role": "Assistant Professor",
            "department": "Computer Science",
            "research_group": "AI Lab",
            "research_fields": ["machine learning", "computer vision"],
            "social_media": [
                {"platform": "twitter", "url": "https://twitter.com/test"},
                {"platform": "github", "url": "https://github.com/test"},
            ],
        },
    }

    promoted = promote_extracted_profile_fields(lead)

    print(f"\nPromoted fields:")
    for key, value in promoted.items():
        print(f"  {key}: {value}")

    assert promoted["job_title"] == "Assistant Professor"
    assert promoted["department"] == "Computer Science"
    assert promoted["lab_name"] == "AI Lab"
    assert promoted["research_areas"] == ["machine learning", "computer vision"]
    assert promoted["social"]["twitter"] == "https://twitter.com/test"
    assert promoted["social"]["github"] == "https://github.com/test"

    print("\n✓ Field promotion test passed")


def test_full_enrichment():
    """Test complete enrichment pipeline."""
    print("\n=== Testing Full Enrichment ===")

    lead = {
        "name": "Dr. Jane Smith",
        "email": "jane@stanford.edu",
        "publications": [
            {
                "article_mongo_id": "art1",
                "title": "Paper 1",
                "author_position": "last",
                "publication_date": date.today() - timedelta(days=100),
            },
            {
                "article_mongo_id": "art2",
                "title": "Paper 2",
                "author_position": "last",
                "publication_date": date.today() - timedelta(days=200),
            },
            {
                "article_mongo_id": "art3",
                "title": "Paper 3",
                "author_position": "last",
                "publication_date": date.today() - timedelta(days=300),
            },
        ],
        "extracted_profile": {
            "role": "Professor",
            "department": "Neuroscience",
            "research_fields": ["optogenetics"],
        },
        "research_areas": [],  # Empty, should be promoted
        "department": None,  # Empty, should be promoted
        "job_title": None,  # Empty, should be promoted
    }

    enriched = enrich_lead_with_calculations(lead)

    print(f"\nEnriched lead:")
    print(f"  Name: {enriched['name']}")
    print(f"  Publication count: {enriched['publication_count']}")
    print(f"  Last author count: {enriched['last_author_count']}")
    print(f"  Job title: {enriched.get('job_title')}")
    print(f"  Department: {enriched.get('department')}")
    print(f"  Research areas: {enriched.get('research_areas')}")
    print(f"  Seniority: {enriched['seniority']}")
    print(f"  Seniority signals: {enriched['seniority_signals']}")
    print(f"  Is PI: {enriched['is_pi']}")
    print(f"  Data quality score: {enriched['data_quality_score']}/100")
    print(f"  Is active: {enriched['is_active']}")

    # Verify enrichment
    assert enriched['publication_count'] == 3
    assert enriched['last_author_count'] == 3
    assert enriched['job_title'] == "Professor"  # Promoted
    assert enriched['department'] == "Neuroscience"  # Promoted
    assert enriched['research_areas'] == ["optogenetics"]  # Promoted
    assert enriched['seniority'] == Seniority.DECISION_MAKER.value  # 3 last author + Professor
    assert enriched['is_pi'] == True
    assert enriched['is_active'] == True
    assert enriched['data_quality_score'] > 50  # Should have reasonable score

    print("\n✓ Full enrichment test passed")


if __name__ == "__main__":
    print("=" * 60)
    print("Lead Calculations Test Suite")
    print("=" * 60)

    try:
        test_publication_metrics()
        test_seniority_derivation()
        test_data_quality_score()
        test_field_promotion()
        test_full_enrichment()

        print("\n" + "=" * 60)
        print("✅ ALL TESTS PASSED")
        print("=" * 60)

    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        raise

    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        raise
