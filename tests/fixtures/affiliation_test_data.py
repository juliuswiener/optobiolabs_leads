"""
Test fixtures and mock data for affiliation processing tests.

This module provides comprehensive test data for various affiliation scenarios,
mock StructuredAffiliation objects, and test utilities for the affiliation
processing test suite.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from src.shared.pydantic_models import StructuredAffiliation


class AffiliationTestData:
    """
    Centralized test data provider for affiliation processing tests.

    Provides realistic test cases covering various affiliation scenarios
    including edge cases, complex affiliations, and error conditions.
    """

    @staticmethod
    def get_sample_affiliation_strings() -> List[str]:
        """Get sample affiliation strings for testing."""
        return [
            "Department of Computer Science, Massachusetts Institute of Technology, Cambridge, MA 02139, USA",
            "Stanford University, Stanford, CA 94305",
            "University of California, Berkeley, Department of Electrical Engineering and Computer Sciences",
            "Harvard Medical School, Boston, Massachusetts, United States",
            "Department of Biology, University of Oxford, Oxford OX1 3RB, United Kingdom",
            "School of Medicine, Johns Hopkins University, Baltimore, MD 21218",
            "Bioengineering Department, University of Washington, Seattle, WA 98195",
            "MIT Computer Science and Artificial Intelligence Laboratory (CSAIL)",
            "Google Research, Mountain View, CA",
            "Department of Physics, California Institute of Technology, Pasadena, CA 91125",
        ]

    @staticmethod
    def get_sample_structured_affiliations() -> List[StructuredAffiliation]:
        """Get sample StructuredAffiliation objects for testing."""
        return [
            StructuredAffiliation(
                institution_name="Massachusetts Institute of Technology",
                department="Department of Computer Science",
                city="Cambridge",
                state="Massachusetts",
                country="United States",
                postal_code="02139",
                contact_email="info@csail.mit.edu",
                raw_text="Department of Computer Science, Massachusetts Institute of Technology, Cambridge, MA 02139, USA",
                confidence_score=0.95,
                extraction_method="gemini_ai",
                is_current=True,
            ),
            StructuredAffiliation(
                institution_name="Stanford University",
                department=None,
                city="Stanford",
                state="California",
                country="United States",
                postal_code="94305",
                contact_email=None,
                raw_text="Stanford University, Stanford, CA 94305",
                confidence_score=0.88,
                extraction_method="gemini_ai",
                is_current=True,
            ),
            StructuredAffiliation(
                institution_name="University of California, Berkeley",
                department="Department of Electrical Engineering and Computer Sciences",
                city="Berkeley",
                state="California",
                country="United States",
                postal_code=None,
                contact_email=None,
                raw_text="University of California, Berkeley, Department of Electrical Engineering and Computer Sciences",
                confidence_score=0.92,
                extraction_method="gemini_ai",
                is_current=True,
            ),
            StructuredAffiliation(
                institution_name="University of Oxford",
                department="Department of Biology",
                city="Oxford",
                state=None,
                country="United Kingdom",
                postal_code="OX1 3RB",
                contact_email=None,
                raw_text="Department of Biology, University of Oxford, Oxford OX1 3RB, United Kingdom",
                confidence_score=0.90,
                extraction_method="gemini_ai",
                is_current=True,
            ),
            StructuredAffiliation(
                institution_name="Google Research",
                department=None,
                city="Mountain View",
                state="California",
                country="United States",
                postal_code=None,
                contact_email=None,
                raw_text="Google Research, Mountain View, CA",
                confidence_score=0.85,
                extraction_method="gemini_ai",
                is_current=True,
            ),
        ]

    @staticmethod
    def get_edge_case_affiliations() -> List[StructuredAffiliation]:
        """Get edge case StructuredAffiliation objects for testing."""
        return [
            # Low confidence affiliation
            StructuredAffiliation(
                institution_name="Unknown Research Institute",
                department="Unclear Department",
                city=None,
                state=None,
                country=None,
                postal_code=None,
                contact_email=None,
                raw_text="Some unclear affiliation text",
                confidence_score=0.3,
                extraction_method="gemini_ai",
                is_current=True,
            ),
            # Minimal information
            StructuredAffiliation(
                institution_name="Test University",
                department=None,
                city=None,
                state=None,
                country=None,
                postal_code=None,
                contact_email=None,
                raw_text="Test University",
                confidence_score=0.75,
                extraction_method="gemini_ai",
                is_current=True,
            ),
            # Non-ASCII characters
            StructuredAffiliation(
                institution_name="Universität Göttingen",
                department="Institut für Informatik",
                city="Göttingen",
                state=None,
                country="Germany",
                postal_code="37073",
                contact_email=None,
                raw_text="Institut für Informatik, Universität Göttingen, 37073 Göttingen, Germany",
                confidence_score=0.88,
                extraction_method="gemini_ai",
                is_current=True,
            ),
            # Past affiliation
            StructuredAffiliation(
                institution_name="Former Research Institute",
                department="Old Department",
                city="Former City",
                state="Old State",
                country="Previous Country",
                postal_code=None,
                contact_email=None,
                raw_text="Former Research Institute, Old Department",
                confidence_score=0.80,
                extraction_method="gemini_ai",
                is_current=False,
            ),
        ]

    @staticmethod
    def get_sample_lead_data() -> List[Dict[str, Any]]:
        """Get sample lead documents for testing."""
        return [
            {
                "_id": "507f1f77bcf86cd799439011",
                "name": "Dr. John Smith",
                "email": "john.smith@mit.edu",
                "affiliation": "Department of Computer Science, MIT, Cambridge, MA",
                "role": "Professor",
                "research_areas": ["Machine Learning", "Artificial Intelligence"],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "test_data",
            },
            {
                "_id": "507f1f77bcf86cd799439012",
                "name": "Dr. Jane Doe",
                "email": "jane.doe@stanford.edu",
                "affiliations": ["Stanford University", "Google Research"],
                "role": "Associate Professor",
                "research_areas": ["Natural Language Processing"],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "test_data",
                "affiliation_processed": datetime.now(timezone.utc),
            },
            {
                "_id": "507f1f77bcf86cd799439013",
                "name": "Dr. Alice Johnson",
                "email": "alice.johnson@berkeley.edu",
                "affiliation": "UC Berkeley, EECS Department",
                "affiliations": ["University of California, Berkeley"],
                "role": "Assistant Professor",
                "research_areas": ["Computer Vision", "Robotics"],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "test_data",
            },
            {
                "_id": "507f1f77bcf86cd799439014",
                "name": "Dr. Bob Wilson",
                "email": "bob.wilson@oxford.ac.uk",
                "affiliations": ["University of Oxford", "DeepMind"],
                "organization_links": [
                    {
                        "organization_id": "507f1f77bcf86cd799439020",
                        "role": "Senior Researcher",
                        "department": "Computer Science",
                        "affiliation_source": "test_data",
                        "current": True,
                        "confidence_score": 0.95,
                        "raw_affiliation": "University of Oxford",
                        "linked_at": datetime.now(timezone.utc).isoformat(),
                    }
                ],
                "role": "Senior Researcher",
                "research_areas": ["Deep Learning"],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "test_data",
            },
            {
                "_id": "507f1f77bcf86cd799439015",
                "name": "Dr. Charlie Brown",
                "email": "charlie.brown@example.edu",
                "affiliation": "",  # Empty affiliation
                "role": "Postdoc",
                "research_areas": [],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "test_data",
            },
        ]

    @staticmethod
    def get_sample_organization_data() -> List[Dict[str, Any]]:
        """Get sample organization documents for testing."""
        return [
            {
                "_id": "507f1f77bcf86cd799439020",
                "name": "Massachusetts Institute of Technology",
                "canonical_name": "Massachusetts Institute of Technology",
                "name_variations": ["MIT", "Massachusetts Institute of Technology"],
                "organization_type": "university",
                "location": "Cambridge, Massachusetts, United States",
                "country": "United States",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "affiliation_processing",
                "member_count": 5,
                "ror_id": "042nb2s44",
                "ror_canonical_name": "Massachusetts Institute of Technology",
                "ror_country": "United States",
            },
            {
                "_id": "507f1f77bcf86cd799439021",
                "name": "Stanford University",
                "canonical_name": "Stanford University",
                "name_variations": ["Stanford University", "Stanford"],
                "organization_type": "university",
                "location": "Stanford, California, United States",
                "country": "United States",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "affiliation_processing",
                "member_count": 3,
                "ror_id": "00f54p054",
                "ror_canonical_name": "Stanford University",
                "ror_country": "United States",
            },
            {
                "_id": "507f1f77bcf86cd799439022",
                "name": "University of California, Berkeley",
                "canonical_name": "University of California, Berkeley",
                "name_variations": [
                    "UC Berkeley",
                    "University of California, Berkeley",
                    "UCB",
                ],
                "organization_type": "university",
                "location": "Berkeley, California, United States",
                "country": "United States",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "affiliation_processing",
                "member_count": 2,
            },
            {
                "_id": "507f1f77bcf86cd799439023",
                "name": "Google Research",
                "canonical_name": "Google Research",
                "name_variations": ["Google Research", "Google AI", "Google"],
                "organization_type": "company",
                "location": "Mountain View, California, United States",
                "country": "United States",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source": "affiliation_processing",
                "member_count": 1,
            },
        ]

    @staticmethod
    def get_duplicate_organization_pairs() -> List[tuple]:
        """Get pairs of organizations that should be considered duplicates."""
        return [
            (
                {
                    "name": "Massachusetts Institute of Technology",
                    "location": "Cambridge, MA",
                },
                {"name": "MIT", "location": "Cambridge, Massachusetts"},
            ),
            (
                {
                    "name": "University of California Berkeley",
                    "location": "Berkeley, CA",
                },
                {"name": "UC Berkeley", "location": "Berkeley, California"},
            ),
            (
                {"name": "Stanford University", "location": "Stanford, CA"},
                {"name": "Stanford", "location": "Stanford, California"},
            ),
        ]

    @staticmethod
    def get_invalid_lead_data() -> List[Dict[str, Any]]:
        """Get invalid lead data for error testing."""
        return [
            {
                "_id": "invalid_id_format",
                "name": "",  # Empty name
                "email": "invalid-email",  # Invalid email format
                "affiliation": None,
            },
            {
                # Missing required fields
                "email": "test@example.com"
            },
            {
                "_id": "507f1f77bcf86cd799439099",
                "name": "Test Lead",
                "affiliation": None,  # Null affiliation
                "affiliations": [],  # Empty affiliations array
            },
        ]

    @staticmethod
    def get_complex_affiliation_scenarios() -> List[Dict[str, Any]]:
        """Get complex affiliation scenarios for comprehensive testing."""
        return [
            {
                "scenario": "multiple_affiliations",
                "lead": {
                    "_id": "507f1f77bcf86cd799439030",
                    "name": "Dr. Multi Affiliation",
                    "email": "multi@example.edu",
                    "affiliations": [
                        "Department of Computer Science, MIT, Cambridge, MA",
                        "Google Research, Mountain View, CA",
                        "Harvard Medical School, Boston, MA",
                    ],
                },
                "expected_organizations": 3,
            },
            {
                "scenario": "migration_needed",
                "lead": {
                    "_id": "507f1f77bcf86cd799439031",
                    "name": "Dr. Legacy Format",
                    "email": "legacy@example.edu",
                    "affiliation": "Stanford University, Computer Science Department",
                },
                "expected_migration": True,
            },
            {
                "scenario": "already_processed",
                "lead": {
                    "_id": "507f1f77bcf86cd799439032",
                    "name": "Dr. Already Processed",
                    "email": "processed@example.edu",
                    "affiliations": ["University of Oxford"],
                    "affiliation_processed": datetime.now(timezone.utc),
                    "organization_links": [
                        {
                            "organization_id": "507f1f77bcf86cd799439025",
                            "role": "Professor",
                            "current": True,
                        }
                    ],
                },
                "expected_skip": True,
            },
            {
                "scenario": "low_confidence",
                "lead": {
                    "_id": "507f1f77bcf86cd799439033",
                    "name": "Dr. Low Confidence",
                    "email": "lowconf@example.edu",
                    "affiliations": ["Some unclear institution name"],
                },
                "expected_warnings": True,
            },
        ]

    @staticmethod
    def get_mock_llm_responses() -> Dict[str, Any]:
        """Get mock LLM service responses for testing."""
        return {
            "split_affiliation_success": StructuredAffiliation(
                institution_name="Test University",
                department="Computer Science",
                city="Test City",
                state="Test State",
                country="Test Country",
                postal_code="12345",
                contact_email=None,
                raw_text="Test University, Computer Science, Test City, Test State 12345",
                confidence_score=0.90,
                extraction_method="gemini_ai",
                is_current=True,
            ),
            "split_affiliation_failure": None,
            "match_organization_success": {
                "is_match": True,
                "matched_organization_id": "0",
                "confidence_score": 0.85,
                "reasoning": "Names are very similar",
                "canonical_name": "Test University",
                "variations": ["Test Univ", "Test U"],
            },
            "match_organization_no_match": {
                "is_match": False,
                "matched_organization_id": None,
                "confidence_score": 0.2,
                "reasoning": "No similar organizations found",
                "canonical_name": None,
                "variations": [],
            },
        }

    @staticmethod
    def get_batch_processing_scenarios() -> List[Dict[str, Any]]:
        """Get batch processing test scenarios."""
        return [
            {
                "name": "dry_run_small_batch",
                "args": {
                    "batch_size": 2,
                    "dry_run": True,
                    "limit": 5,
                    "verbose": False,
                },
                "expected_dry_run": True,
            },
            {
                "name": "force_reprocess",
                "args": {
                    "batch_size": 10,
                    "dry_run": False,
                    "force_reprocess": True,
                    "limit": 3,
                },
                "expected_reprocess": True,
            },
            {
                "name": "resume_processing",
                "args": {
                    "batch_size": 5,
                    "dry_run": True,
                    "resume_from": "507f1f77bcf86cd799439012",
                    "limit": 10,
                },
                "expected_resume": True,
            },
            {
                "name": "processed_after_filter",
                "args": {
                    "batch_size": 10,
                    "dry_run": True,
                    "force_reprocess": True,
                    "processed_after": "2024-01-01",
                },
                "expected_date_filter": True,
            },
        ]

    @staticmethod
    def create_mock_mongo_collections() -> Dict[str, Any]:
        """Create mock MongoDB collections with test data."""
        from unittest.mock import Mock

        # Mock leads collection
        mock_leads_collection = Mock()
        leads_data = AffiliationTestData.get_sample_lead_data()

        def mock_find(query=None, projection=None, limit=None):
            if query is None:
                return leads_data[:limit] if limit else leads_data

            # Simple query matching for tests
            results = []
            for lead in leads_data:
                if "_id" in query and query["_id"] == lead["_id"]:
                    results.append(lead)
                elif "affiliation_processed" in query:
                    if query["affiliation_processed"].get("$exists") == False:
                        if "affiliation_processed" not in lead:
                            results.append(lead)
                    elif query["affiliation_processed"].get("$exists") == True:
                        if "affiliation_processed" in lead:
                            results.append(lead)

            return results[:limit] if limit else results

        def mock_find_one(query, projection=None):
            results = mock_find(query, projection, limit=1)
            return results[0] if results else None

        def mock_update_one(query, update_doc, upsert=False):
            mock_result = Mock()
            mock_result.modified_count = 1
            mock_result.matched_count = 1
            return mock_result

        def mock_count_documents(query):
            return len(mock_find(query))

        mock_leads_collection.find = mock_find
        mock_leads_collection.find_one = mock_find_one
        mock_leads_collection.update_one = mock_update_one
        mock_leads_collection.count_documents = mock_count_documents

        # Mock organizations collection
        mock_organizations_collection = Mock()
        orgs_data = AffiliationTestData.get_sample_organization_data()

        def mock_org_find(query=None, projection=None, limit=None):
            if query is None:
                return orgs_data[:limit] if limit else orgs_data

            results = []
            for org in orgs_data:
                if "_id" in query and query["_id"] == org["_id"]:
                    results.append(org)
                elif "name" in query and query["name"] == org["name"]:
                    results.append(org)
                elif "name_variations" in query and query["name_variations"] in org.get(
                    "name_variations", []
                ):
                    results.append(org)

            return results[:limit] if limit else results

        def mock_org_find_one(query, projection=None):
            results = mock_org_find(query, projection, limit=1)
            return results[0] if results else None

        mock_organizations_collection.find = mock_org_find
        mock_organizations_collection.find_one = mock_org_find_one
        mock_organizations_collection.update_one = mock_update_one
        mock_organizations_collection.count_documents = lambda q: len(mock_org_find(q))

        return {
            "leads": mock_leads_collection,
            "organizations": mock_organizations_collection,
        }


def create_test_structured_affiliation(**overrides) -> StructuredAffiliation:
    """
    Create a test StructuredAffiliation with default values.

    Args:
        **overrides: Override default field values

    Returns:
        StructuredAffiliation object for testing
    """
    defaults = {
        "institution_name": "Test University",
        "department": "Computer Science",
        "city": "Test City",
        "state": "Test State",
        "country": "Test Country",
        "postal_code": "12345",
        "contact_email": None,
        "raw_text": "Test University, Computer Science Department",
        "confidence_score": 0.85,
        "extraction_method": "gemini_ai",
        "is_current": True,
    }

    defaults.update(overrides)
    return StructuredAffiliation(**defaults)


def create_test_lead_document(**overrides) -> Dict[str, Any]:
    """
    Create a test lead document with default values.

    Args:
        **overrides: Override default field values

    Returns:
        Lead document dictionary for testing
    """
    defaults = {
        "_id": "507f1f77bcf86cd799439999",
        "name": "Dr. Test Researcher",
        "email": "test@example.edu",
        "affiliation": "Test University, Computer Science Department",
        "role": "Professor",
        "research_areas": ["Machine Learning"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": "test_data",
    }

    defaults.update(overrides)
    return defaults


def create_test_organization_document(**overrides) -> Dict[str, Any]:
    """
    Create a test organization document with default values.

    Args:
        **overrides: Override default field values

    Returns:
        Organization document dictionary for testing
    """
    defaults = {
        "_id": "507f1f77bcf86cd799439888",
        "name": "Test University",
        "canonical_name": "Test University",
        "name_variations": ["Test University", "Test U"],
        "organization_type": "university",
        "location": "Test City, Test State, Test Country",
        "country": "Test Country",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": "affiliation_processing",
        "member_count": 0,
    }

    defaults.update(overrides)
    return defaults
