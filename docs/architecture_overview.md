# Architecture Overview

This document provides a high-level overview of the Optobiolabs Leads system's architecture, describing its main components and data flow. The system is designed with a modular and unified structure, consolidating various functionalities under a single entry point.

## High-Level System Diagram

The following diagram illustrates the main components and their interactions within the unified architecture:

```mermaid
graph TD
    subgraph "Configuration"
        ENV[.env Environment Variables]
        CONFIG_MANAGER[src/shared/config.py - Unified Config]
    end

    subgraph "Shared Infrastructure (src/shared/)"
        MONGO[mongo_handler.py - MongoDB Access]
        LLM[llm_service.py - AI Interaction]
        LOG[logging_setup.py - Centralized Logging]
        MODELS[pydantic_models.py - Data Models]
    end

    subgraph "Data Sources"
        PUBMED_API[PubMed API]
        ARXIV_API[Arxiv API]
        WEB_CONTENT[Web Content]
        RESEARCHER_INPUT[Researcher Input Data]
    end

    subgraph "External APIs"
        GOOGLE_API[Google Custom Search API]
        GEMINI_API[Google Gemini AI API]
        ROR_API[ROR API]
        PROXYCURL_API[ProxyCurl API]
    end

    subgraph "Core Application (src/app/)"
        CLI[__main__.py - Unified CLI]
        API[api.py - Flask API]
        BLUEPRINTS[blueprints/ - Modular Routes]
    end

    subgraph "Data Processing & Services (src/)"
        subgraph "Pipelines (src/pipelines/)"
            DISCOVERY[Researcher Discovery Pipeline]
            EXTRACTION[Researcher Extraction Pipeline]
        end

        subgraph "Scrapers (src/scrapers/)"
            PUBMED_SCRAPER[PubMed Scraper]
            ARXIV_SCRAPER[Arxiv Scraper]
            AUTHOR_SCRAPER[Author Publications Scraper]
        end

        subgraph "Services (src/services/)"
            ARTICLE_EVAL[Article Evaluation Service]
            SCORING[Scoring Services]
            ORG_LINKING[Organization Linking Service]
            CONN_DETECT[Connection Detection Service]
            PROXYCURL_ENRICH[ProxyCurl Enrichment Service]
            ROR_CLIENT[ROR Client]
        end

        subgraph "Utilities (src/utils/)"
            WEB_UTILS[Web Utilities]
            EMAIL_EXTRACT[Author Email Extraction]
        end
    end

    subgraph "Data Storage"
        MONGODB[(MongoDB Database)]
        subgraph "Collections"
            LEADS[leads]
            ORGANIZATIONS[organizations]
            RESEARCH_ARTICLES[research_articles]
            API_DATA[api_data]
        end
    end

    subgraph "Standalone Scripts (scripts/)"
        ROR_ENRICH_SCRIPT[ror_enrichment.py]
        ROR_MONITOR_SCRIPT[ror_monitoring.py]
        OTHER_SCRIPTS[...]
    end

    %% Configuration Flow
    ENV --> CONFIG_MANAGER
    CONFIG_MANAGER --> MONGO
    CONFIG_MANAGER --> LLM
    CONFIG_MANAGER --> LOG
    CONFIG_MANAGER --> API
    CONFIG_MANAGER --> CLI
    CONFIG_MANAGER --> DISCOVERY
    CONFIG_MANAGER --> EXTRACTION
    CONFIG_MANAGER --> PUBMED_SCRAPER
    CONFIG_MANAGER --> ARXIV_SCRAPER
    CONFIG_MANAGER --> AUTHOR_SCRAPER
    CONFIG_MANAGER --> ARTICLE_EVAL
    CONFIG_MANAGER --> SCORING
    CONFIG_MANAGER --> ORG_LINKING
    CONFIG_MANAGER --> CONN_DETECT
    CONFIG_MANAGER --> PROXYCURL_ENRICH
    CONFIG_MANAGER --> ROR_CLIENT
    CONFIG_MANAGER --> EMAIL_EXTRACT
    CONFIG_MANAGER --> WEB_UTILS
    CONFIG_MANAGER --> ROR_ENRICH_SCRIPT
    CONFIG_MANAGER --> ROR_MONITOR_SCRIPT

    %% Shared Infrastructure Usage
    MONGO --> MONGODB
    LLM --> GEMINI_API

    %% Data Flow and Component Interactions
    PUBMED_API --> PUBMED_SCRAPER
    ARXIV_API --> ARXIV_SCRAPER
    PUBMED_SCRAPER --> MONGO
    ARXIV_SCRAPER --> MONGO
    AUTHOR_SCRAPER --> MONGO

    MONGODB --> EMAIL_EXTRACT
    EMAIL_EXTRACT --> MONGO

    RESEARCHER_INPUT --> DISCOVERY
    DISCOVERY --> GOOGLE_API
    DISCOVERY --> LLM
    DISCOVERY --> MONGO

    MONGODB --> EXTRACTION
    WEB_CONTENT --> EXTRACTION
    EXTRACTION --> LLM
    EXTRACTION --> WEB_UTILS
    EXTRACTION --> MONGO

    MONGODB --> ARTICLE_EVAL
    ARTICLE_EVAL --> LLM
    ARTICLE_EVAL --> MONGO

    MONGODB --> SCORING
    SCORING --> LLM
    SCORING --> MONGO

    MONGODB --> ORG_LINKING
    ORG_LINKING --> LLM
    ORG_LINKING --> ROR_CLIENT
    ORG_LINKING --> MONGO

    MONGODB --> CONN_DETECT
    CONN_DETECT --> MONGO

    MONGODB --> PROXYCURL_ENRICH
    PROXYCURL_ENRICH --> PROXYCURL_API
    PROXYCURL_ENRICH --> MONGO

    ROR_API --> ROR_CLIENT
    WEB_CONTENT --> WEB_UTILS

    %% Data Storage Relationships
    LEADS --> ORGANIZATIONS : linked via organization_links
    LEADS --> LEADS : linked via connections
    RESEARCH_ARTICLES --> LEADS : linked via authors (indirectly)
    API_DATA --> MONGODB : logs

    %% Entry Points
    CLI --> API
    CLI --> DISCOVERY
    CLI --> EXTRACTION
    CLI --> PUBMED_SCRAPER
    CLI --> ARXIV_SCRAPER
    CLI --> AUTHOR_SCRAPER
    CLI --> EMAIL_EXTRACT
    CLI --> ARTICLE_EVAL
    CLI --> PROXYCURL_ENRICH
    CLI --> MONGO : (Data Migration)

    API --> BLUEPRINTS

    BLUEPRINTS --> MONGO
    BLUEPRINTS --> LLM

    ROR_ENRICH_SCRIPT --> ORG_LINKING
    ROR_ENRICH_SCRIPT --> ROR_CLIENT
    ROR_ENRICH_SCRIPT --> MONGO

    ROR_MONITOR_SCRIPT --> ORG_LINKING
    ROR_MONITOR_SCRIPT --> ROR_CLIENT
    ROR_MONITOR_SCRIPT --> MONGO
```

## Component Descriptions

*   **Configuration**: The `src/shared/config.py` module now centralizes configuration loading from environment variables, simplifying management.
*   **Shared Infrastructure**: Provides common services used across the project, including robust database handling, AI model interaction, centralized logging, and Pydantic-based data models for validation.
*   **Data Sources**: Represents external sources from which raw data is collected (APIs, web content, initial input).
*   **External APIs**: Third-party services integrated for data collection, AI processing, and enrichment.
*   **Core Application (`src/app/`)**: This consolidated directory houses the main application entry points:
    *   **Unified CLI (`src/app/__main__.py`)**: The primary interface for all system operations, including running pipelines and managing the API.
    *   **API (`src/app/api.py`)**: The Flask application providing programmatic access to system functionalities.
    *   **Blueprints (`src/app/blueprints/`)**: Modular organization for API routes, enhancing maintainability.
*   **Data Processing & Services (`src/`)**:
    *   **Pipelines (`src/pipelines/`)**: Orchestrates multi-stage data processing workflows, such as researcher discovery and data extraction.
    *   **Scrapers (`src/scrapers/`)**: Modules for collecting raw data from various sources (e.g., ArXiv, PubMed, author publications).
    *   **Services (`src/services/`)**: Encapsulates core business logic and integrations with external APIs (e.g., Article Evaluation, Organization Linking, ProxyCurl Enrichment, ROR Client, Scoring).
    *   **Utilities (`src/utils/`)**: Contains general helper functions for tasks like web scraping and email extraction.
*   **Data Storage**: The MongoDB database where all collected, processed, and enriched data is stored in various collections (Leads, Organizations, Research Articles, API Data).
*   **Standalone Scripts (`scripts/`)**: This directory is now strictly reserved for one-off maintenance, data migration, or utility scripts that are not part of the main application's import graph (e.g., ROR enrichment, MongoDB collection consolidation).

## Data Flow

Data flows through the system in a streamlined manner, orchestrated by the unified CLI:

1.  **Data Ingestion**: Scrapers collect raw publication data from sources like PubMed and Arxiv APIs, storing it in the `research_articles` collection. Initial researcher input can also be processed.
2.  **Pipeline Processing**: The Researcher Discovery and Extraction pipelines leverage external APIs (Google Custom Search) and AI services (Google Gemini) to find and extract personnel and organizational data from web content, populating the `leads` and `organizations` collections.
3.  **Data Enrichment**: Services like ProxyCurl Enrichment and Organization Linking (via ROR Client) enhance existing `leads` and `organizations` data by fetching additional information from external APIs.
4.  **Data Analysis & Scoring**: Services such as Article Evaluation and Scoring process the collected data, using AI to generate relevance and completeness scores, which are then updated in the `research_articles` and `leads` collections. Connection Detection analyzes relationships between leads.
5.  **Maintenance & Utilities**: Standalone scripts in `scripts/` perform specific maintenance tasks, such as ROR data enrichment and monitoring, directly interacting with the database and services.

All core components and services utilize the **Shared Infrastructure** for consistent database access, logging, and AI interactions, with behavior controlled by the centralized configuration system.

This overview provides a foundational understanding of the system's architecture. For detailed information on data structures, refer to the [Data Model](data_model.md).
