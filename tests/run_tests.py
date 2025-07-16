#!/usr/bin/env python3
"""
Unified Test Suite Runner
=========================

Comprehensive test runner for the entire optobiolabs_leads application with
coverage reporting and detailed test results.

Usage:
    # Run all tests with coverage
    python tests/run_tests.py

    # Run specific test category
    python tests/run_tests.py --category services

    # Run specific test module
    python tests/run_tests.py --module services.test_scoring_system

    # Run integration tests only
    python tests/run_tests.py --integration-only

    # Run with verbose output
    python tests/run_tests.py --verbose

    # Generate HTML coverage report
    python tests/run_tests.py --html-coverage

    # Run performance tests (slower)
    python tests/run_tests.py --include-slow
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


def run_command(cmd, capture_output=True):
    """Run a command and return the result"""
    try:
        if capture_output:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            return result.returncode, result.stdout, result.stderr
        else:
            result = subprocess.run(cmd, shell=True)
            return result.returncode, "", ""
    except Exception as e:
        return 1, "", str(e)


def check_dependencies():
    """Check if required testing dependencies are installed"""
    required_packages = ["pytest", "pytest-cov", "pytest-mock"]
    missing_packages = []

    for package in required_packages:
        try:
            __import__(package.replace("-", "_"))
        except ImportError:
            missing_packages.append(package)

    if missing_packages:
        print("❌ Missing required testing packages:")
        for package in missing_packages:
            print(f"   - {package}")
        print("\nInstall them with:")
        print(f"   pip install {' '.join(missing_packages)}")
        return False

    print("✅ All testing dependencies are installed")
    return True


def run_tests(args):
    """Run the test suite based on provided arguments"""
    print("🧪 Unified Test Suite Runner")
    print("=" * 50)

    # Check dependencies
    if not check_dependencies():
        return 1

    # Build pytest command
    cmd_parts = ["python", "-m", "pytest"]

    # Add test directory
    test_dir = Path(__file__).parent

    # Determine which tests to run
    if args.module:
        # Handle module path like ui.test_config_manager
        module_path = args.module.replace(".", "/")
        if not module_path.startswith("test_"):
            module_path = f"test_{module_path}"
        if not module_path.endswith(".py"):
            module_path = f"{module_path}.py"
        cmd_parts.append(str(test_dir / module_path))
    elif args.category:
        cmd_parts.append(str(test_dir / args.category))
    elif args.integration_only:
        cmd_parts.extend(["-m", "integration"])
    else:
        cmd_parts.append(str(test_dir))

    # Add coverage if requested (default)
    if not args.no_coverage:
        cmd_parts.extend(
            [
                "--cov=src",
                "--cov-report=term-missing",
            ]
        )

        if args.html_coverage:
            cmd_parts.append("--cov-report=html:tests/htmlcov")

    # Add verbose output
    if args.verbose:
        cmd_parts.append("-v")
    else:
        cmd_parts.append("-q")

    # Include slow tests
    if not args.include_slow:
        cmd_parts.extend(["-m", '"not slow"'])

    # Add additional pytest args
    if args.pytest_args:
        cmd_parts.extend(args.pytest_args.split())

    # Run the tests
    cmd = " ".join(cmd_parts)
    print(f"🔄 Running command: {cmd}")
    print("-" * 50)

    start_time = time.time()
    returncode, stdout, stderr = run_command(cmd, capture_output=False)
    end_time = time.time()

    print("-" * 50)
    print(f"⏱️  Tests completed in {end_time - start_time:.2f} seconds")

    if returncode == 0:
        print("✅ All tests passed!")

        if args.html_coverage:
            coverage_path = test_dir / "htmlcov" / "index.html"
            if coverage_path.exists():
                print(f"📊 HTML coverage report generated: {coverage_path}")
                print(f"   Open in browser: file://{coverage_path.absolute()}")
    else:
        print("❌ Some tests failed!")

    return returncode


def run_quick_validation():
    """Run a quick validation of the core test framework"""
    print("🚀 Running Quick System Validation")
    print("-" * 40)

    validations = [
        (
            "Core src modules",
            "import src; import src.shared; import src.services",
        ),
        (
            "Test framework",
            "import pytest; import tests.conftest",
        ),
        (
            "Configuration system",
            "from src.shared.config import config",
        ),
        (
            "MongoDB handler",
            "from src.shared.mongo_handler import MongoHandler",
        ),
    ]

    all_passed = True
    warnings = []

    for description, import_statement in validations:
        try:
            exec(import_statement)
            print(f"✅ {description}")
        except Exception as e:
            print(f"⚠️  {description}: {e}")
            warnings.append(f"{description}: {e}")

    print("-" * 40)
    if len(warnings) == 0:
        print("✅ All core imports successful - test framework ready")
    elif len(warnings) <= 2:
        print("⚠️  Minor import issues detected - test framework mostly functional")
    else:
        print("❌ Major import issues - check dependencies and structure")
        all_passed = False

    return len(warnings) <= 2


def main():
    """Main test runner function"""
    parser = argparse.ArgumentParser(
        description="Unified Test Suite Runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    parser.add_argument(
        "--module",
        "-m",
        help="Run tests for specific module (e.g., services.scoring, app.test_integration)",
    )

    parser.add_argument(
        "--category",
        "-c",
        choices=["app", "services", "shared", "scrapers", "pipelines", "utils"],
        help="Run tests for specific category only (mirrors src/ structure)",
    )

    parser.add_argument(
        "--integration-only", action="store_true", help="Run integration tests only"
    )

    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Verbose test output"
    )

    parser.add_argument(
        "--no-coverage", action="store_true", help="Skip coverage reporting"
    )

    parser.add_argument(
        "--html-coverage", action="store_true", help="Generate HTML coverage report"
    )

    parser.add_argument(
        "--include-slow", action="store_true", help="Include slow/integration tests"
    )

    parser.add_argument(
        "--quick-validation",
        action="store_true",
        help="Run quick system validation only",
    )

    parser.add_argument("--pytest-args", help="Additional arguments to pass to pytest")

    args = parser.parse_args()

    # Quick validation mode
    if args.quick_validation:
        success = run_quick_validation()
        return 0 if success else 1

    # Run full test suite
    return run_tests(args)


if __name__ == "__main__":
    sys.exit(main())
