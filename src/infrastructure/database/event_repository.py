"""
Repository for storing and retrieving events from MongoDB.

This module provides the repository pattern implementation for events,
enabling persistent storage of events for audit trails and debugging.
"""

from typing import Dict, List, Optional
from datetime import datetime

try:  # pragma: no cover - import guard for optional deps
    from bson import ObjectId  # type: ignore
except Exception:  # pragma: no cover

    class ObjectId(str):  # type: ignore
        pass


try:  # pragma: no cover
    from pymongo.collection import Collection  # type: ignore
except Exception:  # pragma: no cover - fallback stub

    class Collection:  # type: ignore
        pass


from core.events.event_bus import Event

try:  # pragma: no cover - guard
    from infrastructure.database.mongodb_client import get_db  # type: ignore

    _HAS_DB = True
except Exception:  # pragma: no cover
    get_db = None  # type: ignore
    _HAS_DB = False


class EventRepository:
    """Repository for managing event persistence."""

    def __init__(self):
        self._collection: Optional[Collection] = None
        self._memory: Dict[str, dict] = {}
        self._use_memory: bool = not _HAS_DB

    @property
    def collection(self) -> Collection:
        """Get the MongoDB collection for events."""
        if self._use_memory:
            raise RuntimeError("Memory mode active: no MongoDB collection available")
        if self._collection is None:
            db = get_db()
            self._collection = db.events
        return self._collection

    def save_event(self, event: Event) -> str:
        """
        Save an event to the database.

        Args:
            event: The event to save

        Returns:
            The ID of the saved event
        """
        # Convert event to dictionary for MongoDB storage
        event_dict = {
            "_id": event.id,
            "type": event.type.value,
            "entity_id": event.entity_id,
            "timestamp": event.timestamp,
            "payload": event.payload,
            "source_service": event.source_service,
            "correlation_id": event.correlation_id,
        }

        # Insert or update the event
        if self._use_memory:
            self._memory[event.id] = event_dict
            return event.id
        else:
            try:
                self.collection.replace_one(
                    {"_id": event.id},
                    event_dict,
                    upsert=True,
                )
                return event.id
            except Exception:
                # Fall back to in-memory store if DB is unavailable
                self._use_memory = True
                self._memory[event.id] = event_dict
                return event.id

    async def save_event_async(self, event: Event) -> str:
        """
        Save an event to the database asynchronously.

        Args:
            event: The event to save

        Returns:
            The ID of the saved event
        """
        # Convert event to dictionary for MongoDB storage
        event_dict = {
            "_id": event.id,
            "type": event.type.value,
            "entity_id": event.entity_id,
            "timestamp": event.timestamp,
            "payload": event.payload,
            "source_service": event.source_service,
            "correlation_id": event.correlation_id,
        }

        # Insert or update the event
        if self._use_memory:
            self._memory[event.id] = event_dict
            return event.id
        else:
            try:
                await self.collection.replace_one(
                    {"_id": event.id},
                    event_dict,
                    upsert=True,
                )
                return event.id
            except Exception:
                self._use_memory = True
                self._memory[event.id] = event_dict
                return event.id

    def find_events_by_type(self, event_type: str, limit: int = 100) -> List[Event]:
        """
        Find events by type.

        Args:
            event_type: The event type to filter by
            limit: Maximum number of events to return

        Returns:
            List of matching events
        """
        if self._use_memory:
            docs = [
                doc for doc in self._memory.values() if doc.get("type") == event_type
            ]
            docs.sort(key=lambda d: d.get("timestamp", datetime.min), reverse=True)
            return [self._dict_to_event(doc) for doc in docs[:limit]]
        else:
            cursor = (
                self.collection.find({"type": event_type})
                .sort("timestamp", -1)
                .limit(limit)
            )
            return [self._dict_to_event(doc) for doc in cursor]

    def find_events_by_entity(self, entity_id: str, limit: int = 100) -> List[Event]:
        """
        Find events by entity ID.

        Args:
            entity_id: The entity ID to filter by
            limit: Maximum number of events to return

        Returns:
            List of matching events
        """
        if self._use_memory:
            docs = [
                doc
                for doc in self._memory.values()
                if doc.get("entity_id") == entity_id
            ]
            docs.sort(key=lambda d: d.get("timestamp", datetime.min), reverse=True)
            return [self._dict_to_event(doc) for doc in docs[:limit]]
        else:
            cursor = (
                self.collection.find({"entity_id": entity_id})
                .sort("timestamp", -1)
                .limit(limit)
            )
            return [self._dict_to_event(doc) for doc in cursor]

    def find_events_by_correlation(
        self, correlation_id: str, limit: int = 100
    ) -> List[Event]:
        """
        Find events by correlation ID.

        Args:
            correlation_id: The correlation ID to filter by
            limit: Maximum number of events to return

        Returns:
            List of matching events
        """
        if self._use_memory:
            docs = [
                doc
                for doc in self._memory.values()
                if doc.get("correlation_id") == correlation_id
            ]
            docs.sort(key=lambda d: d.get("timestamp", datetime.min), reverse=True)
            return [self._dict_to_event(doc) for doc in docs[:limit]]
        else:
            cursor = (
                self.collection.find({"correlation_id": correlation_id})
                .sort("timestamp", -1)
                .limit(limit)
            )
            return [self._dict_to_event(doc) for doc in cursor]

    def _dict_to_event(self, doc: dict) -> Event:
        """
        Convert a MongoDB document to an Event object.

        Args:
            doc: The MongoDB document

        Returns:
            Event object
        """
        # Convert string back to EventType enum
        event_type = doc.get("type")
        try:
            event_type_enum = getattr(self._get_event_type_class(), event_type)
        except (AttributeError, KeyError):
            # Fallback to default if enum lookup fails
            event_type_enum = event_type

        return Event(
            id=doc.get("_id"),
            type=event_type_enum,
            entity_id=doc.get("entity_id"),
            timestamp=doc.get("timestamp"),
            payload=doc.get("payload", {}),
            source_service=doc.get("source_service"),
            correlation_id=doc.get("correlation_id"),
        )

    def _get_event_type_class(self):
        """Get the EventType class for enum conversion."""
        from core.events.event_bus import EventType

        return EventType


# Global event repository instance
event_repository = EventRepository()
