"""
Comprehensive test suite runner for affiliation processing system.

This module provides a unified entry point for running all affiliation
processing tests, including unit tests, integration tests, and performance tests.
It also provides utilities for test reporting and coverage analysis.
"""

import os
import sys
import time
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add src directory to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / "src"))

from tests.scripts.test_process_lead_affiliations import TestAffiliationBatchProcessor
from tests.services.test_affiliation_performance import (
    TestAffiliationProcessingPerformance,
)

# Import all test modules
from tests.services.test_affiliation_processing import TestAffiliationProcessingService
from tests.services.test_processing_state_tracking import TestProcessingStateTracking


class AffiliationTestSuite:
    """
    Comprehensive test suite for affiliation processing system.

    This class provides methods to run different categories of tests
    and generate comprehensive reports on test results and coverage.
    """

    def __init__(self, verbose: bool = True):
        """
        Initialize the test suite.

        Args:
            verbose: Enable verbose test output
        """
        self.verbose = verbose
        self.test_results: Dict[str, Optional[Dict[str, Any]]] = {
            "unit_tests": None,
            "integration_tests": None,
            "performance_tests": None,
            "overall_results": None,
        }

    def run_unit_tests(self) -> unittest.TestResult:
        """
        Run unit tests for AffiliationProcessingService.

        Returns:
            TestResult object containing test results
        """
        print("\n" + "=" * 60)
        print("RUNNING UNIT TESTS")
        print("=" * 60)

        # Create test suite for unit tests
        unit_suite = unittest.TestSuite()

        # Add all unit test classes
        unit_test_classes = [
            TestAffiliationProcessingService,
        ]

        for test_class in unit_test_classes:
            tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
            unit_suite.addTests(tests)

        # Run tests
        runner = unittest.TextTestRunner(
            verbosity=2 if self.verbose else 1, stream=sys.stdout, buffer=True
        )

        start_time = time.time()
        result = runner.run(unit_suite)
        duration = time.time() - start_time

        self.test_results["unit_tests"] = {
            "result": result,
            "duration": duration,
            "tests_run": result.testsRun,
            "failures": len(result.failures),
            "errors": len(result.errors),
            "skipped": len(result.skipped),
        }

        print(f"\nUnit tests completed in {duration:.2f} seconds")
        print(f"Tests run: {result.testsRun}")
        print(f"Failures: {len(result.failures)}")
        print(f"Errors: {len(result.errors)}")
        print(f"Skipped: {len(result.skipped)}")

        return result

    def run_integration_tests(self) -> unittest.TestResult:
        """
        Run integration tests for batch processing and state tracking.

        Returns:
            TestResult object containing test results
        """
        print("\n" + "=" * 60)
        print("RUNNING INTEGRATION TESTS")
        print("=" * 60)

        # Create test suite for integration tests
        integration_suite = unittest.TestSuite()

        # Add all integration test classes
        integration_test_classes = [
            TestAffiliationBatchProcessor,
            TestProcessingStateTracking,
        ]

        for test_class in integration_test_classes:
            tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
            integration_suite.addTests(tests)

        # Run tests
        runner = unittest.TextTestRunner(
            verbosity=2 if self.verbose else 1, stream=sys.stdout, buffer=True
        )

        start_time = time.time()
        result = runner.run(integration_suite)
        duration = time.time() - start_time

        self.test_results["integration_tests"] = {
            "result": result,
            "duration": duration,
            "tests_run": result.testsRun,
            "failures": len(result.failures),
            "errors": len(result.errors),
            "skipped": len(result.skipped),
        }

        print(f"\nIntegration tests completed in {duration:.2f} seconds")
        print(f"Tests run: {result.testsRun}")
        print(f"Failures: {len(result.failures)}")
        print(f"Errors: {len(result.errors)}")
        print(f"Skipped: {len(result.skipped)}")

        return result

    def run_performance_tests(self) -> unittest.TestResult:
        """
        Run performance and load tests.

        Returns:
            TestResult object containing test results
        """
        print("\n" + "=" * 60)
        print("RUNNING PERFORMANCE TESTS")
        print("=" * 60)

        # Create test suite for performance tests
        performance_suite = unittest.TestSuite()

        # Add performance test classes
        performance_test_classes = [
            TestAffiliationProcessingPerformance,
        ]

        for test_class in performance_test_classes:
            tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
            performance_suite.addTests(tests)

        # Run tests
        runner = unittest.TextTestRunner(
            verbosity=2 if self.verbose else 1, stream=sys.stdout, buffer=True
        )

        start_time = time.time()
        result = runner.run(performance_suite)
        duration = time.time() - start_time

        self.test_results["performance_tests"] = {
            "result": result,
            "duration": duration,
            "tests_run": result.testsRun,
            "failures": len(result.failures),
            "errors": len(result.errors),
            "skipped": len(result.skipped),
        }

        print(f"\nPerformance tests completed in {duration:.2f} seconds")
        print(f"Tests run: {result.testsRun}")
        print(f"Failures: {len(result.failures)}")
        print(f"Errors: {len(result.errors)}")
        print(f"Skipped: {len(result.skipped)}")

        return result

    def run_all_tests(self) -> Dict[str, Any]:
        """
        Run all test categories and generate comprehensive report.

        Returns:
            Dictionary containing all test results and summary
        """
        print("\n" + "=" * 80)
        print("AFFILIATION PROCESSING COMPREHENSIVE TEST SUITE")
        print("=" * 80)

        overall_start_time = time.time()

        # Run all test categories
        unit_result = self.run_unit_tests()
        integration_result = self.run_integration_tests()
        performance_result = self.run_performance_tests()

        overall_duration = time.time() - overall_start_time

        # Calculate overall statistics
        unit_results = self.test_results["unit_tests"] or {}
        integration_results = self.test_results["integration_tests"] or {}
        performance_results = self.test_results["performance_tests"] or {}

        total_tests = (
            unit_results.get("tests_run", 0)
            + integration_results.get("tests_run", 0)
            + performance_results.get("tests_run", 0)
        )

        total_failures = (
            unit_results.get("failures", 0)
            + integration_results.get("failures", 0)
            + performance_results.get("failures", 0)
        )

        total_errors = (
            unit_results.get("errors", 0)
            + integration_results.get("errors", 0)
            + performance_results.get("errors", 0)
        )

        total_skipped = (
            unit_results.get("skipped", 0)
            + integration_results.get("skipped", 0)
            + performance_results.get("skipped", 0)
        )

        success_rate = (
            ((total_tests - total_failures - total_errors) / total_tests * 100)
            if total_tests > 0
            else 0
        )

        overall_results = {
            "total_tests": total_tests,
            "total_failures": total_failures,
            "total_errors": total_errors,
            "total_skipped": total_skipped,
            "success_rate": success_rate,
            "total_duration": overall_duration,
            "all_passed": total_failures == 0 and total_errors == 0,
        }

        self.test_results["overall_results"] = overall_results

        # Print comprehensive summary
        self._print_comprehensive_summary()

        return self.test_results

    def _print_comprehensive_summary(self):
        """Print comprehensive summary of all test results."""
        print("\n" + "=" * 80)
        print("COMPREHENSIVE TEST RESULTS SUMMARY")
        print("=" * 80)

        overall = self.test_results["overall_results"]
        if not overall:
            print("No overall results available")
            return

        print(f"Total Tests Run: {overall['total_tests']}")
        print(f"Total Duration: {overall['total_duration']:.2f} seconds")
        print(f"Success Rate: {overall['success_rate']:.1f}%")
        print()

        # Category breakdown
        categories = ["unit_tests", "integration_tests", "performance_tests"]
        category_names = ["Unit Tests", "Integration Tests", "Performance Tests"]

        for category, name in zip(categories, category_names):
            results = self.test_results[category]
            if not results:
                print(f"{name}: Not run")
                continue

            print(f"{name}:")
            print(f"  Tests: {results['tests_run']}")
            print(f"  Duration: {results['duration']:.2f}s")
            print(f"  Failures: {results['failures']}")
            print(f"  Errors: {results['errors']}")
            print(f"  Skipped: {results['skipped']}")

            if results["tests_run"] > 0:
                category_success_rate = (
                    (results["tests_run"] - results["failures"] - results["errors"])
                    / results["tests_run"]
                    * 100
                )
                print(f"  Success Rate: {category_success_rate:.1f}%")
            print()

        # Overall status
        if overall["all_passed"]:
            print("🎉 ALL TESTS PASSED! 🎉")
            print("✅ Affiliation processing system is ready for production deployment")
        else:
            print("❌ SOME TESTS FAILED")
            print(
                f"⚠️  {overall['total_failures']} failures and {overall['total_errors']} errors need attention"
            )

        print()

        # Recommendations
        print("RECOMMENDATIONS:")
        if overall["all_passed"]:
            print("✅ All tests pass - system is ready for deployment")
            print("✅ Consider running tests regularly in CI/CD pipeline")
            print("✅ Monitor performance metrics in production")
        else:
            print("❌ Fix failing tests before deployment")
            print("❌ Review error logs and stack traces")
            print("❌ Consider increasing test coverage for problem areas")

        print("=" * 80)

    def run_specific_test_class(
        self, test_class_name: str
    ) -> Optional[unittest.TestResult]:
        """
        Run a specific test class by name.

        Args:
            test_class_name: Name of the test class to run

        Returns:
            TestResult object if class found, None otherwise
        """
        # Map of available test classes
        available_classes = {
            "TestAffiliationProcessingService": TestAffiliationProcessingService,
            "TestAffiliationBatchProcessor": TestAffiliationBatchProcessor,
            "TestProcessingStateTracking": TestProcessingStateTracking,
            "TestAffiliationProcessingPerformance": TestAffiliationProcessingPerformance,
        }

        if test_class_name not in available_classes:
            print(f"Test class '{test_class_name}' not found.")
            print("Available test classes:")
            for class_name in available_classes.keys():
                print(f"  - {class_name}")
            return None

        test_class = available_classes[test_class_name]

        print(f"\nRunning {test_class_name}...")

        # Create and run test suite
        suite = unittest.TestLoader().loadTestsFromTestCase(test_class)
        runner = unittest.TextTestRunner(
            verbosity=2 if self.verbose else 1, stream=sys.stdout, buffer=True
        )

        start_time = time.time()
        result = runner.run(suite)
        duration = time.time() - start_time

        print(f"\n{test_class_name} completed in {duration:.2f} seconds")
        print(f"Tests run: {result.testsRun}")
        print(f"Failures: {len(result.failures)}")
        print(f"Errors: {len(result.errors)}")
        print(f"Skipped: {len(result.skipped)}")

        return result

    def generate_test_report(self, output_file: Optional[str] = None) -> Dict[str, Any]:
        """
        Generate detailed test report.

        Args:
            output_file: Optional file to save report to

        Returns:
            Dictionary containing detailed test report
        """
        if not any(self.test_results.values()):
            print("No test results available. Run tests first.")
            return {}

        report = {
            "metadata": {
                "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "test_suite_version": "1.0.0",
                "system": "affiliation_processing",
            },
            "summary": self.test_results["overall_results"],
            "categories": {
                "unit_tests": self.test_results["unit_tests"],
                "integration_tests": self.test_results["integration_tests"],
                "performance_tests": self.test_results["performance_tests"],
            },
        }

        if output_file:
            import json

            try:
                with open(output_file, "w") as f:
                    json.dump(report, f, indent=2, default=str)
                print(f"Test report saved to: {output_file}")
            except Exception as e:
                print(f"Failed to save report to {output_file}: {e}")

        return report


def main():
    """Main entry point for running the test suite."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Affiliation Processing Test Suite",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run all tests
  python tests/test_affiliation_suite.py

  # Run only unit tests
  python tests/test_affiliation_suite.py --unit-only

  # Run specific test class
  python tests/test_affiliation_suite.py --class TestAffiliationProcessingService

  # Run with report generation
  python tests/test_affiliation_suite.py --report-file test_results.json
        """,
    )

    parser.add_argument("--unit-only", action="store_true", help="Run only unit tests")

    parser.add_argument(
        "--integration-only", action="store_true", help="Run only integration tests"
    )

    parser.add_argument(
        "--performance-only", action="store_true", help="Run only performance tests"
    )

    parser.add_argument(
        "--class", dest="test_class", help="Run specific test class by name"
    )

    parser.add_argument("--report-file", help="Generate JSON report file")

    parser.add_argument("--quiet", action="store_true", help="Reduce output verbosity")

    args = parser.parse_args()

    # Create test suite
    suite = AffiliationTestSuite(verbose=not args.quiet)

    # Run tests based on arguments
    if args.test_class:
        result = suite.run_specific_test_class(args.test_class)
        exit_code = 0 if result and result.wasSuccessful() else 1
    elif args.unit_only:
        result = suite.run_unit_tests()
        exit_code = 0 if result.wasSuccessful() else 1
    elif args.integration_only:
        result = suite.run_integration_tests()
        exit_code = 0 if result.wasSuccessful() else 1
    elif args.performance_only:
        result = suite.run_performance_tests()
        exit_code = 0 if result.wasSuccessful() else 1
    else:
        # Run all tests
        results = suite.run_all_tests()
        exit_code = 0 if results["overall_results"]["all_passed"] else 1

    # Generate report if requested
    if args.report_file:
        suite.generate_test_report(args.report_file)

    # Exit with appropriate code
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
