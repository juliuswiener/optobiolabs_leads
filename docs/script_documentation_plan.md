# Plan to Enhance README.md with Script Documentation

This document outlines the plan to improve the `README.md` by adding comprehensive documentation for the scripts located in the `scripts/` directory.

## 1. Create a New "Scripts Directory" Section

A new top-level section titled `Scripts Directory Documentation` will be added to the `README.md`. This will centralize all information about the utility scripts, making them easy to find and understand.

## 2. Implement a Logical Categorization

The scripts will be grouped into four logical categories to provide a clear and intuitive structure for users.

### Script Categories

*   **Data Migration & Schema Management:** Scripts for evolving the database schema and migrating data.
*   **Database Diagnostics & Repair:** Scripts for identifying and fixing data or index-related issues.
*   **Data Enrichment & Processing:** Scripts that process and enhance the core data.
*   **Analysis & Monitoring:** Scripts for analyzing data quality and monitoring the system.

### Visualization

```mermaid
graph TD
    A[Scripts Directory] --> B{Data Migration & Schema Management};
    A --> C{Database Diagnostics & Repair};
    A --> D{Data Enrichment & Processing};
    A --> E{Analysis & Monitoring};

    B --> B1[migrate_legacy_data.py];
    B --> B2[mongodb_collection_consolidation.py];
    B --> B3[migrate_affiliation_to_array.py];
    B --> B4[setup_optimized_collections.py];

    C --> C1[diagnose_duplicate_key_issue.py];
    C --> C2[fix_doi_unique_index.py];
    C --> C3[fix_duplicate_key_migration.py];
    C --> C4[verify_doi_fix.py];
    C --> C5[test_collection_consolidation.py];

    D --> D1[process_lead_affiliations.py];
    D --> D2[ror_enrichment.py];

    E --> E1[analyze_sample_affiliations.py];
    E --> E2[ror_monitoring.py];
```

## 3. Document Each Script in Detail

Under each category, a subsection will be created for every script, following a consistent format:

*   **Script Name:** The filename of the script (e.g., `analyze_sample_affiliations.py`).
*   **Purpose:** A clear, one-sentence description of the script's primary function.
*   **Usage:** Code blocks with example commands showing how to run the script, including common arguments (`--dry-run`, `--limit`, etc.).
*   **When to Use:** Practical scenarios explaining when a developer should use this script.
*   **Dependencies:** A list of any prerequisites, such as required environment variables, other scripts that must be run first, or specific data states.
