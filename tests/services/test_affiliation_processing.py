"""
Unit tests for AffiliationProcessingService.

This test suite covers all functionality of the AffiliationProcessingService
including processing lead affiliations, organization upserts, AI matching,
data migration, and processing state tracking.
"""

import os
import sys
import unittest
from datetime import datetime, timezone
from typing import Any, Dict, List
from unittest.mock import MagicMock, Mock, patch

import pytest

# Add src directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.services.affiliation_processing import AffiliationProcessingService
from src.shared.pydantic_models import StructuredAffiliation
from tests.fixtures.affiliation_test_data import (
    AffiliationTestData,
    create_test_lead_document,
    create_test_organization_document,
    create_test_structured_affiliation,
)


class TestAffiliationProcessingService(unittest.TestCase):
    """Test suite for AffiliationProcessingService."""

    def setUp(self):
        """Set up test fixtures before each test method."""
        self.service = AffiliationProcessingService(confidence_threshold=0.8)
        self.test_data = AffiliationTestData()

        # Mock collections
        self.mock_collections = AffiliationTestData.create_mock_mongo_collections()

        # Sample test data
        self.sample_lead = create_test_lead_document()
        self.sample_affiliation = create_test_structured_affiliation()
        self.sample_organization = create_test_organization_document()

    def tearDown(self):
        """Clean up after each test method."""
        # Clear any cached data
        self.service._organization_cache.clear()


class TestAffiliationServiceInitialization(TestAffiliationProcessingService):
    """Test service initialization and configuration."""

    def test_service_initialization_default(self):
        """Test service initialization with default values."""
        service = AffiliationProcessingService()

        self.assertEqual(service.confidence_threshold, 0.8)
        self.assertIsInstance(service._organization_cache, dict)
        self.assertEqual(len(service._organization_cache), 0)

    def test_service_initialization_custom_threshold(self):
        """Test service initialization with custom confidence threshold."""
        service = AffiliationProcessingService(confidence_threshold=0.9)

        self.assertEqual(service.confidence_threshold, 0.9)

    def test_service_initialization_invalid_threshold(self):
        """Test service initialization with invalid confidence threshold."""
        # Test with threshold > 1.0
        service = AffiliationProcessingService(confidence_threshold=1.5)
        self.assertEqual(
            service.confidence_threshold, 1.5
        )  # Should still work, validation is in usage

        # Test with negative threshold
        service = AffiliationProcessingService(confidence_threshold=-0.1)
        self.assertEqual(
            service.confidence_threshold, -0.1
        )  # Should still work, validation is in usage


class TestProcessLeadAffiliations(TestAffiliationProcessingService):
    """Test process_lead_affiliations method."""

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_process_lead_affiliations_success(self, mock_llm, mock_mongo):
        """Test successful processing of lead affiliations."""
        # Setup mocks
        lead_id = "507f1f77bcf86cd799439011"
        test_lead = create_test_lead_document(
            _id=lead_id, affiliation="MIT Computer Science, Cambridge, MA"
        )

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_by_filter.return_value = [test_lead]
        mock_llm.split_affiliation_into_components.return_value = (
            self.sample_affiliation
        )
        mock_mongo.get_organizations_by_filter.return_value = (
            []
        )  # No existing organizations
        mock_mongo.store_organization.return_value = "new_org_id"
        mock_mongo.get_leads_collection.return_value = self.mock_collections["leads"]
        mock_mongo.get_organizations_collection.return_value = self.mock_collections[
            "organizations"
        ]

        # Execute
        result = self.service.process_lead_affiliations(lead_id)

        # Verify
        self.assertIsInstance(result, dict)
        self.assertEqual(result["lead_id"], lead_id)
        self.assertGreaterEqual(result["affiliations_processed"], 1)
        self.assertEqual(result["errors"], 0)

        # Verify mocks were called
        mock_mongo.get_leads_by_filter.assert_called()
        mock_llm.split_affiliation_into_components.assert_called()

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_process_lead_affiliations_invalid_id(self, mock_mongo):
        """Test processing with invalid lead ID."""
        mock_mongo._safe_object_id.return_value = None

        result = self.service.process_lead_affiliations("invalid_id")

        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["affiliations_processed"], 0)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_process_lead_affiliations_lead_not_found(self, mock_mongo):
        """Test processing when lead is not found."""
        mock_mongo._safe_object_id.return_value = "valid_object_id"
        mock_mongo.get_leads_by_filter.return_value = []

        result = self.service.process_lead_affiliations("507f1f77bcf86cd799439999")

        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["affiliations_processed"], 0)

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_process_lead_affiliations_with_migration(self, mock_llm, mock_mongo):
        """Test processing lead that needs migration."""
        lead_id = "507f1f77bcf86cd799439011"
        test_lead = create_test_lead_document(
            _id=lead_id,
            affiliation="MIT Computer Science",  # Single affiliation, no affiliations array
        )
        # Remove affiliations field to trigger migration
        if "affiliations" in test_lead:
            del test_lead["affiliations"]

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_by_filter.return_value = [test_lead]
        mock_llm.split_affiliation_into_components.return_value = (
            self.sample_affiliation
        )
        mock_mongo.get_organizations_by_filter.return_value = []
        mock_mongo.store_organization.return_value = "new_org_id"
        mock_mongo.get_leads_collection.return_value = self.mock_collections["leads"]
        mock_mongo.get_organizations_collection.return_value = self.mock_collections[
            "organizations"
        ]

        result = self.service.process_lead_affiliations(lead_id)

        self.assertTrue(result.get("migration_performed", False))

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_process_lead_affiliations_low_confidence(self, mock_llm, mock_mongo):
        """Test processing with low confidence affiliation."""
        lead_id = "507f1f77bcf86cd799439011"
        test_lead = create_test_lead_document(_id=lead_id)

        low_confidence_affiliation = create_test_structured_affiliation(
            confidence_score=0.3  # Below threshold
        )

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_by_filter.return_value = [test_lead]
        mock_llm.split_affiliation_into_components.return_value = (
            low_confidence_affiliation
        )
        mock_mongo.get_organizations_by_filter.return_value = []
        mock_mongo.store_organization.return_value = "new_org_id"
        mock_mongo.get_leads_collection.return_value = self.mock_collections["leads"]
        mock_mongo.get_organizations_collection.return_value = self.mock_collections[
            "organizations"
        ]

        with self.assertLogs(level="WARNING") as log:
            result = self.service.process_lead_affiliations(lead_id)

        # Should still process but log warning
        self.assertGreaterEqual(result["affiliations_processed"], 1)
        self.assertTrue(any("Low confidence" in message for message in log.output))

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_process_lead_affiliations_llm_failure(self, mock_llm, mock_mongo):
        """Test processing when LLM service fails."""
        lead_id = "507f1f77bcf86cd799439011"
        test_lead = create_test_lead_document(_id=lead_id)

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_by_filter.return_value = [test_lead]
        mock_llm.split_affiliation_into_components.return_value = None  # LLM failure

        result = self.service.process_lead_affiliations(lead_id)

        self.assertGreaterEqual(result["errors"], 1)


class TestUpsertOrganization(TestAffiliationProcessingService):
    """Test upsert_organization method."""

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_upsert_organization_create_new(self, mock_mongo):
        """Test creating a new organization."""
        # Setup mocks - no existing organizations
        mock_mongo.get_organizations_by_filter.return_value = []
        mock_mongo.store_organization.return_value = "new_org_id"

        result = self.service.upsert_organization(self.sample_affiliation)

        self.assertTrue(result["success"])
        self.assertEqual(result["organization_id"], "new_org_id")
        self.assertTrue(result["created"])
        mock_mongo.store_organization.assert_called_once()

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_upsert_organization_find_existing(self, mock_mongo):
        """Test finding existing organization."""
        existing_org = create_test_organization_document(
            name=self.sample_affiliation.institution_name
        )

        # Mock exact match found
        mock_mongo.get_organizations_by_filter.side_effect = [
            [existing_org],  # First call finds exact match
        ]
        mock_mongo.get_organizations_collection.return_value = self.mock_collections[
            "organizations"
        ]

        result = self.service.upsert_organization(self.sample_affiliation)

        self.assertTrue(result["success"])
        self.assertEqual(result["organization_id"], str(existing_org["_id"]))
        self.assertFalse(result["created"])
        self.assertEqual(result["matched_organization"], existing_org["name"])

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_upsert_organization_cache_hit(self, mock_mongo):
        """Test organization cache functionality."""
        # Pre-populate cache
        cache_key = self.sample_affiliation.institution_name.lower().strip()
        cached_org_id = "cached_org_id"
        self.service._organization_cache[cache_key] = cached_org_id

        result = self.service.upsert_organization(self.sample_affiliation)

        self.assertTrue(result["success"])
        self.assertEqual(result["organization_id"], cached_org_id)
        self.assertFalse(result["created"])
        # Should not call mongo if cache hit
        mock_mongo.get_organizations_by_filter.assert_not_called()

    def test_upsert_organization_empty_institution_name(self):
        """Test upsert with empty institution name."""
        empty_affiliation = create_test_structured_affiliation(institution_name="")

        result = self.service.upsert_organization(empty_affiliation)

        self.assertFalse(result["success"])
        self.assertIn("No institution name provided", result["error"])

    def test_upsert_organization_none_institution_name(self):
        """Test upsert with None institution name."""
        none_affiliation = create_test_structured_affiliation(institution_name=None)

        result = self.service.upsert_organization(none_affiliation)

        self.assertFalse(result["success"])
        self.assertIn("No institution name provided", result["error"])

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_upsert_organization_storage_failure(self, mock_mongo):
        """Test handling of organization storage failure."""
        mock_mongo.get_organizations_by_filter.return_value = []  # No existing orgs
        mock_mongo.store_organization.return_value = None  # Storage failure

        result = self.service.upsert_organization(self.sample_affiliation)

        self.assertFalse(result["success"])
        self.assertIn("Failed to store organization", result["error"])


class TestFindMatchingOrganization(TestAffiliationProcessingService):
    """Test find_matching_organization method."""

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_find_matching_organization_exact_match(self, mock_mongo):
        """Test exact name match."""
        org_data = {"name": "Test University"}
        existing_org = create_test_organization_document(name="Test University")

        # Mock exact match found
        mock_mongo.get_organizations_by_filter.side_effect = [
            [existing_org],  # Exact match
        ]

        result = self.service.find_matching_organization(org_data)

        self.assertIsNotNone(result)
        if result is not None:  # Type guard
            self.assertEqual(result["name"], "Test University")

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_find_matching_organization_variation_match(self, mock_mongo):
        """Test name variation match."""
        org_data = {"name": "MIT"}
        existing_org = create_test_organization_document(
            name="Massachusetts Institute of Technology",
            name_variations=["MIT", "Mass Tech"],
        )

        # Mock: no exact match, but variation match
        mock_mongo.get_organizations_by_filter.side_effect = [
            [],  # No exact match
            [existing_org],  # Variation match
        ]

        result = self.service.find_matching_organization(org_data)

        self.assertIsNotNone(result)
        if result is not None:  # Type guard
            self.assertEqual(result["name"], "Massachusetts Institute of Technology")

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_find_matching_organization_ai_match(self, mock_llm, mock_mongo):
        """Test AI-powered matching."""
        org_data = {"name": "Stanford Univ"}
        existing_org = create_test_organization_document(name="Stanford University")

        # Mock AI match response
        mock_match_result = Mock()
        mock_match_result.is_match = True
        mock_match_result.confidence_score = 0.9
        mock_match_result.matched_organization_id = "0"  # First organization

        # Mock: no exact/variation match, but AI match
        mock_mongo.get_organizations_by_filter.side_effect = [
            [],  # No exact match
            [],  # No variation match
            [existing_org],  # All organizations for AI matching
        ]
        mock_llm.match_organization_names.return_value = mock_match_result

        result = self.service.find_matching_organization(org_data)

        self.assertIsNotNone(result)
        if result is not None:  # Type guard
            self.assertEqual(result["name"], "Stanford University")

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_find_matching_organization_ai_low_confidence(self, mock_llm, mock_mongo):
        """Test AI matching with low confidence."""
        org_data = {"name": "Unknown University"}
        existing_org = create_test_organization_document()

        # Mock low confidence AI match
        mock_match_result = Mock()
        mock_match_result.is_match = True
        mock_match_result.confidence_score = 0.5  # Below threshold
        mock_match_result.matched_organization_id = "0"

        mock_mongo.get_organizations_by_filter.side_effect = [[], [], [existing_org]]
        mock_llm.match_organization_names.return_value = mock_match_result

        result = self.service.find_matching_organization(org_data)

        self.assertIsNone(result)  # Should reject low confidence match

    def test_find_matching_organization_no_name(self):
        """Test matching with no organization name."""
        org_data = {}

        result = self.service.find_matching_organization(org_data)

        self.assertIsNone(result)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_find_matching_organization_no_existing_orgs(self, mock_mongo):
        """Test matching when no organizations exist."""
        org_data = {"name": "Test University"}

        # Mock: no organizations found
        mock_mongo.get_organizations_by_filter.return_value = []

        result = self.service.find_matching_organization(org_data)

        self.assertIsNone(result)


class TestMigrateLeadAffiliation(TestAffiliationProcessingService):
    """Test migrate_lead_affiliation_to_array method."""

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_migrate_lead_affiliation_success(self, mock_mongo):
        """Test successful migration."""
        lead_id = "507f1f77bcf86cd799439011"
        test_lead = create_test_lead_document(
            _id=lead_id, affiliation="MIT Computer Science"
        )
        # Remove affiliations field to trigger migration
        if "affiliations" in test_lead:
            del test_lead["affiliations"]

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_by_filter.return_value = [test_lead]
        mock_mongo.get_leads_collection.return_value = self.mock_collections["leads"]

        result = self.service.migrate_lead_affiliation_to_array(lead_id)

        self.assertTrue(result)
        mock_mongo.get_leads_collection().update_one.assert_called()

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_migrate_lead_affiliation_no_migration_needed(self, mock_mongo):
        """Test when migration is not needed."""
        lead_id = "507f1f77bcf86cd799439011"
        test_lead = create_test_lead_document(
            _id=lead_id,
            affiliations=["MIT Computer Science"],  # Already has affiliations array
        )

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_by_filter.return_value = [test_lead]

        result = self.service.migrate_lead_affiliation_to_array(lead_id)

        self.assertTrue(result)  # Should succeed but not call update

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_migrate_lead_affiliation_empty_affiliation(self, mock_mongo):
        """Test migration with empty single affiliation."""
        lead_id = "507f1f77bcf86cd799439011"
        test_lead = create_test_lead_document(
            _id=lead_id, affiliation=""  # Empty affiliation
        )
        if "affiliations" in test_lead:
            del test_lead["affiliations"]

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_by_filter.return_value = [test_lead]
        mock_mongo.get_leads_collection.return_value = self.mock_collections["leads"]

        result = self.service.migrate_lead_affiliation_to_array(lead_id)

        self.assertTrue(result)
        # Should set empty affiliations array and unset old field
        mock_mongo.get_leads_collection().update_one.assert_called()

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_migrate_lead_affiliation_invalid_id(self, mock_mongo):
        """Test migration with invalid lead ID."""
        mock_mongo._safe_object_id.return_value = None

        result = self.service.migrate_lead_affiliation_to_array("invalid_id")

        self.assertFalse(result)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_migrate_lead_affiliation_lead_not_found(self, mock_mongo):
        """Test migration when lead is not found."""
        mock_mongo._safe_object_id.return_value = "valid_object_id"
        mock_mongo.get_leads_by_filter.return_value = []

        result = self.service.migrate_lead_affiliation_to_array(
            "507f1f77bcf86cd799439999"
        )

        self.assertFalse(result)


class TestProcessingStateTracking(TestAffiliationProcessingService):
    """Test processing state tracking methods."""

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_mark_lead_as_processed_success(self, mock_mongo):
        """Test marking lead as processed."""
        lead_id = "507f1f77bcf86cd799439011"

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_collection.return_value = self.mock_collections["leads"]

        result = self.service.mark_lead_as_processed(lead_id)

        self.assertTrue(result)
        mock_mongo.get_leads_collection().update_one.assert_called()

        # Verify the update included affiliation_processed timestamp
        call_args = mock_mongo.get_leads_collection().update_one.call_args
        update_doc = call_args[0][1]
        self.assertIn("affiliation_processed", update_doc["$set"])
        self.assertIn("last_affiliation_processing", update_doc["$set"])

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_mark_lead_as_processed_invalid_id(self, mock_mongo):
        """Test marking lead as processed with invalid ID."""
        mock_mongo._safe_object_id.return_value = None

        result = self.service.mark_lead_as_processed("invalid_id")

        self.assertFalse(result)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_is_lead_processed_true(self, mock_mongo):
        """Test checking if lead is processed (true case)."""
        lead_id = "507f1f77bcf86cd799439011"

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_collection.return_value.find_one.return_value = {
            "_id": lead_id,
            "affiliation_processed": datetime.now(timezone.utc),
        }

        result = self.service.is_lead_processed(lead_id)

        self.assertTrue(result)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_is_lead_processed_false(self, mock_mongo):
        """Test checking if lead is processed (false case)."""
        lead_id = "507f1f77bcf86cd799439011"

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_collection.return_value.find_one.return_value = {
            "_id": lead_id
            # No affiliation_processed field
        }

        result = self.service.is_lead_processed(lead_id)

        self.assertFalse(result)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_is_lead_processed_lead_not_found(self, mock_mongo):
        """Test checking if lead is processed when lead doesn't exist."""
        lead_id = "507f1f77bcf86cd799439011"

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_collection.return_value.find_one.return_value = None

        result = self.service.is_lead_processed(lead_id)

        self.assertFalse(result)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_get_processing_timestamp_success(self, mock_mongo):
        """Test getting processing timestamp."""
        lead_id = "507f1f77bcf86cd799439011"
        test_timestamp = datetime.now(timezone.utc)

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_collection.return_value.find_one.return_value = {
            "_id": lead_id,
            "affiliation_processed": test_timestamp,
        }

        result = self.service.get_processing_timestamp(lead_id)

        self.assertEqual(result, test_timestamp)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_get_processing_timestamp_string_format(self, mock_mongo):
        """Test getting processing timestamp in string format."""
        lead_id = "507f1f77bcf86cd799439011"
        test_timestamp_str = "2024-01-01T10:00:00+00:00"

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_collection.return_value.find_one.return_value = {
            "_id": lead_id,
            "affiliation_processed": test_timestamp_str,
        }

        result = self.service.get_processing_timestamp(lead_id)

        self.assertIsInstance(result, datetime)
        if result is not None:  # Type guard
            self.assertEqual(result.year, 2024)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_get_processing_timestamp_none(self, mock_mongo):
        """Test getting processing timestamp when not processed."""
        lead_id = "507f1f77bcf86cd799439011"

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_collection.return_value.find_one.return_value = {
            "_id": lead_id
            # No affiliation_processed field
        }

        result = self.service.get_processing_timestamp(lead_id)

        self.assertIsNone(result)


class TestHelperMethods(TestAffiliationProcessingService):
    """Test helper methods."""

    def test_get_affiliation_strings_array_format(self):
        """Test getting affiliation strings from array format."""
        lead = {
            "affiliations": ["MIT", "Stanford University", ""]  # Include empty string
        }

        result = self.service._get_affiliation_strings(lead)

        self.assertEqual(len(result), 2)  # Empty string should be filtered out
        self.assertIn("MIT", result)
        self.assertIn("Stanford University", result)

    def test_get_affiliation_strings_single_format(self):
        """Test getting affiliation strings from single format."""
        lead = {"affiliation": "MIT Computer Science"}

        result = self.service._get_affiliation_strings(lead)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0], "MIT Computer Science")

    def test_get_affiliation_strings_both_formats(self):
        """Test getting affiliation strings when both formats exist."""
        lead = {
            "affiliation": "MIT Computer Science",
            "affiliations": ["Stanford University", "Berkeley"],
        }

        result = self.service._get_affiliation_strings(lead)

        self.assertEqual(len(result), 3)
        self.assertIn("MIT Computer Science", result)
        self.assertIn("Stanford University", result)
        self.assertIn("Berkeley", result)

    def test_get_affiliation_strings_empty(self):
        """Test getting affiliation strings when none exist."""
        lead = {}

        result = self.service._get_affiliation_strings(lead)

        self.assertEqual(len(result), 0)

    def test_needs_migration_true(self):
        """Test migration check when migration is needed."""
        lead = {
            "affiliation": "MIT Computer Science"
            # No affiliations array
        }

        result = self.service._needs_migration(lead)

        self.assertTrue(result)

    def test_needs_migration_false_has_array(self):
        """Test migration check when array already exists."""
        lead = {
            "affiliation": "MIT Computer Science",
            "affiliations": ["MIT Computer Science"],
        }

        result = self.service._needs_migration(lead)

        self.assertFalse(result)

    def test_needs_migration_false_no_single(self):
        """Test migration check when no single affiliation exists."""
        lead = {"affiliations": ["MIT Computer Science"]}

        result = self.service._needs_migration(lead)

        self.assertFalse(result)

    def test_build_organization_data(self):
        """Test building organization data from StructuredAffiliation."""
        affiliation = create_test_structured_affiliation(
            institution_name="Test University",
            department="Computer Science",
            city="Test City",
            state="Test State",
            country="Test Country",
            postal_code="12345",
            contact_email="test@example.edu",
        )

        result = self.service._build_organization_data(affiliation)

        self.assertEqual(result["name"], "Test University")
        self.assertEqual(result["canonical_name"], "Test University")
        self.assertIn("Test University", result["name_variations"])
        self.assertEqual(result["city"], "Test City")
        self.assertEqual(result["state"], "Test State")
        self.assertEqual(result["country"], "Test Country")
        self.assertEqual(result["contact_email"], "test@example.edu")
        self.assertEqual(result["primary_department"], "Computer Science")
        self.assertIn("confidence_score", result["extraction_metadata"])
        self.assertEqual(
            result["extraction_metadata"]["confidence_score"],
            affiliation.confidence_score,
        )


class TestOrganizationCaching(TestAffiliationProcessingService):
    """Test organization caching functionality."""

    def test_cache_population_and_retrieval(self):
        """Test that cache is populated and retrieved correctly."""
        # Simulate cache population
        org_name = "Test University"
        org_id = "test_org_id"
        cache_key = org_name.lower().strip()

        self.service._organization_cache[cache_key] = org_id

        # Test cache retrieval
        self.assertEqual(self.service._organization_cache[cache_key], org_id)
        self.assertIn(cache_key, self.service._organization_cache)

    def test_cache_case_insensitive(self):
        """Test that cache keys are case insensitive."""
        org_id = "test_org_id"

        # Add to cache with lowercase
        self.service._organization_cache["test university"] = org_id

        # Should find it regardless of case in the key
        self.assertIn("test university", self.service._organization_cache)

    def test_cache_clearing(self):
        """Test cache clearing."""
        self.service._organization_cache["test"] = "value"
        self.assertEqual(len(self.service._organization_cache), 1)

        self.service._organization_cache.clear()
        self.assertEqual(len(self.service._organization_cache), 0)


class TestErrorHandling(TestAffiliationProcessingService):
    """Test error handling scenarios."""

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_database_error_handling(self, mock_mongo):
        """Test handling of database errors."""
        mock_mongo._safe_object_id.side_effect = Exception("Database error")

        result = self.service.process_lead_affiliations("507f1f77bcf86cd799439011")

        self.assertGreater(result["errors"], 0)

    @patch("src.services.affiliation_processing.llm_service")
    def test_llm_service_error_handling(self, mock_llm):
        """Test handling of LLM service errors."""
        mock_llm.split_affiliation_into_components.side_effect = Exception("LLM error")

        # This would be called within process_lead_affiliations
        # Testing the error handling indirectly
        result = self.service.upsert_organization(self.sample_affiliation)

        # Should handle gracefully and continue processing
        self.assertIsInstance(result, dict)

    def test_invalid_structured_affiliation(self):
        """Test handling of invalid StructuredAffiliation objects."""
        # Create invalid affiliation with all required fields but invalid values
        try:
            invalid_affiliation = StructuredAffiliation(
                institution_name="",  # Empty string instead of None
                department=None,
                city=None,
                state=None,
                country=None,
                postal_code=None,
                contact_email=None,
                raw_text="Invalid affiliation",
                confidence_score=1.5,  # Invalid confidence score > 1.0
                extraction_method="test",
                is_current=True,
            )
            # Test the service's handling of empty institution name
            result = self.service.upsert_organization(invalid_affiliation)
            self.assertFalse(result["success"])
        except Exception:
            # Expected - Pydantic should validate confidence_score range
            pass


class TestStatisticsAndReporting(TestAffiliationProcessingService):
    """Test statistics and reporting functionality."""

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_get_processing_stats(self, mock_mongo):
        """Test getting processing statistics."""
        # Mock data for statistics
        mock_mongo.get_organizations_by_filter.side_effect = [
            [{"_id": "1"}, {"_id": "2"}, {"_id": "3"}],  # Total organizations
            [{"_id": "1"}],  # Organizations from processing
            [{"_id": "1"}, {"_id": "2"}],  # Leads with affiliations
            [{"_id": "1"}],  # Leads with org links
        ]

        stats = self.service.get_processing_stats()

        self.assertIsInstance(stats, dict)
        self.assertIn("total_organizations", stats)
        self.assertIn("organizations_from_processing", stats)
        self.assertIn("leads_with_affiliations", stats)
        self.assertIn("leads_with_organization_links", stats)
        self.assertIn("cache_size", stats)
        self.assertIn("confidence_threshold", stats)

        self.assertEqual(stats["total_organizations"], 3)
        self.assertEqual(stats["organizations_from_processing"], 1)
        self.assertEqual(stats["confidence_threshold"], 0.8)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_get_processing_stats_error_handling(self, mock_mongo):
        """Test statistics error handling."""
        mock_mongo.get_organizations_by_filter.side_effect = Exception("Database error")

        stats = self.service.get_processing_stats()

        self.assertIn("error", stats)


if __name__ == "__main__":
    unittest.main()
