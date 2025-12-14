"""
Comprehensive unit tests for DataExtractionService.

These tests verify the service logic without requiring external dependencies
like Playwright or MongoDB.
"""

from unittest.mock import Mock, patch

# Import the service
from services.extraction.data_extraction_service import DataExtractionService
from core.interfaces.base_service import ServiceResult


def test_data_extraction_service_initialization():
    """Test that DataExtractionService can be initialized."""
    service = DataExtractionService()
    assert service is not None
    assert hasattr(service, "repository_manager")
    assert hasattr(service, "candidates")
    assert hasattr(service, "personnel")
    assert hasattr(service, "org_linker")


@patch("services.extraction.data_extraction_service.web_client")
@patch("services.extraction.data_extraction_service.llm_service")
@patch("services.extraction.data_extraction_service.clean_html_and_convert_to_markdown")
@patch("services.extraction.data_extraction_service.calculate_completeness_score")
@patch("services.extraction.data_extraction_service.calculate_fit_score")
@patch("services.extraction.data_extraction_service.OrganizationLinkingService")
@patch("services.extraction.data_extraction_service.event_bus")
def test_execute_missing_input_data(
    mock_event_bus,
    mock_org_linker,
    mock_fit_score,
    mock_completeness_score,
    mock_clean_markdown,
    mock_llm_service,
    mock_web_client,
):
    """Test execute method with missing input data."""
    service = DataExtractionService()

    # Test with no input data
    result = service.execute({})
    assert isinstance(result, ServiceResult)
    assert result.success is False
    assert result.error is not None
    assert result.error_code == "INVALID_INPUT"


@patch("services.extraction.data_extraction_service.web_client")
@patch("services.extraction.data_extraction_service.llm_service")
@patch("services.extraction.data_extraction_service.clean_html_and_convert_to_markdown")
@patch("services.extraction.data_extraction_service.calculate_completeness_score")
@patch("services.extraction.data_extraction_service.calculate_fit_score")
@patch("services.extraction.data_extraction_service.OrganizationLinkingService")
@patch("services.extraction.data_extraction_service.event_bus")
def test_execute_missing_url(
    mock_event_bus,
    mock_org_linker,
    mock_fit_score,
    mock_completeness_score,
    mock_clean_markdown,
    mock_llm_service,
    mock_web_client,
):
    """Test execute method with missing URL."""
    service = DataExtractionService()

    # Test with no URL
    result = service.execute({"candidate_id": "test_id"})
    assert isinstance(result, ServiceResult)
    assert result.success is False
    assert result.error is not None
    assert result.error_code == "MISSING_URL"


@patch("services.extraction.data_extraction_service.web_client")
@patch("services.extraction.data_extraction_service.llm_service")
@patch("services.extraction.data_extraction_service.clean_html_and_convert_to_markdown")
@patch("services.extraction.data_extraction_service.calculate_completeness_score")
@patch("services.extraction.data_extraction_service.calculate_fit_score")
@patch("services.extraction.data_extraction_service.OrganizationLinkingService")
@patch("services.extraction.data_extraction_service.event_bus")
def test_execute_web_client_failure(
    mock_event_bus,
    mock_org_linker,
    mock_fit_score,
    mock_completeness_score,
    mock_clean_markdown,
    mock_llm_service,
    mock_web_client,
):
    """Test execute method when web client fails to fetch content."""
    service = DataExtractionService()

    # Mock web client to return None or empty content
    mock_web_client.fetch.return_value = None

    result = service.execute({"candidate_id": "test_id", "url": "http://example.com"})

    assert isinstance(result, ServiceResult)
    assert result.success is False
    assert result.error is not None


@patch("services.extraction.data_extraction_service.web_client")
@patch("services.extraction.data_extraction_service.llm_service")
@patch("services.extraction.data_extraction_service.clean_html_and_convert_to_markdown")
@patch("services.extraction.data_extraction_service.calculate_completeness_score")
@patch("services.extraction.data_extraction_service.calculate_fit_score")
@patch("services.extraction.data_extraction_service.OrganizationLinkingService")
@patch("services.extraction.data_extraction_service.event_bus")
def test_execute_no_emails_found(
    mock_event_bus,
    mock_org_linker,
    mock_fit_score,
    mock_completeness_score,
    mock_clean_markdown,
    mock_llm_service,
    mock_web_client,
):
    """Test execute method when no emails are found."""
    service = DataExtractionService()

    # Mock successful web fetch but no emails
    mock_web_client.fetch.return_value = Mock(content="Some HTML content")
    mock_web_client.extract_emails.return_value = []

    result = service.execute({"candidate_id": "test_id", "url": "http://example.com"})

    assert isinstance(result, ServiceResult)
    assert result.success is True
    assert result.data is not None
    assert result.data.get("personnel") == 0


@patch("services.extraction.data_extraction_service.web_client")
@patch("services.extraction.data_extraction_service.llm_service")
@patch("services.extraction.data_extraction_service.clean_html_and_convert_to_markdown")
@patch("services.extraction.data_extraction_service.calculate_completeness_score")
@patch("services.extraction.data_extraction_service.calculate_fit_score")
@patch("services.extraction.data_extraction_service.OrganizationLinkingService")
@patch("services.extraction.data_extraction_service.event_bus")
def test_execute_empty_markdown(
    mock_event_bus,
    mock_org_linker,
    mock_fit_score,
    mock_completeness_score,
    mock_clean_markdown,
    mock_llm_service,
    mock_web_client,
):
    """Test execute method when markdown is empty."""
    service = DataExtractionService()

    # Mock successful web fetch and emails, but empty markdown
    mock_web_client.fetch.return_value = Mock(content="Some HTML content")
    mock_web_client.extract_emails.return_value = ["test@example.com"]
    mock_clean_markdown.return_value = ""

    result = service.execute({"candidate_id": "test_id", "url": "http://example.com"})

    assert isinstance(result, ServiceResult)
    assert result.success is False
    assert result.error_code == "EMPTY_MARKDOWN"


@patch("services.extraction.data_extraction_service.web_client")
@patch("services.extraction.data_extraction_service.llm_service")
@patch("services.extraction.data_extraction_service.clean_html_and_convert_to_markdown")
@patch("services.extraction.data_extraction_service.calculate_completeness_score")
@patch("services.extraction.data_extraction_service.calculate_fit_score")
@patch("services.extraction.data_extraction_service.OrganizationLinkingService")
@patch("services.extraction.data_extraction_service.event_bus")
def test_execute_llm_extraction_failure(
    mock_event_bus,
    mock_org_linker,
    mock_fit_score,
    mock_completeness_score,
    mock_clean_markdown,
    mock_llm_service,
    mock_web_client,
):
    """Test execute method when LLM extraction fails."""
    service = DataExtractionService()

    # Mock successful web fetch and emails, but LLM returns None
    mock_web_client.fetch.return_value = Mock(content="Some HTML content")
    mock_web_client.extract_emails.return_value = ["test@example.com"]
    mock_clean_markdown.return_value = "Some markdown content"
    mock_llm_service.extract_personnel_from_webpage.return_value = None

    result = service.execute({"candidate_id": "test_id", "url": "http://example.com"})

    assert isinstance(result, ServiceResult)
    assert result.success is False
    assert result.error_code == "LLM_ERROR"


@patch("services.extraction.data_extraction_service.web_client")
@patch("services.extraction.data_extraction_service.llm_service")
@patch("services.extraction.data_extraction_service.clean_html_and_convert_to_markdown")
@patch("services.extraction.data_extraction_service.calculate_completeness_score")
@patch("services.extraction.data_extraction_service.calculate_fit_score")
@patch("services.extraction.data_extraction_service.OrganizationLinkingService")
@patch("services.extraction.data_extraction_service.event_bus")
def test_execute_successful_extraction(
    mock_event_bus,
    mock_org_linker,
    mock_fit_score,
    mock_completeness_score,
    mock_clean_markdown,
    mock_llm_service,
    mock_web_client,
):
    """Test execute method with successful extraction."""
    service = DataExtractionService()

    # Mock successful web fetch and emails
    mock_web_client.fetch.return_value = Mock(content="Some HTML content")
    mock_web_client.extract_emails.return_value = ["test@example.com"]
    mock_clean_markdown.return_value = "Some markdown content"

    # Mock LLM response with personnel
    mock_personnel = Mock()
    mock_personnel.dict.return_value = {"name": "Test Person", "role": "Researcher"}
    mock_llm_service.extract_personnel_from_webpage.return_value = Mock(
        personnel=[mock_personnel]
    )

    # Mock scoring functions
    mock_completeness_score.return_value = 0.8
    mock_fit_score.return_value = Mock(score=0.9, reasoning="Good fit")

    # Mock repository methods
    with (
        patch.object(service.personnel, "save") as mock_save,
        patch.object(service.candidates, "update_status") as mock_update_status,
    ):
        mock_save.return_value = "person_id"
        mock_update_status.return_value = None

        result = service.execute(
            {
                "candidate_id": "test_id",
                "url": "http://example.com",
                "primary_researcher_name": "Test Researcher",
            }
        )

        assert isinstance(result, ServiceResult)
        assert result.success is True
        assert result.data is not None
        assert result.data.get("personnel") == 1
        assert "personnel_saved" in result.data
