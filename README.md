# Optobiolabs Leads: Research Pipeline and Management System

A comprehensive system for automated research data collection, processing, and analysis, featuring a unified command-line interface (CLI) for streamlined management and monitoring.

## Overview

The Optobiolabs Leads system is designed to automate the entire lifecycle of research data, from multi-source collection to intelligent processing and advanced analysis. It consolidates all operations under a single, powerful CLI, providing a consistent and efficient way to interact with the system.

## Key Features

### Core Pipeline
- **Unified CLI**: A single command-line interface (`python -m src.app.main`) for all operations, including running pipelines, starting the web UI, and managing the API.
- **Multi-Source Data Collection**: Automated scraping from academic databases like ArXiv and PubMed, and other institutional sources.
- **Intelligent Data Processing**: Advanced algorithms for author extraction, organization linking (with ROR integration), and comprehensive content analysis.
- **Advanced Scoring System**: Proprietary algorithms for relevance and completeness scoring of research data.
- **MongoDB Integration**: Robust and scalable data storage and retrieval using MongoDB.
- **AI-Powered Analysis**: Leveraging Large Language Models (LLMs) for sophisticated article evaluation and in-depth content analysis.

## Quick Start

### 1. Install Dependencies

```bash
# Clone the repository
git clone <repository-url>
cd optobiolabs_leads

# Install production dependencies
pip install -r requirements.txt

# For development (includes testing, linting, and Jupyter support)
pip install -r requirements-dev.txt
```

### 2. Configure Environment

```bash
# Copy environment template
cp .env.example .env

# Edit configuration file
nano .env
```

Required environment variables:
```bash
# MongoDB Configuration
MONGO_URI=mongodb://localhost:27017/
MONGO_DATABASE_NAME=researcher_db_v4

# API Keys
GEMINI_API_KEY=your_gemini_api_key
GOOGLE_API_KEY=your_google_api_key
EXA_API_KEY=your_exa_api_key

```

### 3. Start the API

All main application components are started via the unified CLI:

```bash
# Start the API server
python -m src.app.main run-api
```

### 4. Run Pipeline Components

Pipeline components can be executed from the command line using the unified CLI:

```bash
# Run the complete research pipeline
python -m src.app.main run-pipeline

# Run a specific pipeline component (e.g., Arxiv scraper)
python -m src.app.main run-pipeline --component arxiv

# Run the researcher discovery pipeline
python -m src.app.main run-pipeline --component researcher_discovery

# Run components with custom parameters (New!)
python -m src.app.main run-pipeline --component pubmed --param max_results=50 --param max_age_months=6
```

**Component-Specific Parameters**: The CLI now supports passing custom parameters to individual components using `--param key=value` flags. This allows you to override default settings such as maximum results, time ranges, batch sizes, and more. See [`docs/running_components.md`](docs/running_components.md) for detailed parameter documentation.

## System Architecture

### Directory Structure

```
optobiolabs_leads/
├── src/                         # Main application source code
│   ├── app/                     # Unified application entry points (CLI, Web UI, API)
│   │   ├── __main__.py          # Main CLI entrypoint
│   │   ├── api.py               # API application logic
│   │   └── blueprints/          # Modular Flask blueprints
│   ├── pipelines/               # Multi-stage data processing pipelines
│   ├── scrapers/                # Data collection modules (ArXiv, PubMed, etc.)
│   ├── services/                # Core business logic and external integrations
│   ├── shared/                  # Common utilities, configurations, and data models
│   └── utils/                   # General helper functions
├── scripts/                     # Standalone utility and maintenance scripts (one-off tasks)
├── docs/                        # Project documentation
├── logs/                        # Application logs
├── tests/                       # Comprehensive test suite
├── .env.example                 # Template for environment variables
├── requirements.txt             # Production Python dependencies
├── requirements-dev.txt         # Development, testing, and linting dependencies
└── pyproject.toml               # Project configuration (e.g., Black, pytest)
```

### Core Components

#### Application Layer (`src/app/`)
- **Unified CLI (`src/app/__main__.py`)**: The central entry point for all system operations, providing a consistent command-line interface.
- **API (`src/app/api.py`)**: The Flask application providing programmatic access to system functionalities.
- **Blueprints (`src/app/blueprints/`)**: Modular organization of API routes.

#### Data Pipelines (`src/pipelines/`)
- Orchestrates multi-stage data processing workflows, such as researcher discovery and data extraction.

#### Data Collection (`src/scrapers/`)
- Modules for collecting raw data from various sources (e.g., ArXiv, PubMed, author publications).

#### Services (`src/services/`)
- Encapsulates core business logic and integrations with external APIs (e.g., Article Evaluation, Organization Linking, ProxyCurl Enrichment, ROR Client, Scoring).

#### Shared Utilities (`src/shared/`)
- Provides common functionalities used across the application, including centralized configuration management (`src/shared/config.py`), MongoDB interactions (`src/shared/mongo_handler.py`), LLM service integration (`src/shared/llm_service.py`), and Pydantic data models (`src/shared/pydantic_models.py`).

#### General Utilities (`src/utils/`)
- Contains helper functions for tasks like web scraping and email extraction.

#### Standalone Scripts (`scripts/`)
- Reserved for one-off maintenance, data migration, or utility scripts that are not part of the main application's import graph (e.g., ROR enrichment, MongoDB collection consolidation).

## Scripts Directory Documentation

The [`scripts/`](scripts) directory contains 13 utility scripts for database management, data migration, and system maintenance. These scripts are designed for one-off tasks and administrative operations, separate from the main application workflow.

### Data Migration & Schema Management

Scripts for evolving the database schema and migrating data between different formats and structures.

#### [`migrate_legacy_data.py`](scripts/migrate_legacy_data.py)

**Purpose:** Performs comprehensive migration of all documents from legacy collections to the modern data model with robust deduplication logic.

**Usage:**
```bash
# Preview migration changes (safe)
python scripts/migrate_legacy_data.py --dry-run

# Execute migration with progress reporting
python scripts/migrate_legacy_data.py --no-dry-run --verbose

# Migrate with custom batch size
python scripts/migrate_legacy_data.py --no-dry-run --batch-size 500
```

**When to Use:** When transitioning from legacy data structures to the current unified schema. Essential for major system upgrades.

**Dependencies:** MongoDB connection, proper environment configuration, sufficient disk space for processing.

#### [`mongodb_collection_consolidation.py`](scripts/mongodb_collection_consolidation.py)

**Purpose:** Consolidates redundant collections into a cleaner, more maintainable data model according to the optimized schema design.

**Usage:**
```bash
# Preview consolidation changes
python scripts/mongodb_collection_consolidation.py --dry-run

# Execute consolidation with custom backup suffix
python scripts/mongodb_collection_consolidation.py --backup-suffix migration_2024
```

**When to Use:** When implementing the optimized database schema to reduce redundancy and improve performance.

**Dependencies:** [`DataMigrationService`](src/services/data_migration.py), backup storage capacity.

#### [`migrate_affiliation_to_array.py`](scripts/migrate_affiliation_to_array.py)

**Purpose:** Migrates single affiliation string fields to affiliations array format with intelligent merging and deduplication.

**Usage:**
```bash
# Preview migration for all leads
python scripts/migrate_affiliation_to_array.py --dry-run

# Create backup and migrate with limit
python scripts/migrate_affiliation_to_array.py --no-dry-run --limit 100 --backup-collection leads_backup

# Resume interrupted migration
python scripts/migrate_affiliation_to_array.py --no-dry-run --resume-from 60f1b2c3d4e5f6a7b8c9d0e1
```

**When to Use:** When transitioning from single affiliation fields to the new array-based affiliation system.

**Dependencies:** MongoDB connection, optional backup collection space, leads collection with affiliation data.

#### [`setup_optimized_collections.py`](scripts/setup_optimized_collections.py)

**Purpose:** Sets up optimized MongoDB collections with proper indexes according to the consolidated schema design.

**Usage:**
```bash
# Set up all optimized collections
python scripts/setup_optimized_collections.py
```

**When to Use:** When initializing a new database or rebuilding collections with optimized structure and indexes.

**Dependencies:** MongoDB connection, sufficient permissions for collection and index creation.

### Database Diagnostics & Repair

Scripts for identifying and fixing data or index-related issues in the MongoDB database.

#### [`diagnose_duplicate_key_issue.py`](scripts/diagnose_duplicate_key_issue.py)

**Purpose:** Diagnoses MongoDB duplicate key errors by analyzing existing indexes and identifying conflicting data states.

**Usage:**
```bash
# Run comprehensive diagnostic analysis
python scripts/diagnose_duplicate_key_issue.py

# Enable verbose debug logging
python scripts/diagnose_duplicate_key_issue.py --verbose
```

**When to Use:** When experiencing E11000 duplicate key errors during migration or data insertion operations.

**Dependencies:** MongoDB connection, leads and research_articles collections.

#### [`fix_doi_unique_index.py`](scripts/fix_doi_unique_index.py)

**Purpose:** Fixes the MongoDB DOI unique index constraint that prevents articles with null DOI values from being inserted.

**Usage:**
```bash
# Analyze and fix DOI index issues
python scripts/fix_doi_unique_index.py
```

**When to Use:** When encountering duplicate key errors during article scraping due to multiple null DOI values.

**Dependencies:** MongoDB connection, articles collection access, backup capabilities.

#### [`fix_duplicate_key_migration.py`](scripts/fix_duplicate_key_migration.py)

**Purpose:** Fixes E11000 duplicate key errors by managing indexes around migration operations.

**Usage:**
```bash
# Preview the fix process
python scripts/fix_duplicate_key_migration.py --dry-run

# Execute the complete fix
python scripts/fix_duplicate_key_migration.py --verbose
```

**When to Use:** When migration scripts fail due to duplicate key errors that prevent successful data migration.

**Dependencies:** Migration scripts, MongoDB connection, index backup capabilities.

#### [`verify_doi_fix.py`](scripts/verify_doi_fix.py)

**Purpose:** Verifies that the DOI unique index fix worked correctly by checking the articles collection state.

**Usage:**
```bash
# Verify DOI fix implementation
python scripts/verify_doi_fix.py
```

**When to Use:** After running [`fix_doi_unique_index.py`](scripts/fix_doi_unique_index.py) to confirm the fix was successful.

**Dependencies:** MongoDB connection, articles collection.

#### [`test_collection_consolidation.py`](scripts/test_collection_consolidation.py)

**Purpose:** Tests and validates the collection consolidation process with detailed analysis of database state.

**Usage:**
```bash
# Run basic consolidation analysis
python scripts/test_collection_consolidation.py

# Include detailed analysis with sample data
python scripts/test_collection_consolidation.py --detailed
```

**When to Use:** Before running collection consolidation to ensure the process will succeed without issues.

**Dependencies:** [`DatabaseAnalysisService`](src/services/database_analysis.py), MongoDB connection.

### Data Enrichment & Processing

Scripts that process and enhance the core data with additional information and intelligence.

#### [`process_lead_affiliations.py`](scripts/process_lead_affiliations.py)

**Purpose:** Provides comprehensive batch processing for lead affiliations using AI-powered parsing and organization linking.

**Usage:**
```bash
# Preview processing with human-readable output
python scripts/process_lead_affiliations.py --dry-run --limit 100

# Debug mode with detailed AI processing insights
python scripts/process_lead_affiliations.py --debug --dry-run --limit 10

# Execute processing with progress reporting
python scripts/process_lead_affiliations.py --no-dry-run --verbose --report-file reports/affiliation_processing.json
```

**When to Use:** When processing lead affiliations to create organization records and establish relationships between leads and organizations.

**Dependencies:** [`AffiliationProcessingService`](src/services/affiliation_processing.py), AI/LLM services, MongoDB connection.

#### [`ror_enrichment.py`](scripts/ror_enrichment.py)

**Purpose:** Provides comprehensive batch processing for ROR enrichment and deduplication operations on existing organization data.

**Usage:**
```bash
# Preview enrichment changes
python scripts/ror_enrichment.py --mode=enrich --dry-run

# Execute enrichment for limited organizations
python scripts/ror_enrichment.py --mode=enrich --limit=100

# Full processing with deduplication
python scripts/ror_enrichment.py --mode=full --report-file=reports/ror_processing.json
```

**When to Use:** When enriching organization data with Research Organization Registry (ROR) information and removing duplicates.

**Dependencies:** [`OrganizationLinkingService`](src/services/organization_linking.py), ROR API access, MongoDB connection.

### Analysis & Monitoring

Scripts for analyzing data quality and monitoring system health and performance.

#### [`analyze_sample_affiliations.py`](scripts/analyze_sample_affiliations.py)

**Purpose:** Analyzes sample affiliation records to identify patterns, components, and edge cases for model design optimization.

**Usage:**
```bash
# Analyze 100 sample affiliations
python scripts/analyze_sample_affiliations.py
```

**When to Use:** During development of affiliation processing models to understand data patterns and optimize parsing strategies.

**Dependencies:** MongoDB connection, leads collection with affiliation data, analysis output directory.

#### [`ror_monitoring.py`](scripts/ror_monitoring.py)

**Purpose:** Provides comprehensive monitoring and maintenance capabilities for ROR data quality management with automated alerts.

**Usage:**
```bash
# Generate current quality report
python scripts/ror_monitoring.py --report --output reports/ror_quality.json

# Check organizations needing manual review
python scripts/ror_monitoring.py --review-needed

# Run weekly maintenance (dry run)
python scripts/ror_monitoring.py --weekly-maintenance --dry-run

# Generate comprehensive quarterly review
python scripts/ror_monitoring.py --quarterly-review --output reports/quarterly_review.json
```

**When to Use:** For ongoing monitoring of ROR data quality, maintenance scheduling, and generating compliance reports.

**Dependencies:** [`OrganizationLinkingService`](src/services/organization_linking.py), ROR API access, historical data for trend analysis.

---

## Configuration

The system's configuration is primarily managed through environment variables, with a consolidated internal configuration system.

### Environment Variables

Key environment variables are defined in the `.env` file (copied from `.env.example`):

#### Database Configuration
```bash
MONGO_URI=mongodb://localhost:27017/
MONGO_DATABASE_NAME=researcher_db_v4
MONGO_LEADS_COLLECTION=leads
MONGO_ORGANIZATIONS_COLLECTION=organizations
MONGO_ARTICLES_COLLECTION=research_articles
```

#### API Integration
```bash
GEMINI_API_KEY=your_gemini_api_key       # Google Gemini for AI analysis
GOOGLE_API_KEY=your_google_api_key       # Google services integration
EXA_API_KEY=your_exa_api_key            # Exa search API
PROXYCURL_API_KEY=your_proxycurl_key    # LinkedIn data enrichment
```

#### Web Scraping
```bash
SCRAPING_DELAY_MIN=1                     # Minimum delay between requests
SCRAPING_DELAY_MAX=3                     # Maximum delay between requests
MAX_RETRIES=3                           # Maximum retry attempts
REQUEST_TIMEOUT=30                      # Request timeout in seconds
```

## Database Schema

### Collections Overview

#### Leads Collection
```javascript
{
  "_id": ObjectId,
  "name": "Dr. Jane Smith",
  "email": "jane.smith@university.edu",
  "organization_name": "Research University",
  "research_areas": ["biotechnology", "genetics"],
  "current_position": "Associate Professor",
  "linkedin_url": "https://linkedin.com/in/janesmith",
  "publications_count": 25,
  "h_index": 12,
  "created_at": ISODate,
  "last_updated": ISODate
}
```

#### Organizations Collection
```javascript
{
  "_id": ObjectId,
  "name": "Research University",
  "display_name": "Research University - Department of Biology",
  "organization_type": "University",
  "website_url": "https://research-university.edu",
  "location": "Cambridge, MA, USA",
  "ror_id": "https://ror.org/12345",
  "member_count": 150,
  "research_focus": ["biotechnology", "life sciences"],
  "created_at": ISODate,
  "last_updated": ISODate
}
```

#### Research Articles Collection
```javascript
{
  "_id": ObjectId,
  "title": "Novel Approaches in Biotechnology",
  "abstract": "This paper presents...",
  "authors": ["Dr. Jane Smith", "Dr. John Doe"],
  "journal": "Nature Biotechnology",
  "doi": "10.1038/nbt.4321",
  "publication_date": ISODate,
  "keywords": ["biotechnology", "innovation"],
  "research_area": "biotechnology",
  "relevance_score": 0.85,
  "created_at": ISODate
}
```

## API Reference

The system provides both a web-based API (via the Flask application) and a Python API for direct programmatic interaction.

### Web API Endpoints

The web API is served by the `src/app/api.py` module and provides endpoints for various functionalities.

#### Health Check
- `GET /health` - System health status (production)

### Python API

Key modules within `src/` can be imported and used directly in Python scripts for programmatic access to system functionalities.

```python
# MongoDB operations
from src.shared.mongo_handler import get_leads_collection
collection = get_leads_collection()
documents = collection.find({"research_areas": "biotechnology"})

# Configuration management (using the consolidated config)
from src.shared.config import get_config
app_config = get_config()
mongo_uri = app_config.mongo_uri

# Running pipeline components programmatically (example)
# This would typically be handled by the CLI or internal orchestration
# from src.pipelines.researcher_data_extraction.process_01_discovery import run_discovery_pipeline
# run_discovery_pipeline()
```

## Deployment

### Development

```bash
# Start development API server with auto-reload
python -m src.app.main run-api --debug

# Access at http://localhost:8000
```

### Production

```bash
# Start production API server
python -m src.app.main run-api

# Or with Gunicorn (for API)
pip install gunicorn
gunicorn --bind 0.0.0.0:8000 --workers 4 "src.app.api:create_app()"
```

### Docker Deployment

```dockerfile
FROM python:3.9-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["python", "-m", "src.app.main", "run-api"]
```

```bash
# Build and run (example for API)
docker build -t optobiolabs-leads .
docker run -p 8000:8000 -e MONGO_URI=mongodb://host:27017/ optobiolabs-leads
```

### Environment-Specific Configuration

#### Development
```bash
FLASK_ENV=development
FLASK_DEBUG=1
MONGO_URI=mongodb://localhost:27017/
```

#### Production
```bash
FLASK_ENV=production
FLASK_DEBUG=0
MONGO_URI=mongodb://prod-server:27017/
FLASK_SECRET_KEY=secure_random_key_here
```

## Monitoring and Maintenance

### Health Checks

The production server includes built-in health monitoring endpoints:

```bash
# Check API health
curl http://localhost:8000/health

# Example Response
{
  "status": "healthy",
  "timestamp": "2025-06-18T13:20:00",
  "database": "connected",
  "version": "1.0.0"
}
```

### Logging

Application logs are automatically generated:

- **Development**: Console output
- **Production**: Rotating log files in `logs/` directory
- **API**: `logs/api_production.log`
- **Pipeline**: `logs/pipeline_execution.log`

### Performance Monitoring

```bash
# Monitor MongoDB performance
mongo --eval "db.currentOp()"

# Check system resources
htop
df -h
```

## Troubleshooting

### Common Issues

#### Application Won't Start
```bash
# Check Python version (3.8+ required)
python --version

# Verify Flask installation
pip show Flask

# Check port availability (for API)
netstat -an | grep :8000
```

#### MongoDB Connection Issues
```bash
# Test MongoDB connection
mongo mongodb://localhost:27017/researcher_db_v4 --eval "db.stats()"

# Check MongoDB service
systemctl status mongod  # Linux
brew services list | grep mongo  # macOS
```

#### Configuration Load Errors
```bash
# Check environment variables
env | grep MONGO
env | grep API_KEY
```

### Debug Mode

Enable detailed error reporting for development:

```bash
# Development mode with debug enabled for API
python -m src.app.main run-api --debug

# Or set environment variable for Flask
export FLASK_DEBUG=1
python -m src.app.main run-api
```

## Documentation

### User Guides
- **Configuration Guide**: [`docs/configuration_guide.md`](docs/configuration_guide.md)

### Developer Documentation
- **Architecture Overview**: [`docs/architecture_overview.md`](docs/architecture_overview.md)
- **Code Structure**: [`docs/code_structure.md`](docs/code_structure.md)
- **Running Components**: [`docs/running_components.md`](docs/running_components.md)

### Troubleshooting
- **Common Issues**: [`docs/troubleshooting.md`](docs/troubleshooting.md)

## Testing

### Test Structure

The project uses a unified test structure that mirrors the `src/` directory organization:

```
tests/
├── __init__.py                 # Test package initialization
├── conftest.py                 # Global test fixtures and configuration
├── run_tests.py                # Unified test runner
├── test_comprehensive_validation.py  # System-wide validation tests
├── app/                        # Tests for src/app modules (API, CLI)
├── services/                   # Service layer tests
│   ├── test_scoring_system.py
│   ├── test_ai_service_integration.py
│   ├── test_connection_detection_integration.py
│   ├── test_organization_linking_integration.py
│   ├── test_profile_link_discovery.py
│   ├── test_proxycurl_integration.py
│   └── test_ror_integration.py
├── pipelines/                  # Pipeline tests
│   ├── test_detailed_progress.py
│   └── test_paper_progress.py
├── shared/                     # Shared utilities tests
├── scrapers/                   # Scraper tests
└── utils/                      # Utility function tests
```

### Running Tests

The unified test runner provides multiple ways to execute tests:

```bash
# Run all tests with coverage
pytest

# Using the enhanced test runner
python tests/run_tests.py

# Run specific test categories
python tests/run_tests.py --category app
python tests/run_tests.py --category services

# Run specific test modules
python tests/run_tests.py --module app.config_manager
python tests/run_tests.py --module services.scoring

# Run integration tests only
python tests/run_tests.py --integration-only

# Generate HTML coverage report
python tests/run_tests.py --html-coverage

# Include slow/performance tests
python tests/run_tests.py --include-slow

# Verbose output
python tests/run_tests.py --verbose
```

### Test Configuration

Tests are configured via [`pyproject.toml`](pyproject.toml):

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = "test_*.py"
python_classes = "Test*"
python_functions = "test_*"
addopts = "-v --tb=short --strict-markers"
markers = [
    "slow: marks tests as slow (deselect with '-m \"not slow\"')",
    "integration: marks tests as integration tests",
    "unit: marks tests as unit tests",
]

[tool.coverage.run]
source = ["src"] # Updated to reflect consolidated src directory
omit = [
    "tests/*",
    "*/tests/*",
    "*/test_*.py",
    "*/__pycache__/*",
    "*/migrations/*",
    "*/venv/*",
    "*/.venv/*",
]
```

### Test Types

- **Unit Tests**: Test individual functions and classes in isolation
- **Integration Tests**: Test interactions between components
- **Service Tests**: Test business logic and external integrations
- **Pipeline Tests**: Test end-to-end workflow execution

### Writing Tests

When adding new tests, follow the established structure:

1. Place tests in the appropriate directory that mirrors `src/`
2. Use descriptive test names that explain what is being tested
3. Include both positive and negative test cases
4. Mock external dependencies appropriately
5. Add integration markers for tests that require external services

Example test structure:
```python
"""
Tests for src/services/scoring/completeness_scorer.py
"""
import pytest
from unittest.mock import Mock, patch

from src.services.scoring.completeness_scorer import calculate_completeness_score


class TestCompletenessScorer:
    """Test suite for completeness scoring functionality"""
    
    def test_calculate_completeness_score_complete_data(self):
        """Test scoring with complete lead data"""
        # Test implementation here
        pass
        
    @pytest.mark.integration
    def test_calculate_completeness_score_integration(self):
        """Integration test with real database"""
        # Integration test implementation here
        pass
```

## Contributing

### Development Setup

```bash
# Clone repository
git clone <repository-url>
cd optobiolabs_leads

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/macOS
venv\Scripts\activate     # Windows

# Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt  # Development dependencies

# Set up pre-commit hooks
pre-commit install
```

### Code Standards

This project enforces consistent code quality through automated formatting and linting:

- **Code Formatting**: [Black](https://black.readthedocs.io/) with 88-character line length
- **Linting**: [Flake8](https://flake8.pycqa.org/) for code quality checks
- **Pre-commit Hooks**: Automatic formatting and linting on every commit
- **Import Sorting**: [isort](https://pycqa.github.io/isort/) for organized imports
- **Security**: [Bandit](https://bandit.readthedocs.io/) for security vulnerability scanning

**Configuration Files:**
- [`pyproject.toml`](pyproject.toml) - Black formatter and tool configuration
- [`.flake8`](.flake8) - Linting rules and exclusions
- [`.pre-commit-config.yaml`](.pre-commit-config.yaml) - Pre-commit hooks setup

**Quick Start:**
```bash
# Install and set up pre-commit hooks (one-time setup)
pre-commit install

# Format code manually
black .

# Check code quality
flake8

# Run all pre-commit hooks
pre-commit run --all-files
```

For detailed instructions on code formatting and development workflow, see the [Installation Setup Guide](docs/installation_setup.md#code-formatting-and-quality-standards).

**Additional Standards:**
- **Python**: Follow PEP 8 style guidelines (enforced by Black and Flake8)
- **JavaScript**: Use ES6+ standards for frontend code
- **Documentation**: Comprehensive docstrings and comments
- **Testing**: Unit tests for all new functionality

### Pull Request Process

1. Fork the repository
2. Create a feature branch
3. Make changes with appropriate tests
4. Update documentation
5. Submit pull request with detailed description

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Support

### Getting Help
- Check the troubleshooting documentation
- Review log files for detailed error information
- Search existing issues in the repository

### Reporting Issues
Include the following information:
- System information (OS, Python version)
- Complete error messages and stack traces
- Steps to reproduce the issue
- Configuration details (without sensitive data)

### Feature Requests
We welcome suggestions for new features and improvements. Please describe:
- Use case and problem being solved
- Proposed solution or approach
- Expected impact and benefits

---

**Last Updated**: 2025-06-22
**Version**: 1.1.0
**Python Requirements**: 3.8+
**MongoDB Version**: 4.4+
