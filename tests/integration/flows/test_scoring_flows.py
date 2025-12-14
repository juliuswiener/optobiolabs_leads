"""
Integration tests for scoring flows.

Tests the complete scoring workflow including:
- Lead scoring (fit + completeness)
- Batch scoring
- Database integration
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from bson import ObjectId
from flows.scoring_flow import (
    score_lead_flow,
    batch_score_leads_flow,
    score_unscored_leads_flow,
    rescore_all_leads_flow,
)


@pytest.fixture
def mock_lead_data():
    """Sample lead data for testing."""
    return {
        "_id": ObjectId(),
        "name": "Dr. Jane Smith",
        "email": "jane.smith@university.edu",
        "affiliation": "University of Example",
        "social": {
            "linkedin": "https://linkedin.com/in/janesmith"
        },
        "publications": [
            {
                "title": "Optogenetic Control of Neural Circuits",
                "year": 2023
            }
        ],
        "research_interests": ["optogenetics", "neuroscience"]
    }


@pytest.fixture
def mock_db_ops():
    """Mock database operations."""
    with patch('tasks.database.get_lead_by_id') as mock_get, \
         patch('tasks.database.update_lead') as mock_update, \
         patch('tasks.database.find_leads') as mock_find:

        yield {
            'get': mock_get,
            'update': mock_update,
            'find': mock_find
        }


class TestScoreLeadFlow:
    """Tests for score_lead_flow."""

    def test_score_lead_success(self, mock_lead_data, mock_db_ops):
        """Test successful lead scoring with fit and completeness."""
        lead_id = str(mock_lead_data["_id"])
        mock_db_ops['get'].return_value = mock_lead_data
        mock_db_ops['update'].return_value = True

        # Mock LLM service
        with patch('flows.scoring_flow.LLMService') as mock_llm_service:
            mock_llm = MagicMock()
            mock_llm_service.return_value = mock_llm

            result = score_lead_flow(
                lead_id=lead_id,
                calculate_fit=True,
                calculate_completeness=True,
                save_to_db=True
            )

        # Assertions
        assert result["lead_id"] == lead_id
        assert "fit_score" in result
        assert "completeness_score" in result
        assert result["updated"] is True

    def test_score_lead_not_found(self, mock_db_ops):
        """Test scoring when lead not found."""
        mock_db_ops['get'].return_value = None

        result = score_lead_flow(
            lead_id="507f1f77bcf86cd799439011",
            calculate_fit=True,
            calculate_completeness=True
        )

        assert "error" in result
        assert result["error"] == "Lead not found"

    def test_score_lead_completeness_only(self, mock_lead_data, mock_db_ops):
        """Test scoring with only completeness calculation."""
        lead_id = str(mock_lead_data["_id"])
        mock_db_ops['get'].return_value = mock_lead_data
        mock_db_ops['update'].return_value = True

        result = score_lead_flow(
            lead_id=lead_id,
            calculate_fit=False,
            calculate_completeness=True,
            save_to_db=True
        )

        assert result["fit_score"] is None
        assert result["completeness_score"] is not None


class TestBatchScoreLeadsFlow:
    """Tests for batch_score_leads_flow."""

    def test_batch_score_multiple_leads(self, mock_lead_data, mock_db_ops):
        """Test batch scoring of multiple leads."""
        # Create 3 test leads
        lead_ids = [str(ObjectId()) for _ in range(3)]

        # Mock DB to return lead data for each
        mock_db_ops['get'].return_value = mock_lead_data
        mock_db_ops['update'].return_value = True

        with patch('flows.scoring_flow.LLMService'):
            result = batch_score_leads_flow(
                lead_ids=lead_ids,
                calculate_fit=True,
                calculate_completeness=True,
                save_to_db=True
            )

        assert result["total"] == 3
        assert result["successful"] == 3
        assert result["failed"] == 0
        assert len(result["results"]) == 3

    def test_batch_score_with_failures(self, mock_db_ops):
        """Test batch scoring with some failures."""
        lead_ids = [str(ObjectId()) for _ in range(3)]

        # First lead succeeds, second fails (not found), third succeeds
        mock_db_ops['get'].side_effect = [
            {"_id": ObjectId(), "name": "Lead 1"},
            None,  # Lead not found
            {"_id": ObjectId(), "name": "Lead 3"}
        ]
        mock_db_ops['update'].return_value = True

        with patch('flows.scoring_flow.LLMService'):
            result = batch_score_leads_flow(
                lead_ids=lead_ids,
                calculate_fit=False,  # Skip LLM to simplify
                calculate_completeness=True,
                save_to_db=True
            )

        assert result["total"] == 3
        assert result["successful"] == 2
        assert result["failed"] == 1


class TestScoreUnscoredLeadsFlow:
    """Tests for score_unscored_leads_flow."""

    def test_score_unscored_leads(self, mock_lead_data, mock_db_ops):
        """Test finding and scoring unscored leads."""
        # Mock finding 5 unscored leads
        unscored_leads = [
            {**mock_lead_data, "_id": ObjectId()}
            for _ in range(5)
        ]
        mock_db_ops['find'].return_value = unscored_leads
        mock_db_ops['get'].return_value = mock_lead_data
        mock_db_ops['update'].return_value = True

        with patch('flows.scoring_flow.LLMService'):
            result = score_unscored_leads_flow(
                limit=10,
                calculate_fit=False,  # Skip LLM
                calculate_completeness=True
            )

        assert result["total"] == 5
        assert result["successful"] == 5

    def test_score_unscored_no_leads_found(self, mock_db_ops):
        """Test when no unscored leads are found."""
        mock_db_ops['find'].return_value = []

        result = score_unscored_leads_flow(
            limit=100,
            calculate_fit=True,
            calculate_completeness=True
        )

        assert result["total"] == 0
        assert "message" in result
        assert "No unscored leads found" in result["message"]


class TestRescoreAllLeadsFlow:
    """Tests for rescore_all_leads_flow."""

    def test_rescore_all_leads(self, mock_lead_data, mock_db_ops):
        """Test rescoring all leads in database."""
        # Mock finding 10 leads
        all_leads = [
            {**mock_lead_data, "_id": ObjectId()}
            for _ in range(10)
        ]
        mock_db_ops['find'].return_value = all_leads
        mock_db_ops['get'].return_value = mock_lead_data
        mock_db_ops['update'].return_value = True

        with patch('flows.scoring_flow.LLMService'):
            result = rescore_all_leads_flow(
                limit=100,
                target_topic="optogenetics"
            )

        assert result["total"] == 10
        assert result["successful"] == 10


# Test configuration for pytest
@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    """Set up test environment variables."""
    import os
    os.environ["MONGO_DB_NAME"] = "optoleads_test"
    yield
    # Cleanup after tests
