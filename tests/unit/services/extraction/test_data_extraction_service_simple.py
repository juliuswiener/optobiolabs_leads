"""
Simple unit tests for DataExtractionService that avoid dependency issues.
"""

import pytest
from unittest.mock import patch, MagicMock

from services.extraction.data_extraction_service import DataExtractionService


@pytest.mark.asyncio
async def test_service_initialization():
    """Test that DataExtractionService can be initialized."""
    svc = DataExtractionService()
    assert svc is not None
    assert hasattr(svc, "execute")


@pytest.mark.asyncio
async def test_execute_missing_input():
    """Test execute with missing input data."""
    svc = DataExtractionService()

    # Test with None input
    result = await svc.execute(None)
    assert result.success is False
    assert result.error_code == "INVALID_INPUT"

    # Test with empty dict
    result = await svc.execute({})
    assert result.success is False


@pytest.mark.asyncio
async def test_execute_missing_url():
    """Test execute with missing URL."""
    svc = DataExtractionService()

    # Mock the repositories to avoid database dependencies
    with patch.object(svc, "candidates") as mock_candidates:
        mock_candidates.update_status_with_details = MagicMock()
        mock_candidates.update_status = MagicMock()
        mock_candidates.update_status_details = MagicMock()

        result = await svc.execute(
            {"candidate_id": "test-id", "primary_researcher_name": "Test Name"}
        )

        # Should fail because URL is required
        assert result.success is False
