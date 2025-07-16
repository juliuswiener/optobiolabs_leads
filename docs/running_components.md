# Running Components and Scripts

This guide explains how to run the various components and standalone scripts of the Optobiolabs Leads system. All primary application components are now managed through a **unified command-line interface (CLI)**, simplifying execution and management.

Before running any components, ensure you have completed the [Installation and Setup Guide](installation_setup.md) and activated your Python virtual environment.

## Running Main Application Components (Unified CLI)

The core application components (pipelines, web UI, API) are executed using the unified CLI entry point: [`python -m src.app.main`](src/app/__main__.py). This consolidates all primary operations into a single, consistent interface.

**Basic Usage:**

```bash
python -m src.app.main <command> [options]
```

### Available Commands:

*   `run-pipeline [--component COMPONENT_NAME]`: Executes the research data pipeline or a specific component within it.
    *   If no `--component` is specified, a default sequence of core pipeline components will run.
    *   **Available Components for `--component`:**
        *   `arxiv`: Runs the Arxiv scraper to fetch and store publications.
        *   `pubmed`: Runs the PubMed scraper to fetch and store publications.
        *   `author_publications`: Runs the Author Publications scraper to find additional papers by existing authors.
        *   `author_emails`: Runs the utility script to extract email addresses from author affiliations in the database.
        *   `researcher_discovery`: Runs the first stage of the researcher data extraction pipeline (lab website discovery).
        *   `researcher_extraction`: Runs the second stage of the researcher data extraction pipeline (personnel data extraction from websites).
        *   `article_evaluation`: Runs the article evaluation service to score articles based on a predefined topic.
        *   `data_migration`: Runs the script to migrate data from legacy collections to the new `leads`, `organizations`, and `research_articles` collections. **Note:** This is typically a one-time operation after setting up the new version.
        *   `proxycurl_enrichment`: Runs the ProxyCurl enrichment service to fetch and add LinkedIn data to leads and organizations.
        *   `all`: Runs a default sequence of most components (legacy scrapers, email extraction, researcher pipelines, article evaluation). This is the default behavior if no `--component` is specified.

*   `run-api [--host HOST] [--port PORT] [--debug]`: Starts the Flask-based API server.
    *   `--host`: The host IP address to bind the API server to (default: 0.0.0.0).
    *   `--port`: The port number on which the API server will listen (default: 8000).
    *   `--debug`: Runs the API in development/debug mode with auto-reload.

### Component-Specific Parameters

The `run-pipeline` command supports component-specific parameters using the `--param` option. This allows you to override default configuration values for individual components:

```bash
python -m src.app.main run-pipeline --component COMPONENT_NAME --param key=value --param key2=value2
```

**Supported Parameters by Component:**

*   **PubMed (`pubmed`)**:
    *   `max_results`: Maximum number of articles to fetch (default: 10, range: 1-10000)
    *   `max_age_months`: Maximum age of articles in months (default: 12, range: 1-120)
    *   `query`: Search query string (default: "machine learning")

*   **ArXiv (`arxiv`)**:
    *   Component-specific parameters will be documented as they are implemented

*   **Author Publications (`author_publications`)**:
    *   Component-specific parameters will be documented as they are implemented

*   **Article Evaluation (`article_evaluation`)**:
    *   `topic`: Topic for article evaluation (default: "automated liquid handling")
    *   `limit`: Number of articles to evaluate (default: 5)

*   **ProxyCurl Enrichment (`proxycurl_enrichment`)**:
    *   `batch_size`: Number of records to process in each batch (default: 25)
    *   `max_batches`: Maximum number of batches to process (optional, processes all if not specified)

### Examples:

```bash
# Run the complete research pipeline
python -m src.app.main run-pipeline

# Run only the PubMed scraper component
python -m src.app.main run-pipeline --component pubmed

# Run PubMed scraper with custom parameters
python -m src.app.main run-pipeline --component pubmed --param max_results=50 --param max_age_months=6

# Run PubMed scraper with a custom search query
python -m src.app.main run-pipeline --component pubmed --param query="biotechnology" --param max_results=100

# Run article evaluation with custom topic and limit
python -m src.app.main run-pipeline --component article_evaluation --param topic="machine learning" --param limit=10

# Run ProxyCurl enrichment with custom batch settings
python -m src.app.main run-pipeline --component proxycurl_enrichment --param batch_size=50 --param max_batches=5

# Run the researcher discovery pipeline component
python -m src.app.main run-pipeline --component researcher_discovery

# Start the API server in development mode
python -m src.app.main run-api --debug

# Start the API server in production mode
python -m src.app.main run-api --host 0.0.0.0 --port 8000

# Access the API endpoints
curl http://localhost:8000/health
```

The CLI will log the progress and status of each executed component to the console and potentially to a log file if configured in your `.env` file.

## Running Standalone Scripts

The `scripts/` directory is reserved for one-off maintenance, data migration, or utility scripts that are not part of the main application's import graph. These scripts are run directly.

### ROR Enrichment Script (`scripts/ror_enrichment.py`)

This script is used for batch processing of organizations, specifically for ROR enrichment and deduplication.

**Basic Usage:**

```bash
python scripts/ror_enrichment.py --mode MODE [OPTIONS]
```

**Modes:**

*   `enrich`: Attempts to find ROR matches for organizations that don't have a ROR ID and enriches them with ROR data.
*   `deduplicate`: Finds and merges duplicate organizations based on ROR IDs and AI matching.
*   `full`: Runs enrichment followed by deduplication.

**Options:**

*   `--dry-run`: (Default) Preview changes without applying them. Highly recommended to run first.
*   `--no-dry-run`: Actually apply the changes to the database. **Use with caution, especially with `deduplicate` or `full` modes.**
*   `--limit N`: Process only the first N organizations (useful for testing).
*   `--verbose`: Enable detailed logging output.
*   `--report-file PATH`: Save a detailed JSON report of the processing results to the specified file path.
*   `--log-file PATH`: Save logs to a file in addition to the console.

**Examples:**

```bash
# Preview ROR enrichment for organizations without ROR data
python scripts/ror_enrichment.py --mode enrich --dry-run

# Actually enrich the first 50 organizations
python scripts/ror_enrichment.py --mode enrich --limit 50 --no-dry-run

# Preview deduplication based on ROR and AI matching
python scripts/ror_enrichment.py --mode deduplicate --dry-run --verbose

# Run full processing (enrichment + deduplication) and save a report
# WARNING: This will modify your database. Run with --dry-run first!
python scripts/ror_enrichment.py --mode full --no-dry-run --report-file reports/ror_processing_results.json
```

The script includes a safety confirmation prompt before executing destructive operations (`deduplicate`, `full`) without `--dry-run`.

### ROR Monitoring and Maintenance Script (`scripts/ror_monitoring.py`)

This script provides various functions for monitoring the quality of ROR data and performing scheduled maintenance tasks.

**Basic Usage:**

```bash
python scripts/ror_monitoring.py --OPERATION [OPTIONS]
```

Choose one of the following operations:

*   `--report`: Generate a comprehensive ROR integration quality report.
*   `--review-needed`: List organizations that have been flagged for manual ROR review.
*   `--check-duplicates`: Analyze the database for potential duplicate organizations and report patterns.
*   `--suggest-improvements`: Suggest organizations that could benefit from ROR enrichment based on criteria like member count.
*   `--validate-merged`: Validate the data integrity of organizations that have been merged.
*   `--weekly-maintenance`: Run weekly maintenance tasks (e.g., re-check recent unmatched organizations for ROR). Supports `--dry-run`.
*   `--monthly-maintenance`: Run monthly maintenance tasks (e.g., a full deduplication sweep). Supports `--dry-run`.
*   `--quarterly-review`: Generate a comprehensive quarterly data quality review report, combining various checks.

**Options:**

*   `--output PATH`: Save the report or results to a file. The format is determined by the file extension (`.json`, `.csv`, `.txt`) or the `--format` option.
*   `--format FORMAT`: Specify the output format (`json`, `text`, `csv`). Used with `--output`.
*   `--dry-run`: (Default for maintenance operations) Preview changes without applying them.
*   `--no-dry-run`: Actually apply changes (for maintenance operations).
*   `--verbose`: Enable detailed logging output.
*   `--log-file PATH`: Save logs to a file.
*   `--quiet`: Suppress non-essential output.

**Examples:**

```bash
# Generate a ROR quality report and print to console
python scripts/ror_monitoring.py --report

# Generate a ROR quality report and save as JSON
python scripts/ror_monitoring.py --report --output reports/ror_quality.json

# List organizations needing manual review
python scripts/ror_monitoring.py --review-needed

# Check for duplicate patterns and save as text report
python scripts/ror_monitoring.py --check-duplicates --output reports/duplicate_patterns.txt --format text

# Run weekly maintenance (dry run)
python scripts/ror_monitoring.py --weekly-maintenance --dry-run

# Run monthly deduplication (actual execution)
# WARNING: This will modify your database. Run with --dry-run first!
python scripts/ror_monitoring.py --monthly-maintenance --no-dry-run
```

## Interactive Execution with Jupyter Notebook

The `run_scrapers.ipynb` Jupyter notebook provides an interactive environment to run some of the data collection components and experiment with the code.

To use the notebook:

1.  Ensure you have Jupyter Notebook installed (`pip install jupyter`).
2.  Ensure you have installed the `ipykernel` for your virtual environment (see [Installation and Setup Guide](installation_setup.md)).
3.  Launch the notebook server from the project root:
    ```bash
    jupyter notebook run_scrapers.ipynb
    ```
4.  Open the notebook in your web browser and select the `Python (.venv)` kernel (or whatever name you gave your virtual environment kernel).
5.  Run the cells to execute the code interactively.

This guide provides the necessary information to run the various components and scripts of the project. Refer to the other documentation files for details on configuration, data structure, and how to use the data.
