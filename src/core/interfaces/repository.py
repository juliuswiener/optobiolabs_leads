# Create the repository interface
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, TypeVar, Generic
import logging

from bson import ObjectId

logger = logging.getLogger(__name__)

T = TypeVar("T")


class Entity(ABC):
    """Base class for all domain entities"""

    @property
    @abstractmethod
    def id(self) -> Optional[str]:
        """Return the entity's unique identifier"""
        pass


class BaseRepository(ABC, Generic[T]):
    """
    Abstract base class for all repositories.

    This interface defines the standard operations that all repositories
    should implement for consistent data access patterns.
    """

    @abstractmethod
    def find_one(self, filter: Dict[str, Any]) -> Optional[T]:
        """
        Find a single entity by filter criteria.

        Args:
            filter: MongoDB filter criteria

        Returns:
            The found entity or None if not found
        """
        pass

    @abstractmethod
    def find_many(self, filter: Dict[str, Any], limit: int = 100) -> List[T]:
        """
        Find multiple entities by filter criteria.

        Args:
            filter: MongoDB filter criteria
            limit: Maximum number of results to return

        Returns:
            List of found entities
        """
        pass

    @abstractmethod
    def save(self, entity: T) -> str:
        """
        Save an entity to the database.

        Args:
            entity: Entity to save

        Returns:
            ID of the saved entity
        """
        pass

    @abstractmethod
    def update(self, id: str, updates: Dict[str, Any]) -> bool:
        """
        Update an entity by ID.

        Args:
            id: Entity ID
            updates: Dictionary of field updates

        Returns:
            True if update was successful, False otherwise
        """
        pass

    @abstractmethod
    def delete(self, id: str) -> bool:
        """
        Delete an entity by ID.

        Args:
            id: Entity ID to delete

        Returns:
            True if deletion was successful, False otherwise
        """
        pass


# Create a specific repository for MongoDB
class MongoRepository(BaseRepository[T]):
    """
    MongoDB implementation of the BaseRepository interface.

    This class provides concrete implementations for MongoDB operations
    that follow the repository pattern.
    """

    def __init__(self, collection_name: str):
        """
        Initialize the MongoDB repository.

        Args:
            collection_name: Name of the MongoDB collection to use
        """
        self.collection_name = collection_name
        # Import here to avoid circular imports at module level
        from infrastructure.database.mongodb_client import get_db

        self._db = get_db()
        self._collection = self._db[collection_name]

    @staticmethod
    def _safe_object_id(obj_id: str) -> ObjectId:
        """
        Safely convert a string ID to ObjectId.

        Args:
            obj_id: String representation of an ObjectId

        Returns:
            ObjectId instance or None if conversion fails
        """
        if obj_id is None:
            return None
        try:
            return ObjectId(obj_id)
        except Exception:
            return None

    def find_one(self, filter: Dict[str, Any]) -> Optional[T]:
        """
        Find a single entity by filter criteria.
        """
        result = self._collection.find_one(filter)
        return result

    def find_many(self, filter: Dict[str, Any], limit: int = 100) -> List[T]:
        """
        Find multiple entities by filter criteria.
        """
        result = self._collection.find(filter)
        if hasattr(result, "limit"):
            return list(result.limit(limit))
        # Allow plain lists in tests
        return list(result)[:limit]

    def save(self, entity: T) -> str:
        """
        Save an entity to the database.
        """
        # Properly serialize Pydantic models (including nested models)
        if hasattr(entity, "model_dump"):
            # Pydantic v2
            entity_dict = entity.model_dump(by_alias=False, exclude_none=False)
        elif hasattr(entity, "dict"):
            # Pydantic v1
            entity_dict = entity.dict(by_alias=False, exclude_none=False)
        elif hasattr(entity, "__dict__"):
            # Fallback for non-Pydantic models
            entity_dict = entity.__dict__
        else:
            entity_dict = dict(entity)

        # Insert or update
        if "_id" in entity_dict and entity_dict["_id"] is not None:
            result = self._collection.replace_one(
                {"_id": entity_dict["_id"]}, entity_dict, upsert=True
            )
            return str(getattr(result, "upserted_id", "") or entity_dict.get("_id"))
        else:
            result = self._collection.insert_one(entity_dict)
            return str(result.inserted_id)

    def update(self, id: str, updates: Dict[str, Any]) -> bool:
        """
        Update an entity by ID.
        """
        try:
            # Accept plain string IDs in tests
            obj_id = self._safe_object_id(id) if isinstance(id, str) else id
            if obj_id is None:
                logger.warning(f"Failed to convert ID to ObjectId: {id} (collection: {self.collection_name}), using as-is")
                obj_id = id
            result = self._collection.update_one({"_id": obj_id}, {"$set": updates})
            if result.matched_count == 0:
                logger.warning(f"Update matched 0 documents for ID: {id} (ObjectId: {obj_id}, collection: {self.collection_name})")
            return result.modified_count > 0
        except Exception as e:
            logger.error(f"Update failed for ID {id} (collection: {self.collection_name}): {e}", exc_info=True)
            return False

    def delete(self, id: str) -> bool:
        """
        Delete an entity by ID.
        """
        try:
            # Accept plain string IDs in tests
            obj_id = self._safe_object_id(id) if isinstance(id, str) else id
            if obj_id is None:
                obj_id = id
            result = self._collection.delete_one({"_id": obj_id})
            return result.deleted_count > 0
        except Exception:
            return False


# Create a transaction manager for MongoDB operations
class MongoTransactionManager:
    """
    MongoDB transaction manager for handling multi-document operations.
    """

    def __init__(self):
        """Initialize the transaction manager."""
        from infrastructure.database.mongodb_client import get_db

        self._db = get_db()

    async def execute_in_transaction(self, operations: List[Dict[str, Any]]) -> bool:
        """
        Execute a series of operations within a MongoDB transaction.

        Args:
            operations: List of operation dictionaries with keys:
                - 'collection': Collection name
                - 'operation': Operation type ('insert', 'update', 'delete')
                - 'filter': Filter for update/delete operations
                - 'data': Data for insert/update operations

        Returns:
            True if all operations succeeded, False otherwise
        """
        # For simplicity in this implementation, we'll execute operations sequentially
        # In a real implementation, this would use MongoDB transactions
        for op in operations:
            collection_name = op["collection"]
            collection = self._db[collection_name]
            operation_type = op["operation"]

            try:
                if operation_type == "insert":
                    collection.insert_one(op["data"])
                elif operation_type == "update":
                    collection.update_one(op["filter"], op["data"])
                elif operation_type == "delete":
                    collection.delete_one(op["filter"])
                else:
                    raise ValueError(f"Unknown operation type: {operation_type}")
            except Exception:
                # If any operation fails, we return False
                return False

        return True
