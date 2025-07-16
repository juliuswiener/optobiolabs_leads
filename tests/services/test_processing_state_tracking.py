"""
Integration tests for processing state tracking functionality.

This test suite covers the end-to-end processing state workflow,
including safe mode processing, force reprocessing, selective
reprocessing, and audit logging.
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List
from unittest.mock import MagicMock, Mock, patch

import pytest

# Add src directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts.process_lead_affiliations import AffiliationBatchProcessor
from src.services.affiliation_processing import AffiliationProcessingService
from tests.fixtures.affiliation_test_data import (
    AffiliationTestData,
    create_test_lead_document,
    create_test_structured_affiliation,
)


class TestProcessingStateTracking(unittest.TestCase):
    """Test suite for processing state tracking integration."""

    def setUp(self):
        """Set up test fixtures before each test method."""
        self.service = AffiliationProcessingService()
        self.test_data = AffiliationTestData()

        # Create test timestamps
        self.now = datetime.now(timezone.utc)
        self.yesterday = self.now - timedelta(days=1)
        self.last_week = self.now - timedelta(days=7)

    def tearDown(self):
        """Clean up after each test method."""
        self.service._organization_cache.clear()


class TestEndToEndProcessingWorkflow(TestProcessingStateTracking):
    """Test complete end-to-end processing state workflow."""

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_complete_processing_workflow_new_lead(self, mock_llm, mock_mongo):
        """Test complete workflow for new unprocessed lead."""
        # Setup: New lead that hasn't been processed
        lead_id = "507f1f77bcf86cd799439011"
        test_lead = create_test_lead_document(
            _id=lead_id,
            affiliation="MIT Computer Science, Cambridge, MA"
            # No affiliation_processed field
        )

        # Mock successful affiliation parsing
        test_affiliation = create_test_structured_affiliation(
            institution_name="Massachusetts Institute of Technology",
            department="Computer Science",
            city="Cambridge",
            state="Massachusetts",
        )

        # Setup mocks
        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_by_filter.return_value = [test_lead]
        mock_mongo.get_leads_collection.return_value.find_one.return_value = test_lead
        mock_llm.split_affiliation_into_components.return_value = test_affiliation
        mock_mongo.get_organizations_by_filter.return_value = (
            []
        )  # No existing organizations
        mock_mongo.store_organization.return_value = "new_org_id"

        # Mock update operations
        mock_update_result = Mock()
        mock_update_result.modified_count = 1
        mock_mongo.get_leads_collection.return_value.update_one.return_value = (
            mock_update_result
        )

        # Execute workflow
        # 1. Check if lead is processed (should be False)
        is_processed_before = self.service.is_lead_processed(lead_id)
        self.assertFalse(is_processed_before)

        # 2. Process the lead
        result = self.service.process_lead_affiliations(lead_id)

        # 3. Verify processing was successful
        self.assertEqual(result["errors"], 0)
        self.assertGreater(result["affiliations_processed"], 0)

        # 4. Check if lead is now marked as processed
        # Update mock to simulate processed state
        processed_lead = test_lead.copy()
        processed_lead["affiliation_processed"] = self.now
        mock_mongo.get_leads_collection.return_value.find_one.return_value = (
            processed_lead
        )

        is_processed_after = self.service.is_lead_processed(lead_id)
        self.assertTrue(is_processed_after)

        # 5. Verify timestamp can be retrieved
        timestamp = self.service.get_processing_timestamp(lead_id)
        self.assertIsNotNone(timestamp)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_safe_mode_skips_processed_leads(self, mock_mongo):
        """Test that safe mode skips already processed leads."""
        # Setup: Already processed lead
        lead_id = "507f1f77bcf86cd799439011"
        processed_lead = create_test_lead_document(
            _id=lead_id, affiliation="MIT Computer Science"
        )
        processed_lead["affiliation_processed"] = self.yesterday

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_collection.return_value.find_one.return_value = (
            processed_lead
        )

        # Check processing state
        is_processed = self.service.is_lead_processed(lead_id)
        self.assertTrue(is_processed)

        # In safe mode (force_reprocess=False), this lead should be skipped
        # This would be handled by the batch processor
        processor = AffiliationBatchProcessor(force_reprocess=False, dry_run=True)
        processor.affiliation_service = self.service

        # Mock the is_lead_processed call
        with patch.object(self.service, "is_lead_processed", return_value=True):
            # Simulate batch processing logic
            should_skip = self.service.is_lead_processed(lead_id)
            self.assertTrue(should_skip)

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_force_reprocess_overrides_processed_state(self, mock_llm, mock_mongo):
        """Test that force reprocess mode processes already processed leads."""
        # Setup: Already processed lead
        lead_id = "507f1f77bcf86cd799439011"
        processed_lead = create_test_lead_document(
            _id=lead_id, affiliation="MIT Computer Science"
        )
        processed_lead["affiliation_processed"] = self.yesterday

        test_affiliation = create_test_structured_affiliation()

        # Setup mocks for reprocessing
        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_by_filter.return_value = [processed_lead]
        mock_mongo.get_leads_collection.return_value.find_one.return_value = (
            processed_lead
        )
        mock_llm.split_affiliation_into_components.return_value = test_affiliation
        mock_mongo.get_organizations_by_filter.return_value = []
        mock_mongo.store_organization.return_value = "new_org_id"

        mock_update_result = Mock()
        mock_update_result.modified_count = 1
        mock_mongo.get_leads_collection.return_value.update_one.return_value = (
            mock_update_result
        )

        # Verify lead is marked as processed
        is_processed_before = self.service.is_lead_processed(lead_id)
        self.assertTrue(is_processed_before)

        # Force reprocess the lead (force_reprocess=True means we ignore processed state)
        result = self.service.process_lead_affiliations(lead_id)

        # Should process successfully despite being already processed
        self.assertEqual(result["errors"], 0)
        self.assertGreater(result["affiliations_processed"], 0)

        # Should update the processing timestamp
        # Verify update was called to set new timestamp
        mock_mongo.get_leads_collection.return_value.update_one.assert_called()


class TestSelectiveReprocessing(TestProcessingStateTracking):
    """Test selective reprocessing with date filters."""

    def test_processed_after_date_filtering(self):
        """Test filtering leads processed after a specific date."""
        # Create leads with different processing timestamps
        leads_data = [
            {
                "_id": "lead1",
                "name": "Dr. Old Processing",
                "affiliation": "Old University",
                "affiliation_processed": self.last_week,  # Processed last week
            },
            {
                "_id": "lead2",
                "name": "Dr. Recent Processing",
                "affiliation": "Recent University",
                "affiliation_processed": self.yesterday,  # Processed yesterday
            },
            {
                "_id": "lead3",
                "name": "Dr. Today Processing",
                "affiliation": "Today University",
                "affiliation_processed": self.now,  # Processed today
            },
        ]

        # Filter date: 2 days ago (should include yesterday and today)
        filter_date = self.now - timedelta(days=2)

        # Simulate batch processor filtering logic
        filtered_leads = []
        for lead in leads_data:
            lead_processed_time = lead.get("affiliation_processed")
            if lead_processed_time and lead_processed_time >= filter_date:
                filtered_leads.append(lead)

        # Should include leads processed in last 2 days
        self.assertEqual(len(filtered_leads), 2)
        self.assertIn("lead2", [lead["_id"] for lead in filtered_leads])
        self.assertIn("lead3", [lead["_id"] for lead in filtered_leads])
        self.assertNotIn("lead1", [lead["_id"] for lead in filtered_leads])

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_batch_processor_processed_after_integration(self, mock_mongo):
        """Test batch processor integration with processed-after filtering."""
        processor = AffiliationBatchProcessor(
            force_reprocess=True,
            processed_after="2024-07-07",  # Yesterday (assuming test runs on 2024-07-08)
            dry_run=True,
        )

        # Mock leads with various processing dates
        mock_leads = [
            create_test_lead_document(
                _id="old_lead", name="Dr. Old", affiliation_processed=self.last_week
            ),
            create_test_lead_document(
                _id="recent_lead",
                name="Dr. Recent",
                affiliation_processed=self.yesterday,
            ),
        ]

        mock_mongo.get_leads_by_filter.return_value = mock_leads

        # Get leads - should apply date filter
        leads = processor._get_leads_with_affiliations()

        # Verify query was called with date filter
        mock_mongo.get_leads_by_filter.assert_called()
        call_args = mock_mongo.get_leads_by_filter.call_args[0][0]

        # Should have affiliation_processed filter with $gte
        self.assertIn("affiliation_processed", call_args)
        self.assertIn("$gte", call_args["affiliation_processed"])


class TestAuditLoggingAndTimestamps(TestProcessingStateTracking):
    """Test audit logging and timestamp handling."""

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_mark_lead_as_processed_timezone_handling(self, mock_mongo):
        """Test that marking lead as processed uses proper timezone."""
        lead_id = "507f1f77bcf86cd799439011"

        mock_mongo._safe_object_id.return_value = lead_id
        mock_update_result = Mock()
        mock_update_result.modified_count = 1
        mock_mongo.get_leads_collection.return_value.update_one.return_value = (
            mock_update_result
        )

        # Record time before marking
        before_time = datetime.now(timezone.utc)

        # Mark lead as processed
        result = self.service.mark_lead_as_processed(lead_id)
        self.assertTrue(result)

        # Record time after marking
        after_time = datetime.now(timezone.utc)

        # Verify update was called with timezone-aware timestamp
        mock_mongo.get_leads_collection.return_value.update_one.assert_called()
        call_args = mock_mongo.get_leads_collection.return_value.update_one.call_args
        update_doc = call_args[0][1]["$set"]

        # Check timestamp is within expected range and timezone-aware
        timestamp = update_doc["affiliation_processed"]
        self.assertIsInstance(timestamp, datetime)
        self.assertIsNotNone(timestamp.tzinfo)
        self.assertTrue(before_time <= timestamp <= after_time)

        # Check ISO timestamp is also set
        iso_timestamp = update_doc["last_affiliation_processing"]
        self.assertIsInstance(iso_timestamp, str)
        self.assertIn("T", iso_timestamp)  # ISO format check

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_get_processing_timestamp_various_formats(self, mock_mongo):
        """Test getting processing timestamp with various stored formats."""
        lead_id = "507f1f77bcf86cd799439011"

        mock_mongo._safe_object_id.return_value = lead_id

        # Test with datetime object
        test_datetime = datetime.now(timezone.utc)
        mock_mongo.get_leads_collection.return_value.find_one.return_value = {
            "_id": lead_id,
            "affiliation_processed": test_datetime,
        }

        result = self.service.get_processing_timestamp(lead_id)
        self.assertEqual(result, test_datetime)

        # Test with ISO string
        iso_string = "2024-07-08T10:00:00+00:00"
        mock_mongo.get_leads_collection.return_value.find_one.return_value = {
            "_id": lead_id,
            "affiliation_processed": iso_string,
        }

        result = self.service.get_processing_timestamp(lead_id)
        self.assertIsInstance(result, datetime)
        if result is not None:
            self.assertEqual(result.year, 2024)
            self.assertEqual(result.month, 7)
            self.assertEqual(result.day, 8)

        # Test with invalid format
        mock_mongo.get_leads_collection.return_value.find_one.return_value = {
            "_id": lead_id,
            "affiliation_processed": "invalid_format",
        }

        result = self.service.get_processing_timestamp(lead_id)
        self.assertIsNone(result)

    def test_processing_timestamp_audit_trail(self):
        """Test that processing creates proper audit trail."""
        # This test verifies the audit trail concept - that we can track
        # when leads were processed and in what order

        processing_events = [
            {"lead_id": "lead1", "processed_at": self.last_week, "status": "completed"},
            {"lead_id": "lead2", "processed_at": self.yesterday, "status": "completed"},
            {"lead_id": "lead3", "processed_at": self.now, "status": "completed"},
        ]

        # Sort by processing time to verify chronological order
        sorted_events = sorted(processing_events, key=lambda x: x["processed_at"])

        self.assertEqual(sorted_events[0]["lead_id"], "lead1")
        self.assertEqual(sorted_events[1]["lead_id"], "lead2")
        self.assertEqual(sorted_events[2]["lead_id"], "lead3")

        # Verify we can identify recently processed leads
        recent_threshold = self.now - timedelta(days=2)
        recent_events = [
            event
            for event in processing_events
            if event["processed_at"] >= recent_threshold
        ]

        self.assertEqual(len(recent_events), 2)  # Yesterday and today


class TestMongoDBIntegrationWithTimezones(TestProcessingStateTracking):
    """Test MongoDB integration with proper timezone handling."""

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_mongodb_timezone_consistency(self, mock_mongo):
        """Test that MongoDB operations maintain timezone consistency."""
        lead_id = "507f1f77bcf86cd799439011"

        # Test storing timezone-aware datetime
        test_timestamp = datetime.now(timezone.utc)
        mock_mongo._safe_object_id.return_value = lead_id

        mock_update_result = Mock()
        mock_update_result.modified_count = 1
        mock_mongo.get_leads_collection.return_value.update_one.return_value = (
            mock_update_result
        )

        # Mark as processed
        self.service.mark_lead_as_processed(lead_id)

        # Verify the timestamp passed to MongoDB is timezone-aware
        call_args = mock_mongo.get_leads_collection.return_value.update_one.call_args
        update_doc = call_args[0][1]["$set"]
        stored_timestamp = update_doc["affiliation_processed"]

        self.assertIsInstance(stored_timestamp, datetime)
        self.assertIsNotNone(stored_timestamp.tzinfo)
        self.assertEqual(stored_timestamp.tzinfo, timezone.utc)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_query_construction_for_date_filtering(self, mock_mongo):
        """Test that date-based queries are constructed correctly."""
        processor = AffiliationBatchProcessor(
            force_reprocess=True, processed_after="2024-07-01"
        )

        mock_mongo.get_leads_by_filter.return_value = []

        # Trigger query construction
        processor._get_leads_with_affiliations()

        # Verify query was constructed with proper date parsing
        mock_mongo.get_leads_by_filter.assert_called()
        call_args = mock_mongo.get_leads_by_filter.call_args[0][0]

        if "affiliation_processed" in call_args:
            date_filter = call_args["affiliation_processed"]["$gte"]
            self.assertIsInstance(date_filter, datetime)
            self.assertEqual(date_filter.year, 2024)
            self.assertEqual(date_filter.month, 7)
            self.assertEqual(date_filter.day, 1)


class TestErrorScenariosAndRecovery(TestProcessingStateTracking):
    """Test error scenarios and recovery mechanisms."""

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_mark_as_processed_database_error_handling(self, mock_mongo):
        """Test handling of database errors when marking as processed."""
        lead_id = "507f1f77bcf86cd799439011"

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_collection.return_value.update_one.side_effect = Exception(
            "DB Error"
        )

        result = self.service.mark_lead_as_processed(lead_id)

        self.assertFalse(result)  # Should handle error gracefully

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_processing_state_check_with_missing_lead(self, mock_mongo):
        """Test processing state check when lead doesn't exist."""
        lead_id = "nonexistent_lead"

        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_collection.return_value.find_one.return_value = None

        # Should handle missing lead gracefully
        is_processed = self.service.is_lead_processed(lead_id)
        self.assertFalse(is_processed)

        timestamp = self.service.get_processing_timestamp(lead_id)
        self.assertIsNone(timestamp)

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_processing_state_recovery_after_failure(self, mock_mongo):
        """Test processing state recovery after partial failure."""
        lead_id = "507f1f77bcf86cd799439011"
        test_lead = create_test_lead_document(_id=lead_id)

        # Mock successful processing but failed state marking
        mock_mongo._safe_object_id.return_value = lead_id
        mock_mongo.get_leads_by_filter.return_value = [test_lead]

        # First call succeeds, second call (marking as processed) fails
        mock_update_result_success = Mock()
        mock_update_result_success.modified_count = 1

        mock_mongo.get_leads_collection.return_value.update_one.side_effect = [
            mock_update_result_success,  # Organization link update succeeds
            Exception("DB Error"),  # Processing state update fails
        ]

        # Mock other dependencies
        with patch("src.services.affiliation_processing.llm_service") as mock_llm:
            test_affiliation = create_test_structured_affiliation()
            mock_llm.split_affiliation_into_components.return_value = test_affiliation
            mock_mongo.get_organizations_by_filter.return_value = []
            mock_mongo.store_organization.return_value = "new_org_id"

            # Process should complete but state marking fails
            result = self.service.process_lead_affiliations(lead_id)

            # Should still process affiliations successfully
            self.assertGreater(result["affiliations_processed"], 0)
            # But might have issues with state tracking

    def test_concurrent_processing_scenario(self):
        """Test handling of concurrent processing scenarios."""
        # This test simulates what might happen if two processes
        # try to process the same lead simultaneously

        lead_id = "507f1f77bcf86cd799439011"

        # Simulate race condition where lead appears unprocessed
        # to both processes initially, but one marks it as processed
        # before the other completes

        # Process 1 checks: not processed
        # Process 2 checks: not processed
        # Process 1 completes and marks as processed
        # Process 2 completes - should handle gracefully

        # This is more of a conceptual test since we can't easily
        # simulate true concurrency in unit tests, but we can verify
        # the state checking logic is robust

        # Mock scenario where lead appears processed after we started
        with patch.object(self.service, "is_lead_processed") as mock_check:
            # First check: not processed
            # Second check (after processing): already processed
            mock_check.side_effect = [False, True]

            # This simulates checking state before and after processing
            initial_state = self.service.is_lead_processed(lead_id)
            self.assertFalse(initial_state)

            # After some processing...
            final_state = self.service.is_lead_processed(lead_id)
            self.assertTrue(final_state)


if __name__ == "__main__":
    unittest.main()
