"""
Performance and load tests for affiliation processing system.

This test suite covers performance aspects including batch processing
performance, organization caching effectiveness, memory usage,
and concurrent processing scenarios.
"""

import gc
import os
import sys
import time
import unittest
from datetime import datetime, timezone
from typing import Any, Dict, List
from unittest.mock import Mock, patch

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


class TestAffiliationProcessingPerformance(unittest.TestCase):
    """Performance tests for affiliation processing system."""

    def setUp(self):
        """Set up test fixtures before each test method."""
        self.service = AffiliationProcessingService()
        self.test_data = AffiliationTestData()

        # Performance thresholds (adjust based on requirements)
        self.max_processing_time_per_lead = 2.0  # seconds
        self.max_batch_processing_time = 10.0  # seconds for small batch
        self.max_memory_growth_mb = 50  # MB

    def tearDown(self):
        """Clean up after each test method."""
        self.service._organization_cache.clear()
        gc.collect()  # Force garbage collection


class TestBatchProcessingPerformance(TestAffiliationProcessingPerformance):
    """Test batch processing performance with various configurations."""

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_batch_processing_performance_small_batch(self, mock_llm, mock_mongo):
        """Test performance with small batch size."""
        # Create test leads
        num_leads = 10
        test_leads = []
        for i in range(num_leads):
            lead = create_test_lead_document(
                _id=f"lead_{i:03d}",
                name=f"Dr. Test {i}",
                affiliation=f"University {i}, Department {i}",
            )
            test_leads.append(lead)

        # Setup mocks for fast processing
        mock_mongo.get_leads_by_filter.return_value = test_leads
        mock_mongo._safe_object_id.side_effect = lambda x: x
        mock_llm.split_affiliation_into_components.return_value = (
            create_test_structured_affiliation()
        )
        mock_mongo.get_organizations_by_filter.return_value = []
        mock_mongo.store_organization.side_effect = lambda x: f"org_{id(x)}"

        mock_update_result = Mock()
        mock_update_result.modified_count = 1
        mock_mongo.get_leads_collection.return_value.update_one.return_value = (
            mock_update_result
        )

        # Test with different batch sizes
        batch_sizes = [2, 5, 10]
        performance_results = {}

        for batch_size in batch_sizes:
            processor = AffiliationBatchProcessor(
                batch_size=batch_size, dry_run=False, limit=num_leads
            )
            processor.affiliation_service = self.service

            start_time = time.time()
            stats = processor.process_all_leads()
            processing_time = time.time() - start_time

            performance_results[batch_size] = {
                "processing_time": processing_time,
                "leads_per_second": num_leads / processing_time
                if processing_time > 0
                else 0,
                "stats": stats,
            }

            # Performance assertions
            self.assertLess(
                processing_time,
                self.max_batch_processing_time,
                f"Batch size {batch_size} took too long: {processing_time:.2f}s",
            )
            self.assertEqual(stats["total_leads_processed"], num_leads)
            self.assertEqual(stats["total_errors"], 0)

        # Verify that smaller batch sizes don't significantly slow down processing
        # (accounting for overhead, larger batches should be at least as fast)
        self.assertGreaterEqual(
            performance_results[10]["leads_per_second"],
            performance_results[2]["leads_per_second"] * 0.8,  # Allow 20% overhead
            "Larger batch sizes should be more efficient",
        )

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_batch_processing_performance_large_dataset(self, mock_llm, mock_mongo):
        """Test performance with larger dataset."""
        # Create larger test dataset
        num_leads = 100
        test_leads = []
        for i in range(num_leads):
            lead = create_test_lead_document(
                _id=f"large_lead_{i:04d}",
                name=f"Dr. Large Test {i}",
                affiliation=f"Large University {i % 10}, Department {i % 5}",
            )
            test_leads.append(lead)

        # Setup mocks
        mock_mongo.get_leads_by_filter.return_value = test_leads
        mock_mongo._safe_object_id.side_effect = lambda x: x
        mock_llm.split_affiliation_into_components.return_value = (
            create_test_structured_affiliation()
        )
        mock_mongo.get_organizations_by_filter.return_value = []
        mock_mongo.store_organization.side_effect = lambda x: f"large_org_{id(x)}"

        mock_update_result = Mock()
        mock_update_result.modified_count = 1
        mock_mongo.get_leads_collection.return_value.update_one.return_value = (
            mock_update_result
        )

        processor = AffiliationBatchProcessor(
            batch_size=20, dry_run=False, limit=num_leads
        )
        processor.affiliation_service = self.service

        start_time = time.time()
        stats = processor.process_all_leads()
        processing_time = time.time() - start_time

        # Performance metrics
        leads_per_second = num_leads / processing_time if processing_time > 0 else 0
        batches_per_second = (
            stats["batches_processed"] / processing_time if processing_time > 0 else 0
        )

        # Assertions
        self.assertEqual(stats["total_leads_processed"], num_leads)
        self.assertEqual(stats["total_errors"], 0)
        self.assertGreater(
            leads_per_second, 5.0, "Should process at least 5 leads per second"
        )
        self.assertGreater(
            batches_per_second, 0.2, "Should process at least 0.2 batches per second"
        )

        # Log performance metrics
        print(f"\nLarge dataset performance:")
        print(f"  Total leads: {num_leads}")
        print(f"  Processing time: {processing_time:.2f}s")
        print(f"  Leads per second: {leads_per_second:.2f}")
        print(f"  Batches per second: {batches_per_second:.2f}")


class TestOrganizationCachingEffectiveness(TestAffiliationProcessingPerformance):
    """Test organization caching performance and effectiveness."""

    def test_cache_hit_performance(self):
        """Test performance improvement from cache hits."""
        # Pre-populate cache
        test_org_names = [
            "Massachusetts Institute of Technology",
            "Stanford University",
            "University of California, Berkeley",
            "Harvard University",
            "Google Research",
        ]

        for i, org_name in enumerate(test_org_names):
            cache_key = org_name.lower().strip()
            self.service._organization_cache[cache_key] = f"cached_org_{i}"

        # Test cache performance
        cache_hit_times = []
        for org_name in test_org_names:
            affiliation = create_test_structured_affiliation(institution_name=org_name)

            start_time = time.time()
            result = self.service.upsert_organization(affiliation)
            cache_hit_time = time.time() - start_time
            cache_hit_times.append(cache_hit_time)

            # Verify cache hit
            self.assertTrue(result["success"])
            self.assertFalse(result["created"])  # Should find existing, not create

        # Cache hits should be very fast
        avg_cache_hit_time = sum(cache_hit_times) / len(cache_hit_times)
        self.assertLess(
            avg_cache_hit_time, 0.001, "Cache hits should be sub-millisecond"
        )

    @patch("src.services.affiliation_processing.mongo_handler")
    def test_cache_miss_vs_hit_performance(self, mock_mongo):
        """Compare performance of cache hits vs misses."""
        # Setup for cache miss (database lookup)
        mock_mongo.get_organizations_by_filter.return_value = []
        mock_mongo.store_organization.return_value = "new_org_id"

        # Test cache miss performance
        affiliation_miss = create_test_structured_affiliation(
            institution_name="Cache Miss University"
        )

        start_time = time.time()
        result_miss = self.service.upsert_organization(affiliation_miss)
        cache_miss_time = time.time() - start_time

        self.assertTrue(result_miss["success"])
        self.assertTrue(result_miss["created"])

        # Now test cache hit performance (organization should be cached)
        cache_key = "cache miss university"  # lowercase
        self.service._organization_cache[cache_key] = "cached_org_id"

        start_time = time.time()
        result_hit = self.service.upsert_organization(affiliation_miss)
        cache_hit_time = time.time() - start_time

        self.assertTrue(result_hit["success"])
        self.assertFalse(result_hit["created"])

        # Cache hit should be significantly faster
        performance_improvement = (
            cache_miss_time / cache_hit_time if cache_hit_time > 0 else float("inf")
        )
        self.assertGreater(
            performance_improvement,
            10,
            f"Cache should provide at least 10x improvement, got {performance_improvement:.1f}x",
        )

    def test_cache_memory_usage(self):
        """Test cache memory usage with large number of organizations."""
        import sys

        # Measure initial cache size
        initial_cache_size = len(self.service._organization_cache)
        initial_memory = sys.getsizeof(self.service._organization_cache)

        # Add many organizations to cache
        num_orgs = 1000
        for i in range(num_orgs):
            cache_key = f"test university {i}"
            org_id = f"test_org_{i:04d}"
            self.service._organization_cache[cache_key] = org_id

        # Measure final cache size
        final_cache_size = len(self.service._organization_cache)
        final_memory = sys.getsizeof(self.service._organization_cache)

        # Verify cache growth
        self.assertEqual(final_cache_size - initial_cache_size, num_orgs)

        # Memory usage should be reasonable
        memory_growth_bytes = final_memory - initial_memory
        memory_growth_mb = memory_growth_bytes / (1024 * 1024)

        self.assertLess(
            memory_growth_mb,
            10,
            f"Cache memory usage too high: {memory_growth_mb:.2f} MB for {num_orgs} entries",
        )

        # Test cache access performance with large cache
        test_key = "test university 500"
        start_time = time.time()
        cached_value = self.service._organization_cache.get(test_key)
        access_time = time.time() - start_time

        self.assertIsNotNone(cached_value)
        self.assertLess(
            access_time, 0.001, "Cache access should remain fast with large cache"
        )


class TestMemoryUsageAndLeaks(TestAffiliationProcessingPerformance):
    """Test memory usage patterns and detect potential memory leaks."""

    def test_memory_usage_during_batch_processing(self):
        """Test memory usage during batch processing."""
        import os

        import psutil

        # Get current process
        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss / (1024 * 1024)  # MB

        # Create and process multiple batches
        num_iterations = 5
        batch_size = 20

        for iteration in range(num_iterations):
            # Create test leads for this iteration
            test_leads = []
            for i in range(batch_size):
                lead = create_test_lead_document(
                    _id=f"mem_test_{iteration}_{i:03d}",
                    name=f"Dr. Memory Test {iteration}-{i}",
                    affiliation=f"Memory University {i}",
                )
                test_leads.append(lead)

            # Process leads (dry run to avoid DB operations)
            with patch("scripts.process_lead_affiliations.mongo_handler") as mock_mongo:
                mock_mongo.get_leads_by_filter.return_value = test_leads

                processor = AffiliationBatchProcessor(
                    batch_size=10, dry_run=True, limit=batch_size
                )
                processor.process_all_leads()

            # Clear references and force garbage collection
            del test_leads
            del processor
            gc.collect()

        # Check final memory usage
        final_memory = process.memory_info().rss / (1024 * 1024)  # MB
        memory_growth = final_memory - initial_memory

        self.assertLess(
            memory_growth,
            self.max_memory_growth_mb,
            f"Memory growth too high: {memory_growth:.2f} MB",
        )

    def test_organization_cache_cleanup(self):
        """Test that organization cache can be properly cleaned up."""
        # Fill cache with test data
        initial_size = len(self.service._organization_cache)

        for i in range(100):
            key = f"cleanup_test_org_{i}"
            value = f"org_id_{i}"
            self.service._organization_cache[key] = value

        # Verify cache growth
        filled_size = len(self.service._organization_cache)
        self.assertEqual(filled_size - initial_size, 100)

        # Clear cache
        self.service._organization_cache.clear()

        # Verify cleanup
        cleared_size = len(self.service._organization_cache)
        self.assertEqual(cleared_size, 0)

    def test_no_circular_references(self):
        """Test that processing doesn't create circular references."""
        import weakref

        # Create service and track it with weak reference
        service = AffiliationProcessingService()
        service_ref = weakref.ref(service)

        # Create processor and track it
        processor = AffiliationBatchProcessor(dry_run=True)
        processor.affiliation_service = service
        processor_ref = weakref.ref(processor)

        # Simulate some processing to create potential circular references
        test_leads = [create_test_lead_document() for _ in range(5)]

        with patch("scripts.process_lead_affiliations.mongo_handler") as mock_mongo:
            mock_mongo.get_leads_by_filter.return_value = test_leads
            processor.process_all_leads()

        # Remove references
        del service
        del processor
        del test_leads

        # Force garbage collection
        gc.collect()

        # Check that objects were properly garbage collected
        self.assertIsNone(service_ref(), "Service should be garbage collected")
        self.assertIsNone(processor_ref(), "Processor should be garbage collected")


class TestConcurrentProcessingScenarios(TestAffiliationProcessingPerformance):
    """Test concurrent processing scenarios and thread safety considerations."""

    def test_multiple_service_instances_isolation(self):
        """Test that multiple service instances don't interfere with each other."""
        # Create multiple service instances
        service1 = AffiliationProcessingService()
        service2 = AffiliationProcessingService()
        service3 = AffiliationProcessingService()

        # Populate caches with different data
        service1._organization_cache["test_org_1"] = "id_1_from_service_1"
        service2._organization_cache["test_org_2"] = "id_2_from_service_2"
        service3._organization_cache["test_org_3"] = "id_3_from_service_3"

        # Verify isolation
        self.assertIn("test_org_1", service1._organization_cache)
        self.assertNotIn("test_org_1", service2._organization_cache)
        self.assertNotIn("test_org_1", service3._organization_cache)

        self.assertIn("test_org_2", service2._organization_cache)
        self.assertNotIn("test_org_2", service1._organization_cache)
        self.assertNotIn("test_org_2", service3._organization_cache)

        # Test that clearing one cache doesn't affect others
        service1._organization_cache.clear()

        self.assertEqual(len(service1._organization_cache), 0)
        self.assertEqual(len(service2._organization_cache), 1)
        self.assertEqual(len(service3._organization_cache), 1)

    def test_batch_processor_independence(self):
        """Test that multiple batch processors can work independently."""
        # Create multiple processors with different configurations
        processor1 = AffiliationBatchProcessor(batch_size=5, dry_run=True, limit=10)
        processor2 = AffiliationBatchProcessor(batch_size=10, dry_run=True, limit=20)

        # Verify configuration independence
        self.assertEqual(processor1.batch_size, 5)
        self.assertEqual(processor2.batch_size, 10)
        self.assertEqual(processor1.limit, 10)
        self.assertEqual(processor2.limit, 20)

        # Test that statistics are independent
        processor1.stats["total_leads_processed"] = 100
        processor2.stats["total_leads_processed"] = 200

        self.assertEqual(processor1.stats["total_leads_processed"], 100)
        self.assertEqual(processor2.stats["total_leads_processed"], 200)

    def test_processing_state_consistency(self):
        """Test processing state consistency across multiple operations."""
        # This test simulates checking processing state consistency
        # when multiple operations might be updating lead states

        lead_id = "consistency_test_lead"

        # Simulate multiple processors checking the same lead
        service1 = AffiliationProcessingService()
        service2 = AffiliationProcessingService()

        with patch("src.services.affiliation_processing.mongo_handler") as mock_mongo:
            # Mock consistent database state
            mock_mongo._safe_object_id.return_value = lead_id

            # First check: lead not processed
            mock_mongo.get_leads_collection.return_value.find_one.return_value = {
                "_id": lead_id
                # No affiliation_processed field
            }

            result1 = service1.is_lead_processed(lead_id)
            result2 = service2.is_lead_processed(lead_id)

            # Both should see same state
            self.assertEqual(result1, result2)
            self.assertFalse(result1)

            # Simulate lead being marked as processed
            processed_timestamp = datetime.now(timezone.utc)
            mock_mongo.get_leads_collection.return_value.find_one.return_value = {
                "_id": lead_id,
                "affiliation_processed": processed_timestamp,
            }

            result1_after = service1.is_lead_processed(lead_id)
            result2_after = service2.is_lead_processed(lead_id)

            # Both should see updated state
            self.assertEqual(result1_after, result2_after)
            self.assertTrue(result1_after)


class TestPerformanceBenchmarks(TestAffiliationProcessingPerformance):
    """Benchmark tests to establish performance baselines."""

    @patch("src.services.affiliation_processing.mongo_handler")
    @patch("src.services.affiliation_processing.llm_service")
    def test_single_lead_processing_benchmark(self, mock_llm, mock_mongo):
        """Benchmark single lead processing time."""
        # Setup mocks for realistic but fast processing
        test_lead = create_test_lead_document()
        mock_mongo._safe_object_id.return_value = "benchmark_lead"
        mock_mongo.get_leads_by_filter.return_value = [test_lead]
        mock_llm.split_affiliation_into_components.return_value = (
            create_test_structured_affiliation()
        )
        mock_mongo.get_organizations_by_filter.return_value = []
        mock_mongo.store_organization.return_value = "benchmark_org"

        mock_update_result = Mock()
        mock_update_result.modified_count = 1
        mock_mongo.get_leads_collection.return_value.update_one.return_value = (
            mock_update_result
        )

        # Benchmark multiple runs
        num_runs = 10
        processing_times = []

        for run in range(num_runs):
            start_time = time.time()
            result = self.service.process_lead_affiliations("benchmark_lead")
            processing_time = time.time() - start_time
            processing_times.append(processing_time)

            # Verify successful processing
            self.assertEqual(result["errors"], 0)
            self.assertGreater(result["affiliations_processed"], 0)

        # Calculate statistics
        avg_time = sum(processing_times) / len(processing_times)
        min_time = min(processing_times)
        max_time = max(processing_times)

        # Performance assertions
        self.assertLess(
            avg_time,
            self.max_processing_time_per_lead,
            f"Average processing time too high: {avg_time:.3f}s",
        )
        self.assertLess(
            max_time,
            self.max_processing_time_per_lead * 2,
            f"Max processing time too high: {max_time:.3f}s",
        )

        # Log benchmark results
        print(f"\nSingle lead processing benchmark:")
        print(f"  Average time: {avg_time:.3f}s")
        print(f"  Min time: {min_time:.3f}s")
        print(f"  Max time: {max_time:.3f}s")
        print(f"  Runs: {num_runs}")

    def test_organization_cache_performance_benchmark(self):
        """Benchmark organization cache performance."""
        # Test cache population performance
        num_organizations = 1000

        start_time = time.time()
        for i in range(num_organizations):
            cache_key = f"benchmark_org_{i}"
            org_id = f"org_{i:04d}"
            self.service._organization_cache[cache_key] = org_id
        population_time = time.time() - start_time

        # Test cache lookup performance
        lookup_times = []
        for i in range(0, num_organizations, 100):  # Sample every 100th organization
            cache_key = f"benchmark_org_{i}"

            start_time = time.time()
            org_id = self.service._organization_cache.get(cache_key)
            lookup_time = time.time() - start_time
            lookup_times.append(lookup_time)

            self.assertIsNotNone(org_id)

        avg_lookup_time = sum(lookup_times) / len(lookup_times)

        # Performance assertions
        self.assertLess(
            population_time, 0.1, f"Cache population too slow: {population_time:.3f}s"
        )
        self.assertLess(
            avg_lookup_time, 0.0001, f"Cache lookup too slow: {avg_lookup_time:.6f}s"
        )

        # Log benchmark results
        print(f"\nCache performance benchmark:")
        print(
            f"  Population time for {num_organizations} entries: {population_time:.3f}s"
        )
        print(f"  Average lookup time: {avg_lookup_time:.6f}s")
        print(f"  Lookups per second: {1/avg_lookup_time:.0f}")


if __name__ == "__main__":
    # Run with performance timing
    unittest.main(verbosity=2)
