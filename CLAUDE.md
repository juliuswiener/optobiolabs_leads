# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

OptoLeads is a CLI-first toolkit for sourcing, analyzing, and enriching research leads in optogenetics and related fields. The system uses MongoDB for storage, integrates with multiple LLM providers (Google Gemini, OpenRouter, Ollama), and implements a service-oriented architecture with Typer-based CLI commands.

**Target Environment**: Python 3.11+, local MongoDB for development

**Entry Point**: `src/app/main.py` → `app.main:app` (configured in `pyproject.toml`)

**For detailed workflow documentation**: See [WORKFLOWS.md](WORKFLOWS.md)

## Essential Commands

**This project uses [uv](https://github.com/astral-sh/uv) for package management and [just](https://github.com/casey/just) for command running.**

### Setup & Installation
```bash
# One-time setup (installs deps and pre-commit hooks)
just setup

# Or manually
uv pip install -e ".[dev]"
uv tool install pre-commit && pre-commit install

# Verify CLI installation
just help
# or: uv run optoleads --help
```

### Code Quality
```bash
# Run all checks (lint + format + typecheck)
just check

# Individual checks
just lint        # ruff check --fix src/
just fmt         # black src/
just typecheck   # mypy src/

# Run all pre-commit hooks
just pre-commit
```

### Testing
```bash
# Run all tests
just test

# Run unit tests only
just test-unit

# Run integration tests only
just test-integration

# Run specific test file
just test-file tests/unit/services/extraction/test_data_extraction_service.py

# Run with coverage
just test-cov
```

## Architecture Overview

### Core Design Patterns

1. **Workflow-Based Architecture**
   - Complex workflows in `src/workflows/` orchestrate multi-step processes
   - Atomic operations defined in `src/operations/` for reusability
   - Workflows are simple Python functions called directly from CLI commands
   - Modular design allows easy testing and composition

2. **Strategy Pattern for Data Sources** (ADR 002)
   - All scrapers inherit from `ScraperBase` in `src/scrapers/scraper_base.py` (if exists)
   - Implementations: `ArxivScraper`, `PubMedScraper`, `EuropePMCScraper`, `AuthorPublicationsScraper`
   - Each scraper encapsulates source-specific API logic

3. **Layered Configuration** (ADR 003)
   - Config hierarchy: defaults → `config.json` → `.env` → CLI arguments
   - Config loading: `src/shared/config_manager.py` and `src/shared/config.py`
   - Environment variables: `OPTOLEADS_CONFIG_PATH`, `OPTOLEADS_ENV_PATH`, `MONGO_URI`, `MONGO_DB_NAME`
   - API keys: `GOOGLE_API_KEY`, `GOOGLE_CSE_ID`, `OPENROUTER_API_KEY`, `TAVILY_API_KEY`, `SEARXNG_BASE_URL`

### Directory Structure

```
src/
├── app/                    # CLI entry point and commands
│   ├── commands/           # Typer command groups
│   │   ├── fetch/         # Academic paper fetching commands
│   │   ├── extract/       # Data extraction commands (uses Prefect flows)
│   │   ├── leads/         # Lead management and enrichment (uses Prefect flows)
│   │   ├── enrich/        # LinkedIn enrichment commands (Package 5)
│   │   ├── score/         # Lead scoring commands (Package 5)
│   │   ├── validate/      # Configuration validation commands (Package 5)
│   │   ├── maintenance/   # Maintenance and migration commands
│   │   └── export/        # Export commands
│   └── helpers/           # CLI helpers and validation
├── workflows/                  # Multi-step workflow orchestration
│   ├── fetch_papers_flow.py      # Academic paper fetching workflows
│   ├── discovery_flow.py         # Researcher and lab discovery workflows
│   ├── extraction_flow.py        # Personnel extraction workflows
│   ├── enrichment_flow.py        # LinkedIn enrichment workflows
│   ├── scoring_flow.py           # Lead scoring workflows
│   ├── maintenance_flows.py      # Database maintenance workflows
│   └── full_pipeline_flow.py     # End-to-end pipeline orchestration
├── operations/                  # Atomic, reusable operations
│   ├── academic_scraping.py      # ArXiv, PubMed, Europe PMC scrapers
│   ├── discovery.py              # Search and URL verification operations
│   ├── extraction.py             # HTML fetching and parsing operations
│   ├── database.py               # MongoDB CRUD operations
│   ├── searxng.py                # SearXNG search integration
│   └── llm.py                    # LLM provider calls
├── db/                     # Database layer (Package 1)
│   ├── connection.py       # Sync and async MongoDB connections
│   ├── indexes.py          # Database index definitions
│   └── migrations.py       # Schema migration framework
├── models/                 # Pydantic data models (Package 1)
│   ├── lead.py             # Lead model
│   ├── article.py          # Article model
│   ├── organization.py     # Organization model
│   └── config.py           # Configuration models
├── utils/                  # Utility functions (Package 2)
│   ├── llm_client.py       # Multi-provider LLM client
│   └── llm_cost_tracker.py # Token usage and cost tracking
├── core/                   # Domain entities and interfaces
│   ├── entities/           # Lead, Article, Organization, Researcher, Personnel
│   └── interfaces/         # Repository interfaces
├── services/               # Legacy business logic (being phased out)
│   ├── analysis/           # Database analysis and visualization
│   ├── scoring/            # Lead scoring (some commands still use this)
│   ├── maintenance/        # Schema normalization
│   ├── migration/          # Data migration utilities
│   └── data_cleaning/      # Data cleaning utilities
├── infrastructure/         # External integrations
│   └── database/           # MongoDB repositories (articles, leads, organizations)
├── scrapers/               # HTTP and search scraping
│   └── searxng_client.py   # SearXNG search integration
├── shared/                 # Shared utilities
│   ├── config.py           # Configuration definitions
│   ├── config_manager.py   # Configuration manager
│   ├── mongo_handler.py    # MongoDB helper functions
│   └── exceptions.py       # Custom exceptions
├── adapters/               # External service adapters
│   └── web/                # Web client adapters
└── prompts/                # LLM prompt templates
```

**Note**: Old infrastructure removed:
- `src/infrastructure/queue/` - Replaced by workflows
- `src/infrastructure/queue_v2/` - Replaced by workflows
- `src/core/events/` - Replaced by workflow orchestration
- `src/services/discovery/linkedin_discovery_service.py` - Replaced by `workflows/enrichment_flow.py`
- `src/services/extraction/data_extraction_service.py` - Replaced by `workflows/extraction_flow.py`
- **Prefect dependency** - Removed; workflows are now plain Python functions

### CLI Architecture

**Entry Point**: `src/app/main.py` combines all command groups into the main CLI.

The CLI is organized into command groups, each registered in their respective `__init__.py` files:
- `fetch` → Academic paper fetching
- `extract` → Profile and contact extraction
- `leads` → Lead management and enrichment
- `discover` → Lab website discovery
- `evaluate` → Article and fit evaluation
- `export` → Data export
- `maintenance` → Admin and migration tasks

#### Command Group Pattern
```python
# In src/app/commands/fetch/__init__.py
fetch_command_group = typer.Typer()
fetch_command_group.add_typer(arxiv_command, name="papers-arxiv")
fetch_command_group.add_typer(pubmed_command, name="papers-pubmed")
# etc.

# In src/app/commands/maintenance/main.py
app = typer.Typer(name="maintenance", help="...")
app.command("db-stats")(db_stats)
app.command("migrate-legacy-data")(migrate_legacy_data)
```

#### Command Registration Flow
1. Individual commands live in `src/app/commands/<group>/<command>.py`
2. Each command is registered in the group's `__init__.py` or `main.py`
3. Groups are added to the main app (when `app.main` is created)
4. Some commands use nested structure (e.g., `optoleads fetch papers-all papers-all`)

### Database Layer

- **Client**: MongoDB via PyMongo (`src/infrastructure/database/mongodb_client.py`)
- **Handler**: `src/shared/mongo_handler.py` provides helper functions
- **Repositories**: Domain-specific repositories in `src/infrastructure/database/repositories/`
  - `LeadRepository`, `ArticleRepository`, `OrganizationRepository`, etc.
  - Repository pattern provides abstraction over MongoDB operations
- **Collections**: Defined in `config.json` under `database.collections`
  - `leads`: Researcher leads
  - `articles`: Research articles
  - `organizations`: Organizations and institutions
  - `candidate_urls`: Candidate lab URLs for extraction
  - `processed_urls`: Audit trail for processed URLs
  - `llm_usage`: LLM API usage tracking

### LLM Integration

The system supports multiple LLM providers configured via `config.json`:
- **Google Gemini** (default): Uses `gemini_model_name` and `GOOGLE_API_KEY`
- **OpenRouter**: Uses `openrouter_model_name` and `OPENROUTER_API_KEY`
- **Ollama** (local): Uses `ollama_host` and `ollama_model_name`

Process-specific models can be configured under `llm.process_models`:
- `article_evaluation`: For evaluating research articles
- `personnel_extraction`: For extracting personnel from web pages
- `fit_scoring`: For scoring lead fit

## Development Workflows

### Workflow Architecture

OptoLeads uses a workflow-based architecture with plain Python functions for orchestration.

**How workflows are used:**
- CLI commands import and call workflows directly: `result = enrich_missing_linkedin_workflow(limit=10)`
- Workflows run synchronously in the same process as the CLI
- Workflows orchestrate calls to operations for multi-step processes
- Operations are atomic, reusable functions that can be composed into workflows

### Adding a New Workflow

1. Create workflow in `src/workflows/<category>_flow.py`
2. Define workflow as a regular Python function:
```python
from typing import Dict, Any
from operations.database import find_leads, save_lead
from operations.search import search_linkedin

def my_new_workflow(param1: str, param2: int = 10) -> Dict[str, Any]:
    """
    Workflow description with usage example.

    Args:
        param1: Description of param1
        param2: Description of param2

    Returns:
        Dict with results

    Example:
        >>> result = my_new_workflow("test", param2=20)
        >>> print(result)
    """
    # Call operations here
    result1 = find_leads(param1)
    result2 = search_linkedin(result1, limit=param2)

    return {"status": "success", "data": result2}
```
3. Call the workflow from a CLI command in `src/app/commands/<group>/<command>.py`:
```python
from workflows.my_flow import my_new_workflow

def my_command():
    """Command that uses the workflow."""
    result = my_new_workflow(param1="example", param2=20)
    console.print(f"[green]Success![/green] {result['status']}")
```

### Adding a New Operation

1. Create operation in `src/operations/<category>.py`
2. Define operation as a regular Python function:
```python
from typing import Dict, Any

def my_operation(input_data: str) -> Dict[str, Any]:
    """
    Operation description.

    Args:
        input_data: Input parameter

    Returns:
        Dict with results
    """
    # Implement atomic operation here
    result = process(input_data)
    return {"success": True, "data": result}
```

### Adding a New CLI Command

1. Create module under `src/app/commands/<group>/<command_name>.py`
2. Implement the Typer function that calls Prefect flows:
```python
import typer
from flows.my_flow import my_new_flow

def my_command(
    name: str = typer.Option(..., help="Name parameter"),
    limit: int = typer.Option(10, help="Limit results")
):
    """Command description."""
    # Call workflow
    result = my_new_workflow(name=name, limit=limit)

    # Display results with Rich
    console.print(f"[green]Success![/green] Processed {result['count']} items")
```
3. Register in group's `__init__.py` or `main.py`:
```python
from .my_command import my_command
app.command("my-command")(my_command)
```
4. Ensure group is added to main app

### Adding a New Repository

1. Create repository in `src/infrastructure/database/repositories/<entity>_repository.py`
2. Implement common CRUD operations
3. Use the repository pattern for data access abstraction

## Key Implementation Notes

### MongoDB Connection
- Connection initialized via `src.db.connection.get_db()`
- Database name from `MONGO_DB_NAME` env var (default: "optoleads")
- Use `src/shared/mongo_handler.py` for common operations
- Test database override via `set_db_override()` for testing
- Database operations in `src/operations/database.py` for workflows

### Workflow Orchestration
- **OLD**: Event bus, queue system, and Prefect (all removed)
- **NEW**: Simple Python functions in `src/workflows/` orchestrate complex workflows
- Workflows call operations from `src/operations/` for atomic tasks
- No external dependencies or servers required

### Pre-commit Hooks
The project uses extensive pre-commit hooks:
- `black`: Code formatting
- `ruff`: Linting with auto-fix
- `isort`: Import sorting
- `flake8`: Style enforcement
- `autoflake`: Remove unused imports
- `bandit`: Security checks

## Common Commands

**Use `just` for all commands. Run `just` or `just --list` to see all available commands.**

### Discovery & Enrichment
```bash
# Discover researchers
just discover-researchers "Jane Doe" "Example University"

# Find LinkedIn profiles (customizable)
just find-linkedin '{"social.linkedin":{"$exists":false}}' 500

# Or use the CLI directly with custom args
just cli leads find-linkedin --query '...' --provider searxng --pattern auto
```

### Fetching Academic Papers
```bash
# Fetch from specific sources
just fetch-arxiv
just fetch-pubmed
just fetch-europepmc

# Fetch from all sources
just fetch-all

# Or with custom arguments
just cli fetch papers-arxiv papers-arxiv --help
```

### Maintenance
```bash
# Database operations
just db-stats

# Data enrichment
just ror-enrichment

# Data migration
just migrate-legacy
just normalize-articles
```

### Development Utilities
```bash
# Show environment info
just env

# Clean build artifacts
just clean

# Show dependency tree
just tree

# Audit dependencies for security
just audit

# Run any CLI command
just cli <command> <args>
```

## Coding Conventions

- **Style**: 4-space indent, `snake_case` functions, `PascalCase` classes
- **Type Hints**: Prefer type hints for all function signatures
- **Returns**: Services return typed `ServiceResult` objects
- **Architecture**: Keep CLI thin → orchestrate in services → shared logic in `src/shared/`
- **Testing**: Keep tests deterministic; prefer small, fast unit tests
- **Commits**: Use Conventional Commits format (e.g., `feat(leads): add LinkedIn search`)

## Troubleshooting

### Environment Check
```bash
# Verify environment setup
just env

# Check if dependencies are installed
just tree
```

### Missing app.main Module
The entry point `app.main:app` is configured but may not exist. If creating it:
1. Create `src/app/main.py`
2. Import and combine all command groups
3. Export a single `app = typer.Typer()` instance

### Configuration Not Loading
```bash
# Check environment variables
just env
```
- Verify `.env` and `config.json` exist in project root
- Or set `OPTOLEADS_CONFIG_PATH` and `OPTOLEADS_ENV_PATH` environment variables
- Check `src/shared/config_manager.py` for loading logic

### MongoDB Connection Issues
```bash
# Test database connection
just db-stats

# Start MongoDB in Docker (if not running)
just mongo-start
just mongo-logs

# Stop MongoDB
just mongo-stop
```
- Verify `MONGO_URI` is set (default: `mongodb://localhost:27017/`)
- Ensure MongoDB server is running and reachable
- Check database name with `MONGO_DB_NAME` (default: "optoleads")

### Empty Discovery Results
- Verify API keys in `.env`: `GOOGLE_API_KEY`, `GOOGLE_CSE_ID`
- Or configure `SEARXNG_BASE_URL` for local search
- Check `TAVILY_API_KEY` if using Tavily search provider

### Typer Command Not Found
- Ensure commands are registered via `Typer()` app, not module-level `@typer.command`
- Check command group registration in `__init__.py` or `main.py`
- Verify group is added to main app (when it exists)

### UV or Just Not Found
```bash
# Install uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install just (macOS)
brew install just

# Install just (Linux/Windows)
cargo install just
# Or download from: https://github.com/casey/just/releases
```
