"""
Unit tests for DatabaseAnalysisService.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from services.analysis.database_analysis_service import (
    DatabaseAnalysisService,
    DatabaseStats,
)


@pytest.fixture
def mock_repository_manager():
    """Create a mock repository manager."""
    mock_repo_manager = MagicMock()

    # Mock repositories
    mock_article_repo = AsyncMock()
    mock_lead_repo = AsyncMock()

    mock_repo_manager.get_article_repository.return_value = mock_article_repo
    mock_repo_manager.get_lead_repository.return_value = mock_lead_repo

    return mock_repo_manager


@pytest.fixture
def database_analysis_service(mock_repository_manager):
    """Create a DatabaseAnalysisService instance."""
    service = DatabaseAnalysisService()
    # Mock the repository manager
    service.repository_manager = mock_repository_manager
    return service


@pytest.mark.asyncio
async def test_execute_success(database_analysis_service, mock_repository_manager):
    """Test successful execution of database analysis."""
    # Setup mocks
    mock_article_repo = mock_repository_manager.get_article_repository.return_value
    mock_lead_repo = mock_repository_manager.get_lead_repository.return_value

    # Mock repository responses
    mock_article_repo.count_documents.return_value = 100
    mock_lead_repo.count_documents.return_value = 50

    # Mock the helper methods
    with patch.object(
        database_analysis_service, "_get_database_name", return_value="test_db"
    ):
        with patch.object(
            database_analysis_service,
            "_detect_collection_names",
            return_value=("articles", "leads"),
        ):
            with patch.object(
                database_analysis_service,
                "_avg_publications_per_researcher",
                return_value=2.5,
            ):
                # Execute
                result = await database_analysis_service.execute({"verbose": False})

                # Verify
                assert result.success is True
                assert isinstance(result.data, DatabaseStats)
                assert result.data.db_name == "test_db"
                assert result.data.total_articles == 100
                assert result.data.total_leads == 50
                assert result.data.avg_publications_per_researcher == 2.5


@pytest.mark.asyncio
async def test_execute_no_input_data(database_analysis_service):
    """Test execution with no input data."""
    result = await database_analysis_service.execute(None)

    assert result.success is True
    # When input is None, it should be handled gracefully and return success


@pytest.mark.asyncio
async def test_execute_empty_input_data(database_analysis_service):
    """Test execution with empty input data."""
    # Setup mocks
    with patch.object(
        database_analysis_service, "_get_database_name", return_value="test_db"
    ):
        with patch.object(
            database_analysis_service,
            "_detect_collection_names",
            return_value=("articles", "leads"),
        ):
            with patch.object(
                database_analysis_service,
                "_avg_publications_per_researcher",
                return_value=2.5,
            ):
                result = await database_analysis_service.execute({})

                assert result.success is True
                assert isinstance(result.data, DatabaseStats)


@pytest.mark.asyncio
async def test_get_database_name(database_analysis_service):
    """Test database name retrieval."""
    # This is a placeholder test - in real implementation, this would get from config
    name = database_analysis_service._get_database_name()
    assert name == "optoleads_db"  # Default value


@pytest.mark.asyncio
async def test_detect_collection_names(database_analysis_service):
    """Test collection name detection."""
    # This is a placeholder test - in real implementation, this would get from config
    articles, leads = database_analysis_service._detect_collection_names()
    assert articles == "articles"
    assert leads == "leads"


@pytest.mark.asyncio
async def test_avg_publications_per_researcher(database_analysis_service):
    """Test average publications calculation."""
    # This is a placeholder test - in real implementation, this would use aggregation
    avg = await database_analysis_service._avg_publications_per_researcher(None)
    assert avg == 0.0
