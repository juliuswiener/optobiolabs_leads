"""
Pytest configuration and fixtures for OptoLeads tests.
"""

import pytest
import os
from unittest.mock import Mock


@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    """
    Set up test environment variables.

    This runs once per test session before any tests.
    """
    # Set test database
    os.environ["MONGO_DB_NAME"] = "optoleads_test"
    os.environ["MONGO_URI"] = "mongodb://localhost:27017/"

    # Disable LLM API calls in tests (use mocks instead)
    os.environ["OPTOLEADS_TEST_MODE"] = "true"

    yield

    # Cleanup after all tests
    # Note: In a real setup, you might want to drop the test database here


@pytest.fixture
def mock_mongodb():
    """Mock MongoDB client for tests that don't need real DB."""
    mock_db = Mock()
    mock_collection = Mock()
    mock_db.__getitem__ = Mock(return_value=mock_collection)
    return mock_db


@pytest.fixture
def sample_lead():
    """Sample lead document for testing."""
    from bson import ObjectId
    return {
        "_id": ObjectId(),
        "name": "Dr. Jane Smith",
        "email": "jane.smith@example.edu",
        "affiliation": "Example University",
        "social": {
            "linkedin": "https://linkedin.com/in/janesmith",
            "twitter": "https://twitter.com/janesmith"
        },
        "publications": [
            {
                "title": "Advances in Optogenetics",
                "year": 2023,
                "doi": "10.1234/example"
            }
        ],
        "research_interests": ["optogenetics", "neuroscience", "neural circuits"],
        "lab_url": "https://example.edu/smith-lab",
        "pipeline_status": "extraction_successful"
    }


@pytest.fixture
def sample_article():
    """Sample article document for testing."""
    from bson import ObjectId
    return {
        "_id": ObjectId(),
        "title": "Novel Optogenetic Tools for Neural Circuit Analysis",
        "abstract": "This paper presents new optogenetic techniques...",
        "authors": [
            {
                "name": "Jane Smith",
                "affiliation": "Example University",
                "email": "jane.smith@example.edu"
            }
        ],
        "source": "arxiv",
        "published_date": "2023-12-01",
        "doi": "10.1234/arxiv.12345",
        "citations": 15
    }
