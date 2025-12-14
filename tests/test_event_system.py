"""
Tests for the event system implementation.
"""

import pytest

from src.core.events.event_bus import Event, EventType, event_bus
from src.infrastructure.database.event_repository import event_repository


class TestEventSystem:
    """Test cases for the event system."""

    def test_event_creation(self):
        """Test that events can be created properly."""
        event = Event(
            type=EventType.RESEARCHER_DISCOVERY_COMPLETED,
            entity_id="test-entity-123",
            payload={"test": "data"},
            source_service="test-service",
        )

        assert event.id is not None
        assert event.type == EventType.RESEARCHER_DISCOVERY_COMPLETED
        assert event.entity_id == "test-entity-123"
        assert event.payload == {"test": "data"}
        assert event.source_service == "test-service"

    def test_event_type_enum(self):
        """Test that event types are properly defined."""
        assert (
            EventType.RESEARCHER_DISCOVERY_STARTED.value
            == "researcher_discovery_started"
        )
        assert EventType.DATA_EXTRACTION_COMPLETED.value == "data_extraction_completed"
        assert EventType.JOB_SUBMITTED.value == "job_submitted"

    def test_event_bus_subscription(self):
        """Test that event bus subscription works."""

        def dummy_handler(event):
            pass

        event_bus.subscribe(EventType.RESEARCHER_DISCOVERY_STARTED, dummy_handler)
        assert (
            event_bus.get_subscriber_count(EventType.RESEARCHER_DISCOVERY_STARTED) == 1
        )

        event_bus.unsubscribe(EventType.RESEARCHER_DISCOVERY_STARTED, dummy_handler)
        assert (
            event_bus.get_subscriber_count(EventType.RESEARCHER_DISCOVERY_STARTED) == 0
        )


class TestEventRepository:
    """Test cases for the event repository."""

    def test_save_event(self):
        """Test saving an event to the repository."""
        # Create a test event
        event = Event(
            type=EventType.RESEARCHER_DISCOVERY_COMPLETED,
            entity_id="test-entity-123",
            payload={"test": "data"},
            source_service="test-service",
        )

        # Save the event
        event_id = event_repository.save_event(event)

        # Verify the event was saved
        assert event_id == event.id
        # Note: We can't easily test retrieval without a real database connection
        # This would require mocking the MongoDB connection


if __name__ == "__main__":
    # Run tests directly if needed
    pytest.main([__file__])
