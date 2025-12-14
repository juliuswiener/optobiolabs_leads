"""
Unit tests for LeadRepository.
"""

import pytest
from unittest.mock import Mock, patch

from infrastructure.database.repositories.lead_repository import LeadRepository


@pytest.fixture
def mock_db():
    """Mock database connection."""
    mock_db = Mock()
    mock_collection = Mock()
    mock_db.__getitem__ = Mock(return_value=mock_collection)
    return mock_db


@pytest.fixture
def lead_repo(mock_db):
    """Create a LeadRepository instance."""
    with patch("infrastructure.database.mongodb_client.get_db", return_value=mock_db):
        repo = LeadRepository()
        return repo


def test_lead_repository_initialization(lead_repo, mock_db):
    """Test that LeadRepository initializes correctly."""
    assert lead_repo.collection_name == "leads"
    # The collection should be accessed through the database
    assert lead_repo._collection is not None


def test_lead_repository_find_by_email(lead_repo, mock_db):
    """Test find_by_email method."""
    mock_result = {"_id": "test_id", "email": "test@example.com", "name": "Test User"}
    mock_db.__getitem__().find_one.return_value = mock_result

    result = lead_repo.find_by_email("test@example.com")

    assert result == mock_result
    mock_db.__getitem__().find_one.assert_called_once_with(
        {"email": "test@example.com"}
    )


def test_lead_repository_find_by_name(lead_repo, mock_db):
    """Test find_by_name method."""
    mock_results = [
        {"_id": "test_id1", "email": "test1@example.com", "name": "Test User"},
        {"_id": "test_id2", "email": "test2@example.com", "name": "Test User"},
    ]
    mock_db.__getitem__().find.return_value = mock_results

    result = lead_repo.find_by_name("Test User")

    assert result == mock_results
    mock_db.__getitem__().find.assert_called_once_with({"name": "Test User"})


def test_lead_repository_find_by_organization(lead_repo, mock_db):
    """Test find_by_organization method."""
    mock_results = [
        {"_id": "test_id1", "email": "test1@example.com", "organization": "Test Org"},
        {"_id": "test_id2", "email": "test2@example.com", "organization": "Test Org"},
    ]
    mock_db.__getitem__().find.return_value = mock_results

    result = lead_repo.find_by_organization("Test Org")

    assert result == mock_results
    mock_db.__getitem__().find.assert_called_once_with({"organization": "Test Org"})


def test_lead_repository_find_by_status(lead_repo, mock_db):
    """Test find_by_status method."""
    mock_results = [
        {"_id": "test_id1", "email": "test1@example.com", "status": "pending"},
        {"_id": "test_id2", "email": "test2@example.com", "status": "pending"},
    ]
    mock_db.__getitem__().find.return_value = mock_results

    result = lead_repo.find_by_status("pending")

    assert result == mock_results
    mock_db.__getitem__().find.assert_called_once_with({"status": "pending"})


def test_lead_repository_update_status(lead_repo, mock_db):
    """Test update_status method."""
    mock_update_result = Mock()
    mock_update_result.modified_count = 1
    mock_db.__getitem__().update_one.return_value = mock_update_result

    result = lead_repo.update_status("test_id", "processed")

    assert result is True
    mock_db.__getitem__().update_one.assert_called_once_with(
        {"_id": "test_id"}, {"$set": {"status": "processed"}}
    )


def test_lead_repository_update_organization(lead_repo, mock_db):
    """Test update_organization method."""
    mock_update_result = Mock()
    mock_update_result.modified_count = 1
    mock_db.__getitem__().update_one.return_value = mock_update_result

    result = lead_repo.update_organization("test_id", "New Org")

    assert result is True
    mock_db.__getitem__().update_one.assert_called_once_with(
        {"_id": "test_id"}, {"$set": {"organization": "New Org"}}
    )
