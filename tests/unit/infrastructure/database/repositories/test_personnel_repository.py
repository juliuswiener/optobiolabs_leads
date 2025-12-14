"""
Unit tests for PersonnelRepository.
"""

import pytest
from unittest.mock import Mock, patch

from infrastructure.database.repositories.personnel_repository import (
    PersonnelRepository,
)


@pytest.fixture
def mock_db():
    """Mock database connection."""
    mock_db = Mock()
    mock_collection = Mock()
    mock_db.__getitem__ = Mock(return_value=mock_collection)
    return mock_db


@pytest.fixture
def personnel_repo(mock_db):
    """Create a PersonnelRepository instance."""
    with patch("infrastructure.database.mongodb_client.get_db", return_value=mock_db):
        repo = PersonnelRepository()
        return repo


def test_personnel_repository_initialization(personnel_repo, mock_db):
    """Test that PersonnelRepository initializes correctly."""
    assert personnel_repo.collection_name == "personnel"
    # The collection should be accessed through the database
    assert personnel_repo._collection is not None


def test_personnel_repository_find_by_name(personnel_repo, mock_db):
    """Test find_by_name method."""
    mock_results = [
        {"_id": "test_id1", "name": "Test Person", "email": "test1@example.com"},
        {"_id": "test_id2", "name": "Test Person", "email": "test2@example.com"},
    ]
    mock_db.__getitem__().find.return_value = mock_results

    result = personnel_repo.find_by_name("Test Person")

    assert result == mock_results
    mock_db.__getitem__().find.assert_called_once_with({"name": "Test Person"})


def test_personnel_repository_find_by_email(personnel_repo, mock_db):
    """Test find_by_email method."""
    mock_result = {"_id": "test_id", "name": "Test Person", "email": "test@example.com"}
    mock_db.__getitem__().find_one.return_value = mock_result

    result = personnel_repo.find_by_email("test@example.com")

    assert result == mock_result
    mock_db.__getitem__().find_one.assert_called_once_with(
        {"email": "test@example.com"}
    )


def test_personnel_repository_find_by_institution(personnel_repo, mock_db):
    """Test find_by_institution method."""
    mock_results = [
        {"_id": "test_id1", "name": "Test Person", "institution": "Test University"},
        {"_id": "test_id2", "name": "Another Person", "institution": "Test University"},
    ]
    mock_db.__getitem__().find.return_value = mock_results

    result = personnel_repo.find_by_institution("Test University")

    assert result == mock_results
    mock_db.__getitem__().find.assert_called_once_with(
        {"institution": "Test University"}
    )


def test_personnel_repository_find_by_research_field(personnel_repo, mock_db):
    """Test find_by_research_field method."""
    mock_results = [
        {"_id": "test_id1", "name": "Test Person", "research_fields": ["AI", "ML"]},
        {"_id": "test_id2", "name": "Another Person", "research_fields": ["AI"]},
    ]
    mock_db.__getitem__().find.return_value = mock_results

    result = personnel_repo.find_by_research_field("AI")

    assert result == mock_results
    mock_db.__getitem__().find.assert_called_once_with({"research_fields": "AI"})


def test_personnel_repository_update_role(personnel_repo, mock_db):
    """Test update_role method."""
    mock_update_result = Mock()
    mock_update_result.modified_count = 1
    mock_db.__getitem__().update_one.return_value = mock_update_result

    result = personnel_repo.update_role("test_id", "Research Scientist")

    assert result is True
    mock_db.__getitem__().update_one.assert_called_once_with(
        {"_id": "test_id"}, {"$set": {"role": "Research Scientist"}}
    )


def test_personnel_repository_add_research_field(personnel_repo, mock_db):
    """Test add_research_field method."""
    mock_update_result = Mock()
    mock_update_result.modified_count = 1
    mock_db.__getitem__().update_one.return_value = mock_update_result

    result = personnel_repo.add_research_field("test_id", "Data Science")

    assert result is True
    # The base MongoRepository.update method wraps all updates in $set
    # So the actual call will be: update_one({"_id": "test_id"}, {"$set": {"$addToSet": {"research_fields": "Data Science"}}})
    mock_db.__getitem__().update_one.assert_called_once()
    call_args = mock_db.__getitem__().update_one.call_args
    assert call_args[0][0] == {"_id": "test_id"}
    # Check that the update contains the expected structure
    assert "$set" in call_args[0][1]
    assert "$addToSet" in call_args[0][1]["$set"]
    assert call_args[0][1]["$set"]["$addToSet"] == {"research_fields": "Data Science"}
