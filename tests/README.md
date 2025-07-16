# Enhanced Test Framework Structure

## Overview

This document describes the enhanced test framework structure as part of **Phase 2: Test Framework Enhancement** from the [REPOSITORY_CLEANUP_GUIDE.md](../REPOSITORY_CLEANUP_GUIDE.md).

## Test Directory Structure

The `tests/` directory now mirrors the `src/` directory structure for consistency and maintainability:

```
tests/
├── __init__.py                 # Test package initialization
├── conftest.py                 # Shared pytest fixtures and configuration  
├── run_tests.py               # Unified test runner (MAIN ENTRY POINT)
├── README.md                  # This documentation
├── test_comprehensive_validation.py  # High-level integration tests
├── htmlcov/                   # Test coverage reports (generated)
│
├── app/                       # Tests for src/app/ (application layer)
│   └── __init__.py
│
├── services/                  # Tests for src/services/ (business logic)
│   ├── __init__.py
│   ├── test_scoring_system.py
│   ├── test_ai_service_integration.py
│   ├── test_connection_detection_integration.py
│   ├── test_connection_tracking.py
│   ├── test_organization_linking_integration.py
│   ├── test_profile_link_discovery.py
│   ├── test_proxycurl_integration.py
│   └── test_ror_integration.py
│
├── shared/                    # Tests for src/shared/ (common utilities)
│   └── __init__.py
│
├── scrapers/                  # Tests for src/scrapers/ (data collection)
│   └── __init__.py
│
├── pipelines/                 # Tests for src/pipelines/ (data processing)
│   ├── __init__.py
│   ├── test_detailed_progress.py
│   └── test_paper_progress.py
│
├── utils/                     # Tests for src/utils/ (helper functions)
│   └── __init__.py
│
└── ui/                        # Tests for UI components (legacy during transition)
    ├── __init__.py
    ├── test_config_manager.py
    ├── test_flask_ui_final_validation.py
    ├── test_integration.py
    ├── test_mongodb_viewer.py
    └── test_script_runner.py
```

## Usage

### Unified Test Runner

The main entry point for all testing is [`tests/run_tests.py`](run_tests.py). This consolidates all test execution and provides comprehensive options:

```bash
# Run all tests with coverage
python tests/run_tests.py

# Run tests for specific categories (mirrors src/ structure)
python tests/run_tests.py --category services
python tests/run_tests.py --category app
python tests/run_tests.py --category shared

# Run specific test module
python tests/run_tests.py --module services.test_scoring_system

# Run integration tests only
python tests/run_tests.py --integration-only

# Generate HTML coverage report
python tests/run_tests.py --html-coverage

# Run with verbose output
python tests/run_tests.py --verbose
```

### Quick System Validation

```bash
# Quick validation of imports and basic functionality
python tests/run_tests.py --quick-validation
```

## Key Improvements

### 1. **Consolidated Configuration**
- Single [`conftest.py`](conftest.py) with shared fixtures
- Standardized import path management
- Comprehensive mock configurations

### 2. **Standardized Structure**
- Tests mirror the `src/` directory structure exactly
- Consistent naming conventions (`test_*.py`)
- Clear separation of concerns by module type

### 3. **Unified Test Runner**
- Single entry point for all test execution
- Comprehensive CLI options
- Built-in coverage reporting
- Category-based test organization

### 4. **Preparation for Phase 3**
- Structure ready for upcoming src/ consolidation
- Forward-compatible import patterns
- Graceful handling of legacy UI structure during transition

## Migration Status

### Completed ✅
- [x] Created standardized test directory structure
- [x] Enhanced unified test runner with category support
- [x] Added `tests/app/` directory for application tests
- [x] Consolidated root-level test files
- [x] Improved import path management in conftest.py

### Deprecated (Phase 3 Cleanup) ⚠️
- [`test_scoring_system.py`](../test_scoring_system.py) (root level) → Use `tests/run_tests.py --category services`

### Legacy Support During Transition 🔄
- `tests/ui/` tests maintained until Phase 3 UI consolidation
- Graceful fallback import patterns in fixtures

## Configuration

The test framework uses:
- **pytest** as the test runner
- **pytest-cov** for coverage reporting  
- **pytest-mock** for mocking capabilities
- Configuration in [`pyproject.toml`](../pyproject.toml)

## Next Steps (Phase 3)

When Phase 3 structural refactoring occurs:
1. UI tests will be moved to `tests/app/` when UI modules move to `src/app/`
2. Import paths will be updated to reflect the new unified structure
3. Legacy compatibility layers will be removed
4. Root-level deprecated files will be deleted

## Benefits

- **Maintainability**: Clear structure makes tests easy to find and maintain
- **Scalability**: Structure grows naturally with the codebase
- **Consistency**: Mirrors source code organization
- **Tooling**: Single test runner for all scenarios
- **Coverage**: Comprehensive reporting and organization
- **Future-Ready**: Prepared for Phase 3 structural changes
