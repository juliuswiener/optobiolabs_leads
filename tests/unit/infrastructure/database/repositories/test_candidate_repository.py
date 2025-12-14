"""
Unit tests for CandidateRepository.
"""

import pytest
from unittest.mock import Mock, patch

from infrastructure.database.repositories.candidate_repository import (
    CandidateRepository,
)


@pytest.fixture
def mock_db():
    """Mock database connection."""
    mock_db = Mock()
    mock_collection = Mock()
    mock_db.__getitem__ = Mock(return_value=mock_collection)
    return mock_db


@pytest.fixture
def candidate_repo(mock_db):
    """Create a CandidateRepository instance."""
    with patch("infrastructure.database.mongodb_client.get_db", return_value=mock_db):
        repo = CandidateRepository()
        return repo


def test_candidate_repository_initialization(candidate_repo, mock_db):
    """Test that CandidateRepository initializes correctly."""
    assert candidate_repo.collection_name == "candidate_urls"
    # The collection should be accessed through the database
    assert candidate_repo._collection is not None


def test_candidate_repository_find_one(candidate_repo, mock_db):
    """Test find_one method."""
    mock_result = {"_id": "test_id", "url": "http://example.com", "status": "pending"}
    mock_db.__getitem__().find_one.return_value = mock_result

    result = candidate_repo.find_one({"url": "http://example.com"})

    assert result == mock_result
    mock_db.__getitem__().find_one.assert_called_once_with(
        {"url": "http://example.com"}
    )


def test_candidate_repository_find_many(candidate_repo, mock_db):
    """Test find_many method."""
    mock_results = [
        {"_id": "test_id1", "url": "http://example1.com", "status": "pending"},
        {"_id": "test_id2", "url": "http://example2.com", "status": "pending"},
    ]
    mock_db.__getitem__().find.return_value = mock_results

    result = candidate_repo.find_many({"status": "pending"}, limit=10)

    assert result == mock_results
    mock_db.__getitem__().find.assert_called_once_with({"status": "pending"})


def test_candidate_repository_save(candidate_repo, mock_db):
    """Test save method."""
    candidate_data = {
        "_id": "test_id",
        "url": "http://example.com",
        "status": "pending",
    }

    # Mock the insert result
    mock_insert_result = Mock()
    mock_insert_result.inserted_id = "new_id"
    mock_db.__getitem__().insert_one.return_value = mock_insert_result

    result = candidate_repo.save(candidate_data)

    assert result == "new_id"
    mock_db.__getitem__().insert_one.assert_called_once()


def test_candidate_repository_update(candidate_repo, mock_db):
    """Test update method."""
    mock_update_result = Mock()
    mock_update_result.modified_count = 1
    mock_db.__getitem__().update_one.return_value = mock_update_result

    result = candidate_repo.update("test_id", {"status": "processed"})

    assert result is True
    mock_db.__getitem__().update_one.assert_called_once()


def test_candidate_repository_delete(candidate_repo, mock_db):
    """Test delete method."""
    mock_delete_result = Mock()
    mock_delete_result.deleted_count = 1
    mock_db.__getitem__().delete_one.return_value = mock_delete_result

    result = candidate_repo.delete("test_id")

    assert result is True
    mock_db.__getitem__().delete_one.assert_called_once()


def test_candidate_repository_find_by_status(candidate_repo, mock_db):
    """Test find_by_status method."""
    mock_results = [
        {"_id": "test_id1", "url": "http://example1.com", "status": "pending"},
        {"_id": "test_id2", "url": "http://example2.com", "status": "pending"},
    ]
    mock_db.__getitem__().find.return_value = mock_results

    result = candidate_repo.find_by_status("pending")

    assert result == mock_results
    mock_db.__getitem__().find.assert_called_once_with({"status": "pending"})


def test_candidate_repository_find_by_url(candidate_repo, mock_db):
    """Test find_by_url method."""
    mock_result = {"_id": "test_id", "url": "http://example.com", "status": "pending"}
    mock_db.__getitem__().find_one.return_value = mock_result

    result = candidate_repo.find_by_url("http://example.com")

    assert result == mock_result
    mock_db.__getitem__().find_one.assert_called_once_with(
        {"url": "http://example.com"}
    )


def test_candidate_repository_find_pending(candidate_repo, mock_db):
    """Test find_pending method."""
    mock_results = [
        {"_id": "test_id1", "url": "http://example1.com", "status": "pending"},
        {"_id": "test_id2", "url": "http://example2.com", "status": "pending"},
    ]
    mock_db.__getitem__().find.return_value = mock_results

    result = candidate_repo.find_pending()

    assert result == mock_results
    mock_db.__getitem__().find.assert_called_once_with({"status": "pending"})


def test_candidate_repository_find_by_candidate_id(candidate_repo, mock_db):
    """Test find_by_candidate_id method."""
    mock_result = {"_id": "test_id", "url": "http://example.com", "status": "pending"}
    mock_db.__getitem__().find_one.return_value = mock_result

    result = candidate_repo.find_by_candidate_id("test_id")

    assert result == mock_result
    mock_db.__getitem__().find_one.assert_called_once_with({"_id": "test_id"})


def test_candidate_repository_update_status(candidate_repo, mock_db):
    """Test update_status method."""
    mock_update_result = Mock()
    mock_update_result.modified_count = 1
    mock_db.__getitem__().update_one.return_value = mock_update_result

    result = candidate_repo.update_status("test_id", "processed")

    assert result is True
    mock_db.__getitem__().update_one.assert_called_once_with(
        {"_id": "test_id"}, {"$set": {"status": "processed"}}
    )


def test_candidate_repository_update_status_details(candidate_repo, mock_db):
    """Test update_status_details method."""
    mock_update_result = Mock()
    mock_update_result.modified_count = 1
    mock_db.__getitem__().update_one.return_value = mock_update_result

    status_details = {"processed_at": "2023-01-01", "processed_by": "test_user"}

    result = candidate_repo.update_status_details("test_id", status_details)

    assert result is True
    mock_db.__getitem__().update_one.assert_called_once_with(
        {"_id": "test_id"}, {"$set": {"status_details": status_details}}
    )


def test_candidate_repository_update_status_with_details(candidate_repo, mock_db):
    """Test update_status_with_details method."""
    mock_update_result = Mock()
    mock_update_result.modified_count = 1
    mock_db.__getitem__().update_one.return_value = mock_update_result

    status_details = {"processed_at": "2023-01-01", "processed_by": "test_user"}

    result = candidate_repo.update_status_with_details(
        "test_id", "processed", status_details
    )

    assert result is True
    mock_db.__getitem__().update_one.assert_called_once_with(
        {"_id": "test_id"},
        {"$set": {"status": "processed", "status_details": status_details}},
    )
