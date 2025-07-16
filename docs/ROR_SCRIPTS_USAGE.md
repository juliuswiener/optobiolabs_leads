# ROR Scripts Usage and Functionality Guide

This document provides a comprehensive overview of the ROR (Research Organization Registry) integration scripts. It details their functionality, dependencies, and provides instructions for usage.

## 1. Overview

The ROR integration is designed to enrich and maintain organizational data within the platform by linking it to the official ROR registry. This process involves three key components:

*   **A robust ROR API client** for communicating with the ROR service.
*   **A batch enrichment and deduplication script** to process existing organization data.
*   **A monitoring and maintenance script** to ensure ongoing data quality.

These components work together to improve the accuracy and completeness of organization information, which is crucial for linking researchers and their publications to the correct institutions.

## 2. Core Components

The ROR integration is composed of three primary Python files:

### 2.1. `src/services/ror_client.py`

*   **Purpose**: Provides a dedicated client for all interactions with the public ROR API.
*   **Key Features**:
    *   Handles HTTP requests, including rate limiting and retries with exponential backoff.
    *   Standardizes API responses into a clean, predictable format.
    *   Offers methods to search for organizations by name (`search_organization_by_affiliation`) and retrieve them by a specific ROR ID (`get_organization_by_id`).
*   **Dependencies**: `requests`, `tenacity`.

### 2.2. `scripts/ror_enrichment.py`

*   **Purpose**: A command-line script for performing batch processing on the organization database.
*   **Key Features**:
    *   **Enrichment Mode**: Finds organizations in the local database that are missing a ROR ID and attempts to find a match using the `ror_client`.
    *   **Deduplication Mode**: Identifies and merges duplicate organization records based on their ROR IDs.
    *   **Full Mode**: Runs the enrichment and deduplication processes sequentially.
    *   **Safety**: Includes a `--dry-run` mode (default) to preview changes before they are made and requires explicit confirmation for destructive operations.
*   **Dependencies**: `src/services/ror_client.py`, `src/services/organization_linking.py`, `src/shared/mongo_handler.py`.

### 2.3. `scripts/ror_monitoring.py`

*   **Purpose**: A command-line script for ongoing monitoring and maintenance of ROR data quality.
*   **Key Features**:
    *   **Reporting**: Generates comprehensive reports on ROR match rates, data quality, and duplicate patterns.
    *   **Maintenance**: Provides automated weekly and monthly tasks to find new ROR matches and perform deduplication sweeps.
    *   **Alerting**: Includes configurable thresholds to raise alerts for issues like low match rates or a high number of records needing review.
*   **Dependencies**: `src/services/ror_client.py`, `src/services/organization_linking.py`, `src/shared/mongo_handler.py`.
## 3. Functionality and Usage

This section provides detailed instructions on how to use each of the ROR scripts.

### 3.1. Using the ROR Enrichment Script (`scripts/ror_enrichment.py`)

This script is used for one-time batch processing of existing data.

#### Common Use Cases:
*   Backfilling ROR data for organizations that were added before the ROR integration was active.
*   Cleaning up duplicate organization entries after a data import.

#### Modes of Operation:

*   `--mode=enrich`: Enriches organizations that are missing a ROR ID.
*   `--mode=deduplicate`: Merges duplicate organizations based on matching ROR IDs.
*   `--mode=full`: Runs enrichment first, then deduplication.

#### Important Flags:

*   `--dry-run`: (Default) Previews the changes without writing to the database. **It is strongly recommended to always run with this flag first.**
*   `--no-dry-run`: Applies the changes to the database. Requires confirmation for destructive operations.
*   `--limit=<N>`: Restricts processing to the first `N` organizations, useful for testing.
*   `--report-file=<path>`: Saves a detailed JSON report of the operation.

#### Examples:

**1. Preview ROR enrichment for 10 organizations:**
```bash
python scripts/ror_enrichment.py --mode=enrich --dry-run --limit=10
```

**2. Run deduplication and apply changes to the database:**
```bash
python scripts/ror_enrichment.py --mode=deduplicate --no-dry-run
```

**3. Perform a full run and save a report:**
```bash
python scripts/ror_enrichment.py --mode=full --no-dry-run --report-file=reports/ror_full_run.json
```

### 3.2. Using the ROR Monitoring Script (`scripts/ror_monitoring.py`)

This script is designed for regular, automated execution to maintain data quality over time.

#### Common Use Cases:
*   Generating a weekly report on the overall ROR match rate.
*   Identifying newly created organizations that need ROR enrichment.
*   Running a monthly cleanup to merge any new duplicates.

#### Modes of Operation:

*   `--report`: Generates a comprehensive JSON report of the current data quality state.
*   `--review-needed`: Lists all organizations that have been flagged for manual review.
*   `--check-duplicates`: Identifies potential duplicate organizations without merging them.
*   `--weekly-maintenance`: Checks for new ROR matches for recently added organizations.
*   `--monthly-maintenance`: Performs a full deduplication sweep.
*   `--quarterly-review`: Generates a comprehensive quality assessment with trends and action items.

#### Examples:

**1. Generate a data quality report in text format:**
```bash
python scripts/ror_monitoring.py --report --output=reports/quality_report.txt
```

**2. Get a list of organizations that need manual review:**
```bash
python scripts/ror_monitoring.py --review-needed
```

**3. Run the weekly maintenance task and apply changes:**
```bash
python scripts/ror_monitoring.py --weekly-maintenance --no-dry-run
```
## 4. Dependencies and Data Model

### 4.1. Key Dependencies

The ROR scripts rely on several other components within the application to function correctly:

*   **`src/services/organization_linking.py`**: This service contains the core logic for linking organizations and people. The ROR scripts use this service to perform the actual enrichment and deduplication operations.
*   **`src/shared/mongo_handler.py`**: All database interactions are managed through this handler. The scripts use it to query for organizations and apply updates.
*   **`src/shared/logging_setup.py`**: This module is used to configure consistent logging across all scripts.

### 4.2. Data Model

The scripts primarily interact with the **`organizations`** collection in the database. The key fields affected by the ROR integration are:

*   `ror_id` (String): The unique 9-character ROR identifier. This is the primary field used for matching and deduplication.
*   `ror_canonical_name` (String): The official, preferred name of the organization from ROR.
*   `ror_country` (Object): Contains the country name and code from ROR.
*   `ror_types` (List of Strings): The organization types as defined by ROR (e.g., "Education", "Healthcare").
*   `needs_ror_review` (Boolean): A flag set to `True` if an organization could not be automatically matched and requires manual attention.
*   `merged_from_ids` (List of ObjectIDs): If an organization is the result of a merge, this field stores the IDs of the records that were merged into it.
