"""
pytest configuration and shared fixtures for the unified test suite
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

# Add project root to path - this should work for all tests
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

# Ensure we can import from src directory
src_path = os.path.join(project_root, "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)


@pytest.fixture
def temp_project_root():
    """Create a temporary project root directory with test configuration files"""
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_root = Path(temp_dir)

        # Create test .env file
        env_content = """
# Test Environment Configuration
MONGO_URI=mongodb://localhost:27017/test_optobiolabs
MONGO_DATABASE_NAME=test_optobiolabs
GOOGLE_API_KEY=test_api_key_1234567890
GEMINI_API_KEY=test_gemini_key_abcdefgh
EXA_API_KEY=test_exa_key_xyz123
PROXYCURL_API_KEY=test_proxycurl_key_456789
REQUESTS_TIMEOUT_SECONDS=30
PLAYWRIGHT_HEADLESS=true
USER_AGENT_STRING=TestAgent/1.0
RETRY_MAX_ATTEMPTS=3
PROFILE_EXTRACTION_MAX_RESULTS=50
"""
        (temp_root / ".env").write_text(env_content.strip())

        # Create test config.json with consolidated configuration
        consolidated_config = {
            "database": {
                "name": "test_optobiolabs_leads",
                "collections": {
                    "candidate_urls": "candidate_lab_urls",
                    "extracted_personnel": "leads",
                    "articles": "articles",
                    "authors": "leads",
                    "api_data": "api_data",
                    "leads": "leads",
                    "organizations": "organizations",
                    "research_articles": "articles",
                    "logs": "logs",
                },
            },
            "scrapers": {
                "shared": {
                    "user_agent": "TestBot/1.0",
                    "requests_timeout_seconds": 10,
                    "playwright_timeout_milliseconds": 20000,
                    "retry_max_attempts": 2,
                    "retry_wait_initial_seconds": 1,
                    "retry_wait_max_seconds": 5,
                    "html_tags_to_strip_entirely": ["script", "style"],
                    "playwright_error_log_dir": "test_logs",
                },
                "pubmed": {
                    "email": "test@example.com",
                    "query": '("optogenetics")',
                    "max_results": 50,
                    "max_age_months": 12,
                },
                "arxiv": {
                    "query": '("optogenetics")',
                    "max_articles": 25,
                    "sort_by": "SubmittedDate",
                    "sort_order": "DESCENDING",
                },
                "author_publications": {"max_articles_per_source": 3},
            },
            "api": {"host": "127.0.0.1", "port": 5000, "debug_mode": True},
            "llm": {
                "gemini_model_name": "gemini-1.5-flash-latest",
                "gemini_api_call_delay_seconds": 1.0,
            },
            "feature_flags": {
                "profile_discovery_enabled": True,
                "connection_detection_enabled": True,
                "organization_linking_enabled": True,
                "relationship_detection_enabled": True,
                "organization_extraction_enabled": True,
                "proxycurl_enable_person_enrichment": False,
                "proxycurl_enable_company_enrichment": False,
            },
            "services": {
                "proxycurl": {
                    "rate_limit_requests_per_minute": 100,
                    "timeout_seconds": 30,
                },
                "profile_discovery": {"min_confidence": 0.6, "max_links_per_page": 5},
                "connection_detection": {
                    "min_connection_confidence": 0.6,
                    "max_connections_per_person": 50,
                },
                "organization_linking": {
                    "min_organization_match_confidence": 0.7,
                    "max_organizations_per_person": 5,
                },
            },
            "pipeline_statuses": {
                "researcher": {
                    "pending_discovery": "pending_discovery",
                    "discovery_completed": "discovery_completed",
                    "discovery_lab_url_found": "discovery_lab_url_found",
                    "discovery_no_search_results": "discovery_no_search_results",
                    "discovery_no_lab_url_confirmed": "discovery_no_lab_url_confirmed",
                    "discovery_failed_no_name": "discovery_failed_no_name",
                    "discovery_error": "discovery_error",
                },
                "candidate": {
                    "pending_extraction": "pending_extraction",
                    "extraction_successful": "extraction_successful",
                    "extraction_llm_no_personnel": "extraction_llm_no_personnel_found",
                    "extraction_skipped_no_emails": "extraction_skipped_no_emails_on_page",
                    "extraction_failed_fetch_all": "extraction_failed_fetch_all",
                    "extraction_failed_no_html": "extraction_failed_no_html",
                    "extraction_failed_empty_markdown": "extraction_failed_empty_markdown",
                    "extraction_failed_llm": "extraction_failed_llm",
                    "extraction_failed_missing_url": "extraction_failed_missing_url",
                    "extraction_error": "extraction_error",
                    "profile_links_found": "profile_links_found",
                    "no_profile_links_found": "no_profile_links_found",
                },
            },
            "connection_types": {
                "co_author": "Co-author on research publication",
                "lab_colleague": "Found on same lab website",
                "collaboration": "Research collaboration",
            },
            "organization_types": {
                "university": "University or academic institution",
                "company": "Commercial company",
                "research_institute": "Research institute or lab",
            },
            "scoring": {
                "data_completeness_weights": {
                    "email": 30,
                    "job_title": 25,
                    "linkedin_profile": 20,
                    "phone": 15,
                    "address": 10,
                    "publications": 5,
                    "research_areas": 5,
                },
                "fit_score_questions": [
                    "Does this researcher work in computational biology?",
                    "Is this researcher affiliated with a research institution?",
                    "Does this researcher have recent publications?",
                    "Is this researcher's research relevant to commercial applications?",
                ],
            },
        }
        (temp_root / "config.json").write_text(
            json.dumps(consolidated_config, indent=2)
        )

        # Create scripts directory
        scripts_dir = temp_root / "scripts"
        scripts_dir.mkdir()
        (scripts_dir / "test_script.py").write_text('print("Test script executed")')

        yield str(temp_root)


@pytest.fixture
def mock_mongo_collections():
    """Mock MongoDB collections for testing"""
    # Mock collection with test documents
    mock_leads_collection = Mock()
    mock_leads_collection.count_documents.return_value = 5
    mock_leads_collection.find_one.return_value = {
        "_id": "test_id_1",
        "name": "Dr. Test Researcher",
        "email": "test@example.com",
        "organization_name": "Test University",
    }
    mock_leads_collection.find.return_value = [
        {
            "_id": "test_id_1",
            "name": "Dr. Test Researcher",
            "email": "test@example.com",
            "organization_name": "Test University",
        },
        {
            "_id": "test_id_2",
            "name": "Dr. Jane Smith",
            "email": "jane@research.org",
            "organization_name": "Research Institute",
        },
    ]
    mock_leads_collection.distinct.return_value = ["University", "Institute"]

    mock_organizations_collection = Mock()
    mock_organizations_collection.count_documents.return_value = 3
    mock_organizations_collection.find_one.return_value = {
        "_id": "org_id_1",
        "name": "Test University",
        "organization_type": "University",
    }
    mock_organizations_collection.find.return_value = [
        {
            "_id": "org_id_1",
            "name": "Test University",
            "organization_type": "University",
        }
    ]
    mock_organizations_collection.distinct.return_value = [
        "University",
        "Institute",
        "Company",
    ]

    mock_articles_collection = Mock()
    mock_articles_collection.count_documents.return_value = 10
    mock_articles_collection.find_one.return_value = {
        "_id": "article_id_1",
        "title": "Test Research Article",
        "authors": ["Dr. Test Author"],
    }
    mock_articles_collection.find.return_value = [
        {
            "_id": "article_id_1",
            "title": "Test Research Article",
            "authors": ["Dr. Test Author"],
        }
    ]
    mock_articles_collection.distinct.return_value = ["Nature", "Science", "Cell"]

    return {
        "leads": mock_leads_collection,
        "organizations": mock_organizations_collection,
        "research_articles": mock_articles_collection,
    }


@pytest.fixture
def flask_app():
    """Create Flask app instance for testing"""
    # Import Flask app from the API module
    try:
        from src.app.api import app
    except ImportError:
        # Create a minimal Flask app for testing if API doesn't exist
        from flask import Flask

        app = Flask(__name__)

    app.config["TESTING"] = True
    app.config["SECRET_KEY"] = "test_secret_key"
    app.config["WTF_CSRF_ENABLED"] = False

    return app


@pytest.fixture
def flask_client(flask_app):
    """Create Flask test client"""
    return flask_app.test_client()


@pytest.fixture
def mock_subprocess():
    """Mock subprocess for script runner tests"""
    with patch("subprocess.Popen") as mock_popen:
        mock_process = Mock()
        mock_process.communicate.return_value = ("Test output", "")
        mock_process.returncode = 0
        mock_popen.return_value = mock_process
        yield mock_popen


@pytest.fixture
def sample_env_vars():
    """Sample environment variables for testing"""
    return {
        "MONGO_URI": "mongodb://localhost:27017/test_db",
        "MONGO_DATABASE_NAME": "test_db",
        "GOOGLE_API_KEY": "test_api_key_123",
        "GEMINI_API_KEY": "test_gemini_key_456",
        "REQUESTS_TIMEOUT_SECONDS": "30",
        "PLAYWRIGHT_HEADLESS": "true",
        "RETRY_MAX_ATTEMPTS": "3",
    }


@pytest.fixture
def sample_json_config():
    """Sample consolidated JSON configuration for testing"""
    return {
        "database": {
            "name": "test_optobiolabs_leads",
            "collections": {"leads": "leads", "articles": "articles"},
        },
        "scoring": {
            "data_completeness_weights": {
                "email": 30,
                "job_title": 25,
                "linkedin_profile": 15,
            },
            "fit_score_questions": [
                "Is this researcher relevant to our field?",
                "Does this researcher have recent publications?",
            ],
        },
        "scrapers": {
            "shared": {"user_agent": "TestBot/1.0", "requests_timeout_seconds": 10},
            "pubmed": {"max_results": 50, "email": "test@example.com"},
            "arxiv": {"max_articles": 25},
        },
    }
