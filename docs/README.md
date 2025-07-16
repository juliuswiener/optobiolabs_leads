# Scientific Publication Scrapers and Research Pipeline

This project provides a suite of Python tools for collecting scientific publication data, extracting researcher information, and building a research intelligence database. It combines legacy scraping capabilities with new AI-powered pipelines and services for enhanced data discovery, enrichment, and analysis.

The system is designed to support lead generation and research analysis by integrating data from various sources (PubMed, Arxiv, web scraping) and enriching it with information from external APIs like ROR and ProxyCurl.

## Key Features

*   **Scientific Publication Collection:** Scrapers for PubMed and Arxiv, plus author-specific publication discovery.
*   **Researcher Data Extraction Pipeline:** Multi-stage pipeline for discovering lab websites, extracting personnel data, and identifying contact information using AI.
*   **Article Evaluation Service:** Automated relevance scoring of scientific articles using AI.
*   **Data Enrichment:** Integration with ProxyCurl for enriching person and organization profiles with LinkedIn data.
*   **Organization Management:** Linking researchers to organizations, deduplication, and integration with the Research Organization Registry (ROR).
*   **Connection Detection:** Identifying relationships between researchers (e.g., co-authors, lab colleagues, AI-detected).
*   **Comprehensive Data Model:** Structured storage of publications, researchers (leads), organizations, and their relationships in MongoDB.
*   **Flexible Configuration:** Primarily uses environment variables for easy setup.
*   **Unified Runner:** A single script to execute various components of the system.

## Quick Start

Follow these steps to get the project up and running quickly. For detailed instructions, refer to the [Installation and Setup Guide](installation_setup.md).

### 1. Prerequisites

*   Python 3.8+
*   MongoDB 4.0+
*   Git
*   Jupyter Notebook (Optional, for interactive use)

### 2. Clone the Repository

```bash
git clone <repository_url>
cd optobiolabs_leads
```

### 3. Set up Environment

It's highly recommended to use a virtual environment.

```bash
# Create virtual environment
python -m venv .venv

# Activate virtual environment
# On macOS and Linux:
source .venv/bin/activate
# On Windows:
# .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 4. Configuration

Copy the example environment file and update it with your settings, especially MongoDB connection details and API keys (Google API Key, Google CSE ID, ProxyCurl API Key, etc.).

```bash
cp .env.example .env
# Edit .env with your credentials and settings
```

Refer to the [Configuration Guide](configuration_guide.md) for a full list of environment variables.

### 5. Run Components

Use the unified runner script to execute different parts of the pipeline.

```bash
# Run all components (legacy scrapers, researcher pipelines, article evaluation)
python -m src.app.main run-pipeline --component all

# Run only the researcher discovery pipeline
python -m src.app.main run-pipeline --component researcher_discovery

# Run ProxyCurl enrichment
python -m src.app.main run-pipeline --component proxycurl_enrichment

# Start API server
python -m src.app.main run-api

# Run ROR enrichment script (dry run by default)
python scripts/ror_enrichment.py --mode enrich --dry-run

# Run ROR monitoring script (generate quality report)
python scripts/ror_monitoring.py --report
```

For more details on running specific components and scripts, see [Running Components and Scripts](running_components.md).

### 6. Explore Data

The collected and enriched data is stored in MongoDB. Refer to the [Data Model](data_model.md) documentation to understand the database schema and collection structures.

You can use a MongoDB client (like MongoDB Compass or the `mongo` shell) to connect to your database and explore the data.

## Documentation Index

*   [Installation and Setup Guide](installation_setup.md)
*   [Configuration Guide](configuration_guide.md)
*   [Data Model](data_model.md)
*   [Running Components and Scripts](running_components.md)
*   [Using the Data and Services](using_data_and_services.md)
*   [Troubleshooting](troubleshooting.md)
*   [Architecture Overview](architecture_overview.md)
*   [Code Structure](code_structure.md)
