"""
Integration tests for PersonnelRepository with RepositoryManager.
"""

from unittest.mock import Mock, patch
from infrastructure.database.repository_manager import RepositoryManager
from infrastructure.database.repositories.personnel_repository import (
    PersonnelRepository,
)


def test_repository_manager_personnel_repository():
    """Test that RepositoryManager can provide PersonnelRepository instance."""
    # Create repository manager
    repo_manager = RepositoryManager()

    # Get personnel repository
    personnel_repo = repo_manager.get_personnel_repository()

    # Verify it's the right type
    assert isinstance(personnel_repo, PersonnelRepository)
    assert personnel_repo.collection_name == "personnel"


def test_personnel_repository_methods_exist():
    """Test that all expected methods exist on PersonnelRepository."""
    repo_manager = RepositoryManager()
    personnel_repo = repo_manager.get_personnel_repository()

    # Check that all expected methods exist
    assert hasattr(personnel_repo, "find_by_name")
    assert hasattr(personnel_repo, "find_by_email")
    assert hasattr(personnel_repo, "find_by_institution")
    assert hasattr(personnel_repo, "find_by_research_field")
    assert hasattr(personnel_repo, "update_role")
    assert hasattr(personnel_repo, "add_research_field")
    assert hasattr(personnel_repo, "save")  # Inherited from MongoRepository
    assert hasattr(personnel_repo, "find_one")  # Inherited from MongoRepository
    assert hasattr(personnel_repo, "find_many")  # Inherited from MongoRepository
    assert hasattr(personnel_repo, "update")  # Inherited from MongoRepository
    assert hasattr(personnel_repo, "delete")  # Inherited from MongoRepository


def test_personnel_repository_instantiation():
    """Test that PersonnelRepository can be instantiated correctly."""
    with patch("infrastructure.database.mongodb_client.get_db") as mock_get_db:
        mock_db = Mock()
        mock_collection = Mock()
        mock_get_db.return_value = mock_db
        mock_db.__getitem__ = Mock(return_value=mock_collection)

        repo = PersonnelRepository()

        # Verify initialization
        assert repo.collection_name == "personnel"
        assert repo._collection == mock_collection
