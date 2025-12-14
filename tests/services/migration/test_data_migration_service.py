"""
Unit tests for DataMigrationService.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from services.migration.data_migration_service import (
    DataMigrationService,
    MigrationResult,
)


@pytest.fixture
def mock_repository_manager():
    """Create a mock repository manager."""
    mock_repo_manager = MagicMock()

    # Mock repositories
    mock_article_repo = AsyncMock()

    mock_repo_manager.get_article_repository.return_value = mock_article_repo

    return mock_repo_manager


@pytest.fixture
def data_migration_service(mock_repository_manager):
    """Create a DataMigrationService instance."""
    service = DataMigrationService()
    # Mock the repository manager
    service.repository_manager = mock_repository_manager
    return service


@pytest.mark.asyncio
async def test_execute_success(data_migration_service, mock_repository_manager):
    """Test successful execution of data migration."""
    # Setup mocks
    mock_article_repo = mock_repository_manager.get_article_repository.return_value

    # Mock repository responses
    # In a real implementation, this would process documents

    # Execute
    result = await data_migration_service.execute(
        {"limit": 100, "query": '{"test": "value"}'}
    )

    # Verify
    assert result.success is True
    assert isinstance(result.data, MigrationResult)
    assert result.data.processed == 0  # Placeholder
    assert result.data.updated == 0  # Placeholder


@pytest.mark.asyncio
async def test_execute_no_input_data(data_migration_service):
    """Test execution with no input data."""
    result = await data_migration_service.execute(None)

    assert result.success is False
    assert result.error == "No input data provided"
    assert result.error_code == "INVALID_INPUT"


@pytest.mark.asyncio
async def test_execute_empty_input_data(data_migration_service):
    """Test execution with empty input data."""
    result = await data_migration_service.execute({})

    assert result.success is True
    assert isinstance(result.data, MigrationResult)
