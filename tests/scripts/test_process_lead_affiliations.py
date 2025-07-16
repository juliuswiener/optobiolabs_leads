"""
Integration tests for the batch processing script process_lead_affiliations.py.

This test suite covers the complete batch processing workflow including
CLI argument parsing, processing state tracking, progress reporting,
and report generation.
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock, Mock, call, patch

import pytest

# Add src directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

# Import the batch processor class
from scripts.process_lead_affiliations import (
    AffiliationBatchProcessor,
    confirm_processing_operation,
    main,
)
from tests.fixtures.affiliation_test_data import (
    AffiliationTestData,
    create_test_lead_document,
)


class TestAffiliationBatchProcessor(unittest.TestCase):
    """Test suite for AffiliationBatchProcessor."""

    def setUp(self):
        """Set up test fixtures before each test method."""
        self.test_data = AffiliationTestData()
        self.sample_leads = self.test_data.get_sample_lead_data()

        # Create processor with test configuration
        self.processor = AffiliationBatchProcessor(
            batch_size=2, dry_run=True, verbose=False, limit=5
        )

    def tearDown(self):
        """Clean up after each test method."""
        pass


class TestBatchProcessorInitialization(TestAffiliationBatchProcessor):
    """Test batch processor initialization and configuration."""

    def test_processor_initialization_default(self):
        """Test processor initialization with default values."""
        processor = AffiliationBatchProcessor()

        self.assertEqual(processor.batch_size, 100)
        self.assertTrue(processor.dry_run)
        self.assertFalse(processor.verbose)
        self.assertIsNone(processor.limit)
        self.assertIsNone(processor.resume_from)
        self.assertFalse(processor.force_reprocess)
        self.assertIsNone(processor.processed_after)

    def test_processor_initialization_custom(self):
        """Test processor initialization with custom values."""
        processor = AffiliationBatchProcessor(
            batch_size=50,
            dry_run=False,
            verbose=True,
            limit=100,
            resume_from="507f1f77bcf86cd799439011",
            force_reprocess=True,
            processed_after="2024-01-01",
        )

        self.assertEqual(processor.batch_size, 50)
        self.assertFalse(processor.dry_run)
        self.assertTrue(processor.verbose)
        self.assertEqual(processor.limit, 100)
        self.assertEqual(processor.resume_from, "507f1f77bcf86cd799439011")
        self.assertTrue(processor.force_reprocess)
        self.assertEqual(processor.processed_after, "2024-01-01")

    def test_processor_stats_initialization(self):
        """Test that statistics are properly initialized."""
        processor = AffiliationBatchProcessor()

        required_stats = [
            "total_leads_found",
            "total_leads_processed",
            "total_affiliations_processed",
            "total_organizations_created",
            "total_organizations_matched",
            "total_links_created",
            "total_migrations_performed",
            "total_errors",
            "total_skipped",
            "total_already_processed",
            "total_newly_processed",
            "batches_processed",
            "processing_time",
            "average_time_per_lead",
            "leads_per_second",
        ]

        for stat in required_stats:
            self.assertIn(stat, processor.stats)

        # Verify initial values
        self.assertEqual(processor.stats["total_leads_found"], 0)
        self.assertEqual(processor.stats["total_errors"], 0)
        self.assertEqual(processor.stats["processing_time"], 0.0)


class TestGetLeadsWithAffiliations(TestAffiliationBatchProcessor):
    """Test _get_leads_with_affiliations method."""

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_get_leads_with_affiliations_success(self, mock_mongo):
        """Test successful retrieval of leads with affiliations."""
        mock_mongo.get_leads_by_filter.return_value = self.sample_leads[:3]

        leads = self.processor._get_leads_with_affiliations()

        self.assertEqual(len(leads), 3)
        self.assertEqual(self.processor.stats["total_leads_found"], 3)

        # Verify query structure includes affiliation filters
        call_args = mock_mongo.get_leads_by_filter.call_args[0][0]
        self.assertIn("$or", call_args)

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_get_leads_with_affiliations_safe_mode(self, mock_mongo):
        """Test safe mode excludes already processed leads."""
        processor = AffiliationBatchProcessor(force_reprocess=False)
        mock_mongo.get_leads_by_filter.return_value = self.sample_leads[:2]

        leads = processor._get_leads_with_affiliations()

        # Verify query includes filter for unprocessed leads
        call_args = mock_mongo.get_leads_by_filter.call_args[0][0]
        self.assertIn("affiliation_processed", call_args)
        self.assertEqual(call_args["affiliation_processed"]["$exists"], False)

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_get_leads_with_affiliations_force_reprocess(self, mock_mongo):
        """Test force reprocess mode includes all leads."""
        processor = AffiliationBatchProcessor(force_reprocess=True)
        mock_mongo.get_leads_by_filter.return_value = self.sample_leads

        leads = processor._get_leads_with_affiliations()

        # Verify query does NOT filter by processing state
        call_args = mock_mongo.get_leads_by_filter.call_args[0][0]
        # Should not have affiliation_processed filter in force mode
        self.assertNotIn("affiliation_processed", call_args)

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_get_leads_with_affiliations_with_limit(self, mock_mongo):
        """Test limit functionality."""
        mock_mongo.get_leads_by_filter.return_value = self.sample_leads

        leads = self.processor._get_leads_with_affiliations()

        # Should be limited to 5 as set in setUp
        self.assertLessEqual(len(leads), 5)

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_get_leads_with_affiliations_with_resume(self, mock_mongo):
        """Test resume functionality."""
        processor = AffiliationBatchProcessor(resume_from="507f1f77bcf86cd799439012")
        mock_mongo._safe_object_id.return_value = "507f1f77bcf86cd799439012"
        mock_mongo.get_leads_by_filter.return_value = self.sample_leads[1:]

        leads = processor._get_leads_with_affiliations()

        # Verify query includes resume filter
        call_args = mock_mongo.get_leads_by_filter.call_args[0][0]
        self.assertIn("_id", call_args)
        self.assertIn("$gte", call_args["_id"])

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_get_leads_with_affiliations_processed_after(self, mock_mongo):
        """Test processed-after filtering."""
        processor = AffiliationBatchProcessor(
            force_reprocess=True, processed_after="2024-01-01"
        )
        mock_mongo.get_leads_by_filter.return_value = self.sample_leads[:1]

        leads = processor._get_leads_with_affiliations()

        # Verify query includes date filter
        call_args = mock_mongo.get_leads_by_filter.call_args[0][0]
        self.assertIn("affiliation_processed", call_args)
        self.assertIn("$gte", call_args["affiliation_processed"])

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_get_leads_with_affiliations_invalid_resume_id(self, mock_mongo):
        """Test handling of invalid resume ID."""
        processor = AffiliationBatchProcessor(resume_from="invalid_id")
        mock_mongo._safe_object_id.return_value = None

        leads = processor._get_leads_with_affiliations()

        self.assertEqual(len(leads), 0)

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_get_leads_with_affiliations_database_error(self, mock_mongo):
        """Test handling of database errors."""
        mock_mongo.get_leads_by_filter.side_effect = Exception("Database error")

        leads = self.processor._get_leads_with_affiliations()

        self.assertEqual(len(leads), 0)


class TestProcessBatch(TestAffiliationBatchProcessor):
    """Test _process_batch method."""

    def setUp(self):
        """Set up additional mocks for batch processing tests."""
        super().setUp()
        self.mock_affiliation_service = Mock()
        self.processor.affiliation_service = self.mock_affiliation_service

    def test_process_batch_dry_run(self):
        """Test batch processing in dry-run mode."""
        batch_leads = self.sample_leads[:2]

        result = self.processor._process_batch(batch_leads, 1)

        self.assertEqual(result["batch_number"], 1)
        self.assertEqual(result["batch_size"], 2)
        self.assertEqual(result["leads_processed"], 2)
        self.assertGreater(result["processing_time"], 0)

    @patch("scripts.process_lead_affiliations.time.time")
    def test_process_batch_live_mode(self, mock_time):
        """Test batch processing in live mode."""
        # Setup time mocking for consistent timing
        mock_time.side_effect = [1000, 1001, 1002]  # start, processing start, end

        processor = AffiliationBatchProcessor(dry_run=False, batch_size=1)
        processor.affiliation_service = self.mock_affiliation_service

        # Mock successful processing
        self.mock_affiliation_service.is_lead_processed.return_value = False
        self.mock_affiliation_service.process_lead_affiliations.return_value = {
            "affiliations_processed": 1,
            "organizations_created": 1,
            "organizations_matched": 0,
            "links_created": 1,
            "migration_performed": False,
            "errors": 0,
        }

        batch_leads = [self.sample_leads[0]]
        result = processor._process_batch(batch_leads, 1)

        self.assertEqual(result["leads_processed"], 1)
        self.assertEqual(result["newly_processed"], 1)
        self.assertEqual(result["organizations_created"], 1)
        self.assertEqual(result["links_created"], 1)
        self.assertEqual(result["errors"], 0)

        # Verify service was called
        self.mock_affiliation_service.process_lead_affiliations.assert_called_once()

    def test_process_batch_skip_already_processed(self):
        """Test skipping already processed leads."""
        processor = AffiliationBatchProcessor(dry_run=False, force_reprocess=False)
        processor.affiliation_service = self.mock_affiliation_service

        # Mock lead as already processed
        self.mock_affiliation_service.is_lead_processed.return_value = True
        self.mock_affiliation_service.get_processing_timestamp.return_value = (
            datetime.now(timezone.utc)
        )

        batch_leads = [self.sample_leads[0]]
        result = processor._process_batch(batch_leads, 1)

        self.assertEqual(result["already_processed"], 1)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["newly_processed"], 0)

        # Should not call process_lead_affiliations
        self.mock_affiliation_service.process_lead_affiliations.assert_not_called()

    def test_process_batch_error_handling(self):
        """Test batch processing error handling."""
        processor = AffiliationBatchProcessor(dry_run=False)
        processor.affiliation_service = self.mock_affiliation_service

        # Mock error during processing
        self.mock_affiliation_service.is_lead_processed.return_value = False
        self.mock_affiliation_service.process_lead_affiliations.side_effect = Exception(
            "Processing error"
        )

        batch_leads = [self.sample_leads[0]]
        result = processor._process_batch(batch_leads, 1)

        self.assertEqual(result["errors"], 1)
        self.assertEqual(len(processor.error_leads), 1)
        self.assertIn("Processing error", processor.error_leads[0]["error"])


class TestSimulateLeadProcessing(TestAffiliationBatchProcessor):
    """Test _simulate_lead_processing method."""

    def test_simulate_lead_processing_with_affiliations_array(self):
        """Test simulation with affiliations array."""
        lead = create_test_lead_document(
            affiliations=["MIT", "Stanford University", ""]
        )

        result = self.processor._simulate_lead_processing(lead)

        self.assertEqual(result["affiliations_count"], 2)  # Empty string filtered out
        self.assertFalse(result["would_migrate"])
        self.assertEqual(len(result["affiliation_strings"]), 2)

    def test_simulate_lead_processing_with_single_affiliation(self):
        """Test simulation with single affiliation field."""
        lead = create_test_lead_document(affiliation="MIT Computer Science")
        # Remove affiliations field to trigger migration simulation
        if "affiliations" in lead:
            del lead["affiliations"]

        result = self.processor._simulate_lead_processing(lead)

        self.assertEqual(result["affiliations_count"], 1)
        self.assertTrue(result["would_migrate"])
        self.assertEqual(result["affiliation_strings"][0], "MIT Computer Science")

    def test_simulate_lead_processing_no_affiliations(self):
        """Test simulation with no affiliations."""
        lead = create_test_lead_document()
        # Remove affiliation fields
        if "affiliation" in lead:
            del lead["affiliation"]
        if "affiliations" in lead:
            del lead["affiliations"]

        result = self.processor._simulate_lead_processing(lead)

        self.assertEqual(result["affiliations_count"], 0)
        self.assertFalse(result["would_migrate"])
        self.assertEqual(len(result["affiliation_strings"]), 0)


class TestProcessAllLeads(TestAffiliationBatchProcessor):
    """Test process_all_leads method."""

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_process_all_leads_success(self, mock_mongo):
        """Test successful processing of all leads."""
        mock_mongo.get_leads_by_filter.return_value = self.sample_leads[:3]

        stats = self.processor.process_all_leads()

        self.assertIsInstance(stats, dict)
        self.assertEqual(stats["total_leads_found"], 3)
        self.assertGreater(stats["total_leads_processed"], 0)
        self.assertGreater(stats["processing_time"], 0)
        self.assertGreater(stats["batches_processed"], 0)

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_process_all_leads_no_leads(self, mock_mongo):
        """Test processing when no leads are found."""
        mock_mongo.get_leads_by_filter.return_value = []

        stats = self.processor.process_all_leads()

        self.assertEqual(stats["total_leads_found"], 0)
        self.assertEqual(stats["total_leads_processed"], 0)

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_process_all_leads_with_batching(self, mock_mongo):
        """Test that leads are properly batched."""
        # Create more leads than batch size
        extended_leads = self.sample_leads * 3  # 15 leads
        mock_mongo.get_leads_by_filter.return_value = extended_leads

        processor = AffiliationBatchProcessor(batch_size=4, dry_run=True)
        stats = processor.process_all_leads()

        # Should process multiple batches
        expected_batches = (len(extended_leads) + 3) // 4  # Ceiling division
        self.assertEqual(stats["batches_processed"], expected_batches)


class TestValidationAndReporting(TestAffiliationBatchProcessor):
    """Test validation and reporting functionality."""

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_validate_before_processing_success(self, mock_mongo):
        """Test successful validation."""
        mock_mongo.get_mongo_client.return_value.admin.command.return_value = True
        mock_mongo.get_leads_collection.return_value.count_documents.return_value = 100
        mock_mongo.get_leads_by_filter.return_value = self.sample_leads[:5]

        mock_service = Mock()
        mock_service.get_processing_stats.return_value = {"total_organizations": 10}
        self.processor.affiliation_service = mock_service

        result = self.processor.validate_before_processing()

        self.assertTrue(result)

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_validate_before_processing_no_leads(self, mock_mongo):
        """Test validation when no leads exist."""
        mock_mongo.get_mongo_client.return_value.admin.command.return_value = True
        mock_mongo.get_leads_collection.return_value.count_documents.return_value = 0

        result = self.processor.validate_before_processing()

        self.assertFalse(result)

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_validate_before_processing_db_error(self, mock_mongo):
        """Test validation with database error."""
        mock_mongo.get_mongo_client.return_value.admin.command.side_effect = Exception(
            "DB error"
        )

        result = self.processor.validate_before_processing()

        self.assertFalse(result)

    def test_generate_report_structure(self):
        """Test report generation structure."""
        # Populate some test data
        self.processor.stats["total_leads_processed"] = 5
        self.processor.stats["total_errors"] = 1
        self.processor.processed_leads = [
            {"lead_id": "test1", "lead_name": "Test Lead 1"},
            {"lead_id": "test2", "lead_name": "Test Lead 2"},
        ]
        self.processor.error_leads = [{"lead_id": "test3", "error": "Test error"}]

        report = self.processor.generate_report()

        # Verify report structure
        required_sections = [
            "metadata",
            "summary_statistics",
            "batch_reports",
            "processed_leads_sample",
            "error_leads",
            "skipped_leads",
        ]

        for section in required_sections:
            self.assertIn(section, report)

        # Verify metadata
        self.assertIn("generated_at", report["metadata"])
        self.assertIn("processing_mode", report["metadata"])
        self.assertEqual(report["metadata"]["processing_mode"], "dry_run")

        # Verify statistics
        self.assertEqual(report["summary_statistics"]["total_leads_processed"], 5)
        self.assertEqual(report["summary_statistics"]["total_errors"], 1)

    def test_generate_report_with_file_output(self):
        """Test report generation with file output."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            report_file = f.name

        try:
            report = self.processor.generate_report(report_file)

            # Verify file was created
            self.assertTrue(Path(report_file).exists())

            # Verify file content
            with open(report_file, "r") as f:
                saved_report = json.load(f)

            self.assertEqual(
                report["metadata"]["generated_at"],
                saved_report["metadata"]["generated_at"],
            )

        finally:
            # Cleanup
            Path(report_file).unlink(missing_ok=True)


class TestValidateReprocessingImpact(TestAffiliationBatchProcessor):
    """Test _validate_reprocessing_impact method."""

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_validate_reprocessing_impact_safe_mode(self, mock_mongo):
        """Test validation in safe mode (no validation needed)."""
        processor = AffiliationBatchProcessor(force_reprocess=False)

        result = processor._validate_reprocessing_impact()

        self.assertTrue(result)
        # Should not call mongo in safe mode
        mock_mongo.get_leads_by_filter.assert_not_called()

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_validate_reprocessing_impact_force_mode(self, mock_mongo):
        """Test validation in force reprocess mode."""
        processor = AffiliationBatchProcessor(force_reprocess=True)

        # Mock leads that would be reprocessed
        mock_mongo.get_leads_by_filter.return_value = self.sample_leads[:3]
        mock_mongo._safe_object_id.return_value = "valid_id"

        result = processor._validate_reprocessing_impact()

        self.assertTrue(result)
        mock_mongo.get_leads_by_filter.assert_called()

    @patch("scripts.process_lead_affiliations.mongo_handler")
    def test_validate_reprocessing_impact_with_date_filter(self, mock_mongo):
        """Test validation with processed-after date filter."""
        processor = AffiliationBatchProcessor(
            force_reprocess=True, processed_after="2024-01-01"
        )

        mock_mongo.get_leads_by_filter.return_value = self.sample_leads[:2]

        result = processor._validate_reprocessing_impact()

        self.assertTrue(result)

        # Verify query includes date filter
        call_args = mock_mongo.get_leads_by_filter.call_args[0][0]
        self.assertIn("affiliation_processed", call_args)
        self.assertIn("$gte", call_args["affiliation_processed"])


class TestProgressReporting(TestAffiliationBatchProcessor):
    """Test progress reporting functionality."""

    def test_progress_iterator_basic(self):
        """Test basic progress iterator functionality."""
        items = ["item1", "item2", "item3"]

        # Test without tqdm (fallback)
        collected_items = []
        for item in self.processor._progress_iterator(items, "Test Progress"):
            collected_items.append(item)

        self.assertEqual(collected_items, items)

    def test_progress_iterator_verbose_mode(self):
        """Test progress iterator in verbose mode."""
        processor = AffiliationBatchProcessor(verbose=True)
        items = ["item1", "item2", "item3", "item4", "item5"]

        collected_items = []
        for item in processor._progress_iterator(items, "Test Progress"):
            collected_items.append(item)

        self.assertEqual(collected_items, items)

    def test_log_final_summary(self):
        """Test final summary logging."""
        # Set up some statistics
        self.processor.stats.update(
            {
                "total_leads_found": 10,
                "total_leads_processed": 8,
                "total_already_processed": 2,
                "total_newly_processed": 6,
                "total_errors": 1,
                "processing_time": 30.5,
            }
        )

        # Should not raise an exception
        with self.assertLogs(level="INFO"):
            self.processor._log_final_summary()


class TestCLIFunctionality(unittest.TestCase):
    """Test CLI-related functionality."""

    def test_confirm_processing_operation_dry_run(self):
        """Test confirmation for dry run mode."""
        args = Mock()
        args.dry_run = True

        result = confirm_processing_operation(args)

        self.assertTrue(result)  # Should always return True for dry runs

    @patch("builtins.input")
    def test_confirm_processing_operation_live_mode_yes(self, mock_input):
        """Test confirmation for live mode with yes response."""
        args = Mock()
        args.dry_run = False
        args.limit = None
        args.force_reprocess = False
        args.processed_after = None

        mock_input.return_value = "yes"

        result = confirm_processing_operation(args)

        self.assertTrue(result)

    @patch("builtins.input")
    def test_confirm_processing_operation_live_mode_no(self, mock_input):
        """Test confirmation for live mode with no response."""
        args = Mock()
        args.dry_run = False
        args.limit = None
        args.force_reprocess = False
        args.processed_after = None

        mock_input.return_value = "no"

        result = confirm_processing_operation(args)

        self.assertFalse(result)

    @patch("builtins.input")
    def test_confirm_processing_operation_force_reprocess_warning(self, mock_input):
        """Test confirmation shows force reprocess warning."""
        args = Mock()
        args.dry_run = False
        args.limit = 10
        args.force_reprocess = True
        args.processed_after = "2024-01-01"

        mock_input.return_value = "yes"

        result = confirm_processing_operation(args)

        self.assertTrue(result)


class TestIntegrationScenarios(TestAffiliationBatchProcessor):
    """Test integration scenarios with complex data."""

    def test_complex_batch_processing_scenario(self):
        """Test complex batch processing scenario with various lead types."""
        # Create leads with different affiliation scenarios
        complex_leads = [
            create_test_lead_document(
                _id="lead1",
                name="Dr. Single Affiliation",
                affiliation="MIT Computer Science",
            ),
            create_test_lead_document(
                _id="lead2",
                name="Dr. Multiple Affiliations",
                affiliations=["Stanford University", "Google Research"],
            ),
            create_test_lead_document(
                _id="lead3",
                name="Dr. Already Processed",
                affiliations=["Harvard University"],
                affiliation_processed=datetime.now(timezone.utc),
            ),
            create_test_lead_document(
                _id="lead4", name="Dr. Empty Affiliation", affiliation=""
            ),
        ]

        # Remove affiliations from first lead to test migration
        if "affiliations" in complex_leads[0]:
            del complex_leads[0]["affiliations"]

        # Remove affiliation fields from last lead
        if "affiliation" in complex_leads[3]:
            del complex_leads[3]["affiliation"]
        if "affiliations" in complex_leads[3]:
            del complex_leads[3]["affiliations"]

        with patch("scripts.process_lead_affiliations.mongo_handler") as mock_mongo:
            mock_mongo.get_leads_by_filter.return_value = complex_leads

            processor = AffiliationBatchProcessor(batch_size=2, dry_run=True)
            stats = processor.process_all_leads()

            # Should process leads successfully
            self.assertGreater(stats["total_leads_processed"], 0)
            self.assertEqual(stats["total_leads_found"], 4)
            self.assertEqual(stats["batches_processed"], 2)  # 4 leads / 2 per batch


if __name__ == "__main__":
    unittest.main()
