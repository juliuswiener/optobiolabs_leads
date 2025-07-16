# Code Structure

This document provides a high-level overview of the Optobiolabs Leads project's directory structure and the purpose of its main directories and files. Understanding this consolidated structure is crucial for navigating the codebase, locating specific functionalities, and contributing to the project.

## Directory Structure

The project's structure has been streamlined to centralize application logic within `src/app/` and clearly separate core components from standalone scripts.

```
optobiolabs_leads/
├── src/                                  # Main application source code
│   ├── app/                              # Unified application entry points (CLI, API)
│   │   ├── __main__.py                   # Main CLI entrypoint
│   │   ├── api.py                        # Flask API application
│   │   └── blueprints/                   # Modular Flask blueprints for routes
│   ├── pipelines/                        # Multi-stage data processing pipelines
│   │   └── researcher_data_extraction/   # Pipeline for researcher discovery and extraction
│   ├── scrapers/                         # Data collection modules (PubMed, Arxiv, etc.)
│   ├── services/                         # Core business logic and external integrations
│   │   ├── article_evaluation/           # Article relevance scoring service
│   │   └── scoring/                      # Data completeness and fit scoring services
│   ├── shared/                           # Shared infrastructure, configurations, and data models
│   └── utils/                            # General utility functions (web scraping, email extraction)
├── scripts/                              # Standalone utility and maintenance scripts (one-off tasks)
├── docs/                                 # Project documentation
├── logs/                                 # Application logs
├── tests/                                # Comprehensive test suite
├── .env.example                          # Template for environment variables
├── requirements.txt                      # Production Python dependencies
├── requirements-dev.txt                  # Development, testing, and linting dependencies
└── pyproject.toml                        # Project configuration (e.g., Black, pytest)
```

## Top-Level Files and Directories

*   [`src/`](src/): This is the core directory containing all main application source code. It is organized into subdirectories for different functional areas.
*   [`scripts/`](scripts/): This directory is now strictly reserved for standalone Python scripts used for one-off maintenance, data migration, or utility tasks that are not part of the main application's import graph. These are run directly from the command line.
*   [`docs/`](docs/): Contains all project documentation, including architecture overviews, code structure explanations, and guides for running components.
*   [`logs/`](logs/): Stores application logs generated during development and production.
*   [`tests/`](tests/): Houses the comprehensive test suite, mirroring the `src/` directory structure for clear organization.
*   [`.env.example`](.env.example): A template file for setting environment variables, which are the primary method for configuring the project. Copy this to `.env` and fill in your specific settings.
*   [`requirements.txt`](requirements.txt): Lists all Python packages required for the project's production environment.
*   [`requirements-dev.txt`](requirements-dev.txt): Lists additional Python packages required for development, testing, and linting.
*   [`pyproject.toml`](pyproject.toml): Contains project-wide configuration, including settings for code formatters (Black), linters, and the pytest test runner.

## The `src/` Directory

The `src/` directory is the heart of the application, organized into several key subdirectories:

*   [`src/app/`](src/app/): This is the consolidated directory for all application-level logic and entry points:
    *   [`src/app/__main__.py`](src/app/__main__.py): The **unified command-line interface (CLI) entry point** for all application operations. This is the primary way to run pipelines or launch the API.
    *   [`src/app/api.py`](src/app/api.py): Contains the Flask application logic for the system's programmatic API.
    *   [`src/app/blueprints/`](src/app/blueprints/): Organizes Flask routes and related logic into modular blueprints for better maintainability.
*   [`src/pipelines/`](src/pipelines/): Contains the code for multi-stage data processing pipelines. The `researcher_data_extraction/` subdirectory holds the scripts for the discovery and extraction pipelines.
*   [`src/scrapers/`](src/scrapers/): Contains the modules for data collection from various sources (e.g., Arxiv, PubMed, Author Publications).
*   [`src/services/`](src/services/): Houses modules that provide specific services and functionalities, such as interacting with external APIs (ProxyCurl, ROR), performing AI-based tasks (article evaluation, scoring), and managing data relationships (organization linking, connection detection).
*   [`src/shared/`](src/shared/): Contains modules that provide shared infrastructure and helper functions used across the project. Key files here include `config.py` (centralized configuration loading), `mongo_handler.py` (MongoDB interactions), `llm_service.py` (AI service interaction), and `pydantic_models.py` (data validation models).
*   [`src/utils/`](src/utils/): Contains general utility functions that are used by various parts of the project, such as web scraping helpers and email extraction logic.

This consolidated and modular structure enhances code organization, simplifies navigation, and promotes maintainability, making it easier to develop and manage the Optobiolabs Leads system.
