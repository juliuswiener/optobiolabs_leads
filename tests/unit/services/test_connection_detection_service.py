import pytest
from unittest.mock import Mock, patch
from datetime import datetime

# Import the classes we're testing
from services.connection_detection import ConnectionDetectionService
from shared.pydantic_models import Connection, PersonDetail, RelationshipDetection


@pytest.fixture
def connection_detection_service():
    """Create a ConnectionDetectionService instance for testing."""
    return ConnectionDetectionService()


@pytest.fixture
def mock_repository_manager():
    """Create a mock repository manager."""
    mock_repo_manager = Mock()

    # Mock lead repository
    mock_lead_repo = Mock()
    mock_repo_manager.get_lead_repository.return_value = mock_lead_repo

    return mock_repo_manager


@pytest.fixture
def mock_lead():
    """Create a mock lead object."""
    mock_lead = Mock()
    mock_lead.id = "test_lead_id"
    mock_lead.connections = []
    return mock_lead


def test_init_service():
    """Test that the service initializes correctly."""
    service = ConnectionDetectionService()
    assert service.min_confidence == 0.5
    assert service._cancelled is False


def test_init_service_with_params():
    """Test that the service initializes with runtime parameters."""
    runtime_params = {"confidenceThreshold": 0.8}
    service = ConnectionDetectionService(runtime_params)
    assert service.min_confidence == 0.8


def test_cancel_service():
    """Test that the service can be cancelled."""
    service = ConnectionDetectionService()
    assert service._cancelled is False
    service.cancel()
    assert service._cancelled is True


def test_find_person_id_with_name_only(
    connection_detection_service, mock_repository_manager
):
    """Test finding person ID with just name."""
    # Mock the repository manager
    with patch.object(
        connection_detection_service, "repository_manager", mock_repository_manager
    ):
        # Mock the lead repository to return a lead
        mock_lead = Mock()
        mock_lead.id = "test_person_id"
        mock_repository_manager.get_lead_repository.return_value.find_many.return_value = [
            mock_lead
        ]

        person_id = connection_detection_service._find_person_id("John Doe")
        assert person_id == "test_person_id"


def test_find_person_id_with_name_and_email(
    connection_detection_service, mock_repository_manager
):
    """Test finding person ID with name and email."""
    with patch.object(
        connection_detection_service, "repository_manager", mock_repository_manager
    ):
        # Mock the lead repository to return a lead
        mock_lead = Mock()
        mock_lead.id = "test_person_id"
        mock_repository_manager.get_lead_repository.return_value.find_many.return_value = [
            mock_lead
        ]

        person_id = connection_detection_service._find_person_id(
            "John Doe", "john@example.com"
        )
        assert person_id == "test_person_id"


def test_find_person_id_no_match(connection_detection_service, mock_repository_manager):
    """Test finding person ID when no match is found."""
    with patch.object(
        connection_detection_service, "repository_manager", mock_repository_manager
    ):
        # Mock the lead repository to return empty list
        mock_repository_manager.get_lead_repository.return_value.find_many.return_value = []

        person_id = connection_detection_service._find_person_id("Nonexistent Person")
        assert person_id is None


def test_connection_exists_in_lead(connection_detection_service, mock_lead):
    """Test checking if a connection exists in a lead."""
    # Add a connection to the lead
    connection = Connection(
        connected_person_id="other_person_id",
        connection_type="lab_colleague",
        relationship_description="Test connection",
        source_type="test",
        source_reference="test_url",
        confidence_score=0.9,
        detected_at=datetime.now().isoformat(),
    )

    # Add connection to lead
    mock_lead.connections = [connection.dict()]

    # Test that connection exists
    result = connection_detection_service._connection_exists_in_lead(
        mock_lead, connection
    )
    assert result is True

    # Test that different connection doesn't exist
    different_connection = Connection(
        connected_person_id="different_person_id",
        connection_type="different_type",
        relationship_description="Different connection",
        source_type="test",
        source_reference="test_url",
        confidence_score=0.9,
        detected_at=datetime.now().isoformat(),
    )

    result = connection_detection_service._connection_exists_in_lead(
        mock_lead, different_connection
    )
    assert result is False


def test_store_connections_no_duplicates(
    connection_detection_service, mock_repository_manager
):
    """Test storing connections without duplicates."""
    with patch.object(
        connection_detection_service, "repository_manager", mock_repository_manager
    ):
        # Mock the lead repository
        mock_lead_repo = mock_repository_manager.get_lead_repository

        # Mock a lead that exists
        mock_lead = Mock()
        mock_lead.id = "test_person_id"
        mock_lead.connections = []

        # Mock the find_one method to return our mock lead
        mock_lead_repo.find_one.return_value = mock_lead

        # Create a connection to store
        connection = Connection(
            connected_person_id="other_person_id",
            connection_type="lab_colleague",
            relationship_description="Test connection",
            source_type="test",
            source_reference="test_url",
            confidence_score=0.9,
            detected_at=datetime.now().isoformat(),
        )

        # Mock the save method to return success
        mock_lead_repo.save.return_value = "test_person_id"

        # Store the connection
        connections = [("test_person_id", connection)]
        result = connection_detection_service.store_connections(connections)

        # Verify the result
        assert result["stored"] == 1
        assert result["skipped"] == 0
        assert result["errors"] == 0

        # Verify that save was called
        mock_lead_repo.save.assert_called_once()


def test_store_connections_with_duplicates(
    connection_detection_service, mock_repository_manager
):
    """Test storing connections with duplicates."""
    with patch.object(
        connection_detection_service, "repository_manager", mock_repository_manager
    ):
        # Mock the lead repository
        mock_lead_repo = mock_repository_manager.get_lead_repository

        # Mock a lead that exists with an existing connection
        mock_lead = Mock()
        mock_lead.id = "test_person_id"
        connection = Connection(
            connected_person_id="other_person_id",
            connection_type="lab_colleague",
            relationship_description="Test connection",
            source_type="test",
            source_reference="test_url",
            confidence_score=0.9,
            detected_at=datetime.now().isoformat(),
        )
        mock_lead.connections = [connection.dict()]

        # Mock the find_one method to return our mock lead
        mock_lead_repo.find_one.return_value = mock_lead

        # Create a connection that already exists
        existing_connection = Connection(
            connected_person_id="other_person_id",
            connection_type="lab_colleague",
            relationship_description="Test connection",
            source_type="test",
            source_reference="test_url",
            confidence_score=0.9,
            detected_at=datetime.now().isoformat(),
        )

        # Store the connection (should be skipped as duplicate)
        connections = [("test_person_id", existing_connection)]
        result = connection_detection_service.store_connections(connections)

        # Verify the result
        assert result["stored"] == 0
        assert result["skipped"] == 1
        assert result["errors"] == 0


def test_get_connection_stats(connection_detection_service, mock_repository_manager):
    """Test getting connection statistics."""
    with patch.object(
        connection_detection_service, "repository_manager", mock_repository_manager
    ):
        # Mock the lead repository
        mock_lead_repo = mock_repository_manager.get_lead_repository

        # Mock leads with connections
        mock_lead1 = Mock()
        mock_lead1.connections = [
            {
                "connected_person_id": "person1",
                "connection_type": "lab_colleague",
                "source_reference": "url1",
            }
        ]

        mock_lead2 = Mock()
        mock_lead2.connections = [
            {
                "connected_person_id": "person2",
                "connection_type": "co_author",
                "source_reference": "url2",
            }
        ]

        # Mock the find_many method to return leads with connections
        mock_lead_repo.find_many.return_value = [mock_lead1, mock_lead2]

        # Get connection stats
        stats = connection_detection_service.get_connection_stats()

        # Verify the stats
        assert stats["total_leads_with_connections"] == 2
        assert stats["total_connections"] == 2
        assert "lab_colleague" in stats["connection_types"]
        assert "co_author" in stats["connection_types"]
        assert stats["connection_types"]["lab_colleague"] == 1
        assert stats["connection_types"]["co_author"] == 1


def test_detect_lab_connections(connection_detection_service):
    """Test detecting lab connections."""
    # Create some test personnel
    personnel = [
        PersonDetail(name="John Doe", email="john@example.com"),
        PersonDetail(name="Jane Smith", email="jane@example.com"),
        PersonDetail(name="Bob Johnson", email="bob@example.com"),
    ]

    # Test with valid personnel
    connections = connection_detection_service.detect_lab_connections(
        personnel, "http://test.com"
    )

    # Should create connections between all pairs
    # 3 people = 3 pairs (0-1, 0-2, 1-2) = 6 connections (bidirectional)
    assert len(connections) == 6


def test_detect_article_coauthors(connection_detection_service):
    """Test detecting article co-authors."""
    # Create some test authors
    authors = ["John Doe", "Jane Smith", "Bob Johnson"]

    # Test with valid authors
    connections = connection_detection_service.detect_article_coauthors(
        authors, "10.1234/test"
    )

    # Should create connections between all pairs
    # 3 authors = 3 pairs (0-1, 0-2, 1-2) = 6 connections (bidirectional)
    assert len(connections) == 6


def test_detect_ai_relationships(connection_detection_service):
    """Test detecting AI relationships."""
    # Create some test relationships
    relationships = RelationshipDetection(
        relationships=[
            {
                "person1": "John Doe",
                "person2": "Jane Smith",
                "relationship_type": "supervisor_student",
                "description": "Supervisor-student relationship",
                "confidence": 0.9,
            }
        ]
    )

    # Test with valid relationships
    connections = connection_detection_service.detect_ai_relationships(
        relationships, "http://test.com"
    )

    # Should create 2 connections (bidirectional)
    assert len(connections) == 2


def test_get_reverse_relationship_type(connection_detection_service):
    """Test getting reverse relationship types."""
    # Test known relationships
    assert (
        connection_detection_service._get_reverse_relationship_type(
            "supervisor_student"
        )
        == "student_supervisor"
    )
    assert (
        connection_detection_service._get_reverse_relationship_type(
            "student_supervisor"
        )
        == "supervisor_student"
    )
    assert (
        connection_detection_service._get_reverse_relationship_type("co_author")
        == "co_author"
    )

    # Test unknown relationship
    assert (
        connection_detection_service._get_reverse_relationship_type("unknown")
        == "unknown"
    )
