# OptoLeads - Just command runner
# Install just: https://github.com/casey/just#installation
# Install uv: https://github.com/astral-sh/uv#installation

# Default recipe (list all available commands)
default:
    @just --list

# Setup - Install dependencies and initialize environment
setup:
    @echo "📦 Installing dependencies with uv..."
    uv pip install -e ".[dev]"
    @echo "🔧 Installing pre-commit hooks..."
    uv tool install pre-commit
    pre-commit install
    @echo "✅ Setup complete!"

# Install only runtime dependencies
install:
    uv pip install -e .

# Install development dependencies
install-dev:
    uv pip install -e ".[dev]"

# Sync dependencies (faster than install)
sync:
    uv pip sync

# Run the CLI with arguments
cli *ARGS:
    uv run optoleads {{ARGS}}

# Show CLI help
help:
    uv run optoleads --help

# === Code Quality ===

# Format code with black
fmt:
    uv run black src/

# Lint with ruff (auto-fix)
lint:
    uv run ruff check --fix src/

# Check types with mypy
typecheck:
    uv run mypy src/

# Run all code quality checks
check: lint fmt typecheck
    @echo "✅ All checks passed!"

# Run pre-commit on all files
pre-commit:
    pre-commit run --all-files

# === Testing ===

# Run all tests
test:
    uv run pytest -q

# Run tests with verbose output
test-verbose:
    uv run pytest -v

# Run unit tests only
test-unit:
    uv run pytest -m unit -q

# Run integration tests only
test-integration:
    uv run pytest -m integration -q

# Run tests with coverage
test-cov:
    uv run pytest --cov=src --cov-report=html --cov-report=term

# Run specific test file
test-file FILE:
    uv run pytest -q {{FILE}}

# Watch tests (requires pytest-watch)
test-watch:
    uv run ptw -- -q

# === Database ===

# Show database statistics
db-stats:
    uv run optoleads maintenance db-stats

# Reset database (drop all collections) - DANGER: DELETES ALL DATA
db-reset:
    uv run python scripts/reset_database.py

# Reset database without confirmation - DANGER: DELETES ALL DATA IMMEDIATELY
db-reset-force:
    uv run python scripts/reset_database.py --force

# === Discovery & Enrichment ===

# Discover researchers
discover-researchers NAME AFFILIATION:
    uv run optoleads discover-researchers --name "{{NAME}}" --affiliation "{{AFFILIATION}}"

# === Lead Management ===

# Score leads for fit with target topic (NEW)
score-leads LIMIT="100" TOPIC="optogenetics":
    @echo "🎯 Scoring {{LIMIT}} leads for topic: {{TOPIC}}"
    uv run optoleads leads score-lead --limit {{LIMIT}} --topic "{{TOPIC}}"

# Score leads with verbose output
score-leads-verbose LIMIT="10" TOPIC="optogenetics":
    @echo "🎯 Scoring leads with VERBOSE output"
    uv run optoleads leads score-lead --limit {{LIMIT}} --topic "{{TOPIC}}" -v

# Score leads with custom synonyms
score-leads-synonyms TOPIC SYNONYMS LIMIT="100":
    @echo "🎯 Scoring leads for topic: {{TOPIC}} with synonyms: {{SYNONYMS}}"
    uv run optoleads leads score-lead --limit {{LIMIT}} --topic "{{TOPIC}}" --synonyms "{{SYNONYMS}}"

# Score all leads (unlimited)
score-leads-all TOPIC="optogenetics":
    @echo "🎯 Scoring ALL leads for topic: {{TOPIC}}"
    uv run optoleads leads score-lead --limit 0 --topic "{{TOPIC}}"

# Rescore existing scores
rescore-leads LIMIT="100" TOPIC="optogenetics":
    @echo "🎯 Rescoring {{LIMIT}} leads (overwrite existing)"
    uv run optoleads leads score-lead --limit {{LIMIT}} --topic "{{TOPIC}}" --overwrite

# Find LinkedIn profiles for leads (auto fallback: SearXNG → Google CSE → Tavily)
find-linkedin LIMIT="50" PROVIDER="auto":
    @echo "🔗 Finding LinkedIn profiles (limit: {{LIMIT}}, provider: {{PROVIDER}})"
    uv run optoleads leads find-linkedin --limit {{LIMIT}} --provider {{PROVIDER}}

# Find LinkedIn with Google Custom Search
find-linkedin-google LIMIT="50":
    @echo "🔗 Finding LinkedIn profiles with Google CSE (limit: {{LIMIT}})"
    uv run optoleads leads find-linkedin --limit {{LIMIT}} --provider google

# Find LinkedIn with verbose output
find-linkedin-verbose LIMIT="10" PROVIDER="auto":
    @echo "🔗 Finding LinkedIn profiles with VERBOSE output"
    uv run optoleads leads find-linkedin --limit {{LIMIT}} --provider {{PROVIDER}} -v

# Find LinkedIn with custom query
find-linkedin-query QUERY LIMIT="100" PROVIDER="auto":
    @echo "🔗 Finding LinkedIn profiles with custom query"
    uv run optoleads leads find-linkedin --query '{{QUERY}}' --limit {{LIMIT}} --provider {{PROVIDER}}

# Find LinkedIn for leads without profiles
find-linkedin-missing LIMIT="100":
    @echo "🔗 Finding LinkedIn for leads without profiles"
    uv run optoleads leads find-linkedin --query '{"social.linkedin":{"$exists":false}}' --limit {{LIMIT}} --provider auto

# Generate LLM summaries for leads
generate-summaries LIMIT="100":
    @echo "📝 Generating summaries for {{LIMIT}} leads"
    uv run optoleads leads generate-summary --limit {{LIMIT}}

# Generate summaries with verbose output
generate-summaries-verbose LIMIT="10":
    @echo "📝 Generating summaries with VERBOSE output"
    uv run optoleads leads generate-summary --limit {{LIMIT}} -v

# Generate summaries for all leads without summaries
generate-summaries-missing:
    @echo "📝 Generating summaries for leads without summaries"
    uv run optoleads leads generate-summary --limit 0

# Regenerate all summaries (overwrite existing)
regenerate-summaries LIMIT="100":
    @echo "📝 Regenerating summaries (overwrite existing)"
    uv run optoleads leads generate-summary --limit {{LIMIT}} --overwrite

# Generate summary for specific lead
generate-summary-one LEAD_ID:
    @echo "📝 Generating summary for lead: {{LEAD_ID}}"
    uv run optoleads leads generate-summary --lead-id {{LEAD_ID}} -v

# === Main Workflows ===

# 1. FETCH PAPERS - Fetch academic papers with custom query and options
fetch QUERY MAX_RESULTS="100":
    @echo "📚 Fetching papers with query: {{QUERY}}"
    uv run optoleads fetch papers-all --query "{{QUERY}}" --max-results {{MAX_RESULTS}}

# Fetch from specific source with full control
fetch-from SOURCE QUERY MAX_RESULTS="100" *EXTRA_ARGS:
    @echo "📚 Fetching from {{SOURCE}}: {{QUERY}}"
    uv run optoleads fetch papers-{{SOURCE}} --query "{{QUERY}}" --max-results {{MAX_RESULTS}} {{EXTRA_ARGS}}

# 2. DISCOVER - Find researcher lab websites
discover LIMIT="100" WORKERS="5" PROVIDER="searxng":
    @echo "🔍 Discovering lab websites (limit: {{LIMIT}}, workers: {{WORKERS}}, provider: {{PROVIDER}})"
    uv run optoleads discover find-labs --limit {{LIMIT}} --workers {{WORKERS}} --provider {{PROVIDER}}

# Discover ALL researchers (no limit)
discover-all WORKERS="5" PROVIDER="searxng":
    @echo "🔍 Discovering lab websites for ALL researchers (workers: {{WORKERS}}, provider: {{PROVIDER}})"
    uv run optoleads discover find-labs --limit 0 --workers {{WORKERS}} --provider {{PROVIDER}}

# Discover with VERBOSE logging (shows LLM responses and detailed info)
discover-verbose LIMIT="5" WORKERS="1" PROVIDER="searxng":
    @echo "🔍 Discovering lab websites with VERBOSE logging"
    uv run optoleads discover find-labs --limit {{LIMIT}} --workers {{WORKERS}} --provider {{PROVIDER}} --verbose

# Discover with reprocessing option
discover-reprocess LIMIT="100" WORKERS="5" PROVIDER="searxng":
    @echo "🔍 Discovering lab websites with reprocessing"
    uv run optoleads discover find-labs --limit {{LIMIT}} --workers {{WORKERS}} --provider {{PROVIDER}} --reprocess

# Check discovery status
discover-status:
    uv run optoleads discover check-leads

# 3. EXTRACT - Extract personnel from lab websites
extract LIMIT="10":
    @echo "👥 Extracting personnel from {{LIMIT}} pending candidates"
    uv run optoleads extract personnel batch --limit {{LIMIT}}

# Extract with verbose output
extract-verbose LIMIT="10":
    @echo "👥 Extracting personnel with VERBOSE output ({{LIMIT}} candidates)"
    uv run optoleads extract personnel batch --limit {{LIMIT}} --verbose

# Extract from specific URL
extract-url URL NAME="":
    @echo "👥 Extracting personnel from: {{URL}}"
    uv run optoleads extract personnel one --url "{{URL}}" --name "{{NAME}}"

# Extract with job queue (for parallel processing)
extract-queue LIMIT="10":
    @echo "👥 Extracting personnel via job queue ({{LIMIT}} candidates)"
    uv run optoleads extract personnel batch --limit {{LIMIT}} --use-queue

# === Legacy Fetching Commands (for backward compatibility) ===

# Fetch papers from ArXiv
fetch-arxiv:
    uv run optoleads fetch papers-arxiv

# Fetch papers from PubMed
fetch-pubmed:
    uv run optoleads fetch papers-pubmed

# Fetch papers from Europe PMC
fetch-europepmc:
    uv run optoleads fetch papers-europepmc

# Fetch papers from all sources
fetch-all:
    uv run optoleads fetch papers-all

# === Maintenance ===

# Run ROR enrichment
ror-enrichment:
    uv run optoleads maintenance ror-enrichment

# Migrate legacy data
migrate-legacy:
    uv run optoleads maintenance migrate-legacy-data

# Normalize articles schema
normalize-articles:
    uv run optoleads maintenance normalize-articles-schema

# === Development ===

# Create a new virtual environment
venv:
    uv venv

# Update dependencies
update:
    uv pip install --upgrade -e ".[dev]"

# Clean build artifacts
clean:
    rm -rf build/
    rm -rf dist/
    rm -rf *.egg-info
    rm -rf .pytest_cache
    rm -rf .ruff_cache
    rm -rf .mypy_cache
    rm -rf htmlcov/
    find . -type d -name __pycache__ -exec rm -rf {} +
    find . -type f -name "*.pyc" -delete

# Audit dependencies for security issues
audit:
    uv pip list --format json | uv run pip-audit --stdin

# Show dependency tree
tree:
    uv run pipdeptree

# === Docker (if applicable) ===

# Build Docker image
docker-build:
    docker build -t optoleads:latest .

# Run in Docker
docker-run *ARGS:
    docker run --rm -it optoleads:latest {{ARGS}}

# === Ollama Integration ===

# Test Ollama connection
test-ollama:
    uv run optoleads maintenance openrouter-test-call

# Pull Ollama model
ollama-pull MODEL="llama3.2:3b":
    ollama pull {{MODEL}}

# === Utility ===

# Show environment info
env:
    @echo "Python version:"
    @python --version
    @echo "\nUV version:"
    @uv --version
    @echo "\nJust version:"
    @just --version
    @echo "\nMongoDB connection:"
    @echo "MONGO_URI: ${MONGO_URI:-not set}"
    @echo "MONGO_DB_NAME: ${MONGO_DB_NAME:-not set}"

# Generate requirements.txt (for compatibility)
requirements:
    uv pip compile pyproject.toml -o requirements.txt

# Start MongoDB (if using Docker)
mongo-start:
    docker run -d --name optoleads-mongo -p 27017:27017 mongo:latest

# Stop MongoDB
mongo-stop:
    docker stop optoleads-mongo || true
    docker rm optoleads-mongo || true

# View MongoDB logs
mongo-logs:
    docker logs -f optoleads-mongo
