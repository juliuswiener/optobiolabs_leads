"""
Unit tests for BaseRepository and MongoRepository.
"""

import pytest
from unittest.mock import Mock, patch
from bson import ObjectId

from core.interfaces.repository import MongoRepository, BaseRepository


# Mock entity for testing
class MockEntity:
    def __init__(self, id: str = None, name: str = "test"):
        self.id = id
        self.name = name
        self._id = id


def test_base_repository_abstract():
    """Test that BaseRepository is abstract and cannot be instantiated."""
    with pytest.raises(TypeError):
        BaseRepository()


def test_mongo_repository_initialization():
    """Test MongoRepository initialization."""
    with patch("infrastructure.database.mongodb_client.get_db") as mock_get_db:
        mock_db = Mock()
        mock_get_db.return_value = mock_db
        mock_collection = Mock()
        mock_db.__getitem__ = Mock(return_value=mock_collection)

        repo = MongoRepository("test_collection")

        assert repo.collection_name == "test_collection"
        assert repo._db is mock_db
        assert repo._collection is mock_collection


def test_mongo_repository_safe_object_id():
    """Test _safe_object_id method."""
    # Valid ObjectId string
    result = MongoRepository._safe_object_id("507f1f77bcf86cd799439011")
    assert isinstance(result, ObjectId)

    # Invalid ObjectId string
    result = MongoRepository._safe_object_id("invalid_id")
    assert result is None

    # None input
    result = MongoRepository._safe_object_id(None)
    assert result is None


def test_mongo_repository_find_one():
    """Test find_one method."""
    with patch("infrastructure.database.mongodb_client.get_db") as mock_get_db:
        mock_db = Mock()
        mock_get_db.return_value = mock_db
        mock_collection = Mock()
        mock_db.__getitem__ = Mock(return_value=mock_collection)

        repo = MongoRepository("test_collection")
        mock_collection.find_one.return_value = {"_id": "test_id", "name": "test"}

        result = repo.find_one({"name": "test"})

        assert result == {"_id": "test_id", "name": "test"}
        mock_collection.find_one.assert_called_once_with({"name": "test"})


def test_mongo_repository_find_many():
    """Test find_many method."""
    with patch("infrastructure.database.mongodb_client.get_db") as mock_get_db:
        mock_db = Mock()
        mock_get_db.return_value = mock_db
        mock_collection = Mock()
        mock_db.__getitem__ = Mock(return_value=mock_collection)

        repo = MongoRepository("test_collection")
        mock_collection.find.return_value = [{"_id": "test_id", "name": "test"}]

        result = repo.find_many({"name": "test"}, limit=10)

        assert result == [{"_id": "test_id", "name": "test"}]
        mock_collection.find.assert_called_once_with({"name": "test"})


def test_mongo_repository_save_new():
    """Test save method for new entity."""
    with patch("infrastructure.database.mongodb_client.get_db") as mock_get_db:
        mock_db = Mock()
        mock_get_db.return_value = mock_db
        mock_collection = Mock()
        mock_db.__getitem__ = Mock(return_value=mock_collection)

        repo = MongoRepository("test_collection")
        mock_insert_result = Mock()
        mock_insert_result.inserted_id = "new_id"
        mock_collection.insert_one.return_value = mock_insert_result

        entity = MockEntity(name="test")
        result = repo.save(entity)

        assert result == "new_id"
        mock_collection.insert_one.assert_called_once()


def test_mongo_repository_save_existing():
    """Test save method for existing entity."""
    with patch("infrastructure.database.mongodb_client.get_db") as mock_get_db:
        mock_db = Mock()
        mock_get_db.return_value = mock_db
        mock_collection = Mock()
        mock_db.__getitem__ = Mock(return_value=mock_collection)

        repo = MongoRepository("test_collection")
        mock_replace_result = Mock()
        mock_replace_result.upserted_id = "upserted_id"
        mock_collection.replace_one.return_value = mock_replace_result

        entity = MockEntity(id="existing_id", name="test")
        result = repo.save(entity)

        assert result == "upserted_id"
        mock_collection.replace_one.assert_called_once()


def test_mongo_repository_update():
    """Test update method."""
    with patch("infrastructure.database.mongodb_client.get_db") as mock_get_db:
        mock_db = Mock()
        mock_get_db.return_value = mock_db
        mock_collection = Mock()
        mock_db.__getitem__ = Mock(return_value=mock_collection)

        repo = MongoRepository("test_collection")
        mock_update_result = Mock()
        mock_update_result.modified_count = 1
        mock_collection.update_one.return_value = mock_update_result

        result = repo.update("test_id", {"name": "updated"})

        assert result is True
        mock_collection.update_one.assert_called_once()


def test_mongo_repository_delete():
    """Test delete method."""
    with patch("infrastructure.database.mongodb_client.get_db") as mock_get_db:
        mock_db = Mock()
        mock_get_db.return_value = mock_db
        mock_collection = Mock()
        mock_db.__getitem__ = Mock(return_value=mock_collection)

        repo = MongoRepository("test_collection")
        mock_delete_result = Mock()
        mock_delete_result.deleted_count = 1
        mock_collection.delete_one.return_value = mock_delete_result

        result = repo.delete("test_id")

        assert result is True
        mock_collection.delete_one.assert_called_once()
