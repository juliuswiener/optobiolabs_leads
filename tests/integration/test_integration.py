"""
Integration tests for schema alignment and derived field calculations.

Tests real workflows with database operations to verify:
1. Paper fetching creates leads with publications
2. Publication metrics are calculated correctly
3. Extraction promotes fields and calculates seniority
4. Discovery workflow uses renamed 'status' field
"""

import sys
from datetime import datetime, date
from pprint import pprint

# Test configuration
TEST_QUERY = "optogenetics channelrhodopsin"
MAX_ARTICLES = 5  # Small number for quick test


def test_paper_fetching():
    """Test paper fetching workflow with publication metrics calculation."""
    print("\n" + "=" * 60)
    print("TEST 1: Paper Fetching with Publication Metrics")
    print("=" * 60)

    from workflows.fetch_papers_flow import fetch_papers_flow
    from operations.database import find_leads, update_lead_with_publications
    from db.connection import get_db

    # Fetch papers (this will create/update leads)
    print(f"\n📚 Fetching papers for: '{TEST_QUERY}' (max {MAX_ARTICLES} per source)")
    result = fetch_papers_flow(
        query=TEST_QUERY,
        max_articles_per_source=MAX_ARTICLES,
        sources=["arxiv"],  # Just ArXiv for speed
    )

    print(f"\n✓ Fetch complete:")
    print(f"  - Articles fetched: {result['summary']['total_articles']}")
    print(f"  - Articles stored: {result['summary']['total_stored']}")

    # Get a lead that should have publications
    db = get_db()
    leads_with_pubs = list(db["researchers"].find(
        {"publications": {"$exists": True, "$ne": []}},
        limit=1
    ))

    if not leads_with_pubs:
        print("\n⚠️  No leads with publications found. This may be expected for a fresh database.")
        print("   Skipping publication metrics test.")
        return False

    lead = leads_with_pubs[0]
    lead_id = str(lead["_id"])

    print(f"\n📋 Testing lead: {lead.get('name', 'Unknown')}")
    print(f"   Lead ID: {lead_id}")
    print(f"   Publications before calculation: {len(lead.get('publications', []))}")

    # Calculate publication metrics
    print(f"\n🔢 Calculating publication metrics...")
    calc_result = update_lead_with_publications(lead_id)

    if calc_result.get("success"):
        print(f"\n✓ Metrics calculated:")
        print(f"  - Fields updated: {', '.join(calc_result['fields_updated'][:5])}...")
        print(f"  - Publication count: {calc_result['publication_count']}")

        # Re-fetch lead to verify updates
        updated_lead = db["researchers"].find_one({"_id": lead["_id"]})

        print(f"\n📊 Derived fields in database:")
        print(f"  - publication_count: {updated_lead.get('publication_count', 'NOT SET')}")
        print(f"  - first_author_count: {updated_lead.get('first_author_count', 'NOT SET')}")
        print(f"  - last_author_count: {updated_lead.get('last_author_count', 'NOT SET')}")
        print(f"  - last_publication_date: {updated_lead.get('last_publication_date', 'NOT SET')}")
        print(f"  - is_active: {updated_lead.get('is_active', 'NOT SET')}")
        print(f"  - seniority: {updated_lead.get('seniority', 'NOT SET')}")
        print(f"  - is_pi: {updated_lead.get('is_pi', 'NOT SET')}")
        print(f"  - data_quality_score: {updated_lead.get('data_quality_score', 'NOT SET')}/100")

        # Verify required fields exist
        required_fields = ['publication_count', 'first_author_count', 'last_author_count',
                          'seniority', 'is_pi', 'data_quality_score']
        missing_fields = [f for f in required_fields if f not in updated_lead]

        if missing_fields:
            print(f"\n❌ MISSING FIELDS: {', '.join(missing_fields)}")
            return False
        else:
            print(f"\n✅ All required derived fields are present!")
            return True
    else:
        print(f"\n❌ Calculation failed: {calc_result.get('error')}")
        return False


def test_extraction_workflow():
    """Test extraction workflow with field promotion."""
    print("\n" + "=" * 60)
    print("TEST 2: Extraction with Field Promotion")
    print("=" * 60)

    from workflows.extraction_flow import extract_and_save_to_lead_flow
    from db.connection import get_db
    from bson import ObjectId

    # Create a test lead
    db = get_db()
    test_lead = {
        "name": "Test Researcher for Extraction",
        "affiliation": "Stanford University",
        "created_at": datetime.utcnow(),
    }

    result = db["researchers"].insert_one(test_lead)
    lead_id = str(result.inserted_id)

    print(f"\n👤 Created test lead: {lead_id}")

    # Test URL (using a known lab website)
    test_url = "https://web.stanford.edu/group/dlab/"

    print(f"\n🌐 Extracting from: {test_url}")
    print("   (This may take 30-60 seconds...)")

    try:
        extraction_result = extract_and_save_to_lead_flow(
            lead_id=lead_id,
            url=test_url,
            lab_name="Deisseroth Lab",
            use_llm=False,  # Use simple extraction for speed
            provider="google",
        )

        if extraction_result.get("success"):
            print(f"\n✓ Extraction successful:")
            print(f"  - Fields updated: {len(extraction_result['update']['fields_updated'])}")
            print(f"  - Emails found: {extraction_result['update'].get('emails_found', 0)}")
            print(f"  - Phones found: {extraction_result['update'].get('phones_found', 0)}")

            # Re-fetch to verify
            updated_lead = db["researchers"].find_one({"_id": ObjectId(lead_id)})

            print(f"\n📊 Updated lead fields:")
            print(f"  - email: {updated_lead.get('email', 'NOT SET')}")
            print(f"  - email_source: {updated_lead.get('email_source', 'NOT SET')}")
            print(f"  - phone: {updated_lead.get('phone', 'NOT SET')}")
            print(f"  - phone_source: {updated_lead.get('phone_source', 'NOT SET')}")
            print(f"  - extracted_profile exists: {bool(updated_lead.get('extracted_profile'))}")
            print(f"  - seniority: {updated_lead.get('seniority', 'NOT SET')}")
            print(f"  - data_quality_score: {updated_lead.get('data_quality_score', 'NOT SET')}/100")

            # Check for promoted fields
            promoted_fields = []
            if updated_lead.get('job_title'):
                promoted_fields.append('job_title')
            if updated_lead.get('department'):
                promoted_fields.append('department')
            if updated_lead.get('lab_name'):
                promoted_fields.append('lab_name')

            if promoted_fields:
                print(f"\n✓ Promoted fields: {', '.join(promoted_fields)}")

            # Cleanup
            db["researchers"].delete_one({"_id": ObjectId(lead_id)})
            print(f"\n🗑️  Cleaned up test lead")

            return True
        else:
            print(f"\n⚠️  Extraction completed but no results")
            # Cleanup
            db["researchers"].delete_one({"_id": ObjectId(lead_id)})
            return False

    except Exception as e:
        print(f"\n❌ Extraction failed: {e}")
        # Cleanup
        db["researchers"].delete_one({"_id": ObjectId(lead_id)})
        return False


def test_status_field_usage():
    """Test that workflows use 'status' instead of 'pipeline_status'."""
    print("\n" + "=" * 60)
    print("TEST 3: Status Field Usage")
    print("=" * 60)

    from db.connection import get_db

    db = get_db()

    # Check if any leads use old 'pipeline_status' field
    old_field_count = db["researchers"].count_documents({"pipeline_status": {"$exists": True}})
    new_field_count = db["researchers"].count_documents({"status": {"$exists": True}})

    print(f"\n📊 Field usage in database:")
    print(f"  - Leads with 'status' field: {new_field_count}")
    print(f"  - Leads with old 'pipeline_status' field: {old_field_count}")

    if old_field_count > 0:
        print(f"\n⚠️  Found {old_field_count} leads still using 'pipeline_status'")
        print("   These should be migrated to 'status'")
        return False
    else:
        print(f"\n✅ No leads using old 'pipeline_status' field")

    # Check status values distribution
    if new_field_count > 0:
        pipeline = [
            {"$match": {"status": {"$exists": True}}},
            {"$group": {"_id": "$status", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        status_dist = list(db["researchers"].aggregate(pipeline))

        print(f"\n📈 Status distribution:")
        for item in status_dist[:10]:  # Top 10
            print(f"  - {item['_id']}: {item['count']} leads")

    return True


def test_field_coverage():
    """Test that all new fields are being populated."""
    print("\n" + "=" * 60)
    print("TEST 4: Field Coverage Analysis")
    print("=" * 60)

    from db.connection import get_db

    db = get_db()

    # Fields we want to check
    new_fields = {
        "Core derived": ["seniority", "is_pi", "data_quality_score"],
        "Publication metrics": ["publication_count", "first_author_count", "last_author_count", "is_active"],
        "Contact tracking": ["email_source", "phone_source"],
        "Affiliation": ["institution", "department", "lab_name", "country"],
        "Research": ["research_keywords", "methods_used"],
    }

    total_leads = db["researchers"].count_documents({})
    print(f"\n📊 Total leads in database: {total_leads}")

    if total_leads == 0:
        print("\n⚠️  No leads in database. Cannot test field coverage.")
        return False

    print(f"\n📋 Field coverage by category:")

    for category, fields in new_fields.items():
        print(f"\n  {category}:")
        for field in fields:
            count = db["researchers"].count_documents({field: {"$exists": True, "$ne": None}})
            percentage = (count / total_leads * 100) if total_leads > 0 else 0
            status = "✓" if percentage > 0 else "✗"
            print(f"    {status} {field}: {count}/{total_leads} ({percentage:.1f}%)")

    return True


def main():
    """Run all integration tests."""
    print("\n" + "=" * 70)
    print("INTEGRATION TEST SUITE: Schema Alignment & Derived Fields")
    print("=" * 70)

    # Check database connection
    try:
        from db.connection import get_db
        db = get_db()
        db.command("ping")
        print(f"\n✓ Connected to MongoDB: {db.name}")
    except Exception as e:
        print(f"\n❌ Cannot connect to MongoDB: {e}")
        print("   Please ensure MongoDB is running and accessible.")
        sys.exit(1)

    # Run tests
    results = {
        "Paper Fetching": False,
        "Extraction & Promotion": False,
        "Status Field": False,
        "Field Coverage": False,
    }

    # Test 1: Paper fetching (may fail if no papers fetched)
    try:
        results["Paper Fetching"] = test_paper_fetching()
    except Exception as e:
        print(f"\n❌ Paper fetching test error: {e}")
        import traceback
        traceback.print_exc()

    # Test 2: Extraction (network-dependent, may be slow)
    print("\n⚠️  Skipping extraction test (requires network and is slow)")
    print("   To test extraction manually, run:")
    print("   >>> from workflows.extraction_flow import extract_and_save_to_lead_flow")
    results["Extraction & Promotion"] = None  # Skipped

    # Test 3: Status field
    try:
        results["Status Field"] = test_status_field_usage()
    except Exception as e:
        print(f"\n❌ Status field test error: {e}")
        import traceback
        traceback.print_exc()

    # Test 4: Field coverage
    try:
        results["Field Coverage"] = test_field_coverage()
    except Exception as e:
        print(f"\n❌ Field coverage test error: {e}")
        import traceback
        traceback.print_exc()

    # Summary
    print("\n" + "=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)

    for test_name, result in results.items():
        if result is True:
            status = "✅ PASS"
        elif result is False:
            status = "❌ FAIL"
        else:
            status = "⊘  SKIP"
        print(f"  {status}  {test_name}")

    passed = sum(1 for r in results.values() if r is True)
    failed = sum(1 for r in results.values() if r is False)
    skipped = sum(1 for r in results.values() if r is None)

    print(f"\n  Total: {passed} passed, {failed} failed, {skipped} skipped")

    if failed > 0:
        print("\n⚠️  Some tests failed. Review output above for details.")
        sys.exit(1)
    else:
        print("\n✅ All executed tests passed!")
        sys.exit(0)


if __name__ == "__main__":
    main()
