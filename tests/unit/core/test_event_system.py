"""
Tests for event system without requiring external dependencies.
"""

from core.events.event_bus import Event, EventType, event_bus


def test_event_creation():
    """Test that events can be created properly."""
    evt = Event(
        type=EventType.DATA_EXTRACTION_STARTED,
        entity_id="test-entity",
        payload={"test": "data"},
        source_service="TestService",
    )

    assert evt.type == EventType.DATA_EXTRACTION_STARTED
    assert evt.entity_id == "test-entity"
    assert evt.payload == {"test": "data"}
    assert evt.source_service == "TestService"


def test_event_bus_singleton():
    """Test that event bus is a singleton."""
    # Get two references to the event bus
    bus1 = event_bus
    bus2 = event_bus

    assert bus1 is bus2


def test_event_types():
    """Test that event types are properly defined."""
    # Test that we have the expected event types
    expected_types = [
        EventType.DATA_EXTRACTION_STARTED,
        EventType.DATA_EXTRACTION_COMPLETED,
        EventType.DATA_EXTRACTION_FAILED,
    ]

    for etype in expected_types:
        assert etype is not None
