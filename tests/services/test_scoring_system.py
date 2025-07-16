import json
import os
import sys
from unittest.mock import MagicMock, mock_open, patch

import pytest

from src.services.scoring.completeness_scorer import calculate_completeness_score
from src.services.scoring.fit_scorer import calculate_fit_score

# Import modules to be tested
from src.shared import config
from src.shared.pydantic_models import Lead, Organization, PersonDetail

# Import path setup is handled by conftest.py - no manual path manipulation needed


# --- 1. Configuration Loading Test ---


def test_consolidated_config_scoring_section():
    """Test that the new consolidated config system provides scoring configuration."""
    # Test that scoring config is available from the new system
    scoring_config = config.load_scoring_config()

    assert scoring_config is not None
    assert "data_completeness_weights" in scoring_config
    assert "fit_score_questions" in scoring_config
    assert isinstance(scoring_config["data_completeness_weights"], dict)
    assert isinstance(scoring_config["fit_score_questions"], list)


def test_consolidated_config_backward_compatibility():
    """Test that the SCORING_CONFIG constant is available for backward compatibility."""
    assert hasattr(config, "SCORING_CONFIG")
    assert config.SCORING_CONFIG is not None
    assert "data_completeness_weights" in config.SCORING_CONFIG
    assert "fit_score_questions" in config.SCORING_CONFIG


@patch("src.shared.config.config")
def test_config_loading_error_handling(mock_config):
    """Test error handling when configuration loading fails."""
    mock_config.app.scoring = None

    # Should handle gracefully when config is not available
    try:
        scoring_config = config.load_scoring_config()
        # Should return empty dict or handle gracefully
        assert isinstance(scoring_config, dict)
    except Exception as e:
        # Check for specific error patterns that indicate configuration issues
        error_msg = str(e).lower()
        assert (
            ("nonetype" in error_msg and "attribute" in error_msg)
            or "configuration" in error_msg
            or "config" in error_msg
        )


# --- 2. Completeness Scorer Test ---


def test_calculate_completeness_score_all_fields_present():
    """Test calculate_completeness_score with sample data that has all fields present."""
    data = {"field1": "value1", "field2": 123, "field3": [1, 2]}
    weights = {"field1": 10, "field2": 20, "field3": 30}
    score = calculate_completeness_score(data, weights)
    assert score == 100.0


def test_calculate_completeness_score_some_fields_missing():
    """Test calculate_completeness_score with sample data that has some fields missing."""
    data = {"field1": "value1", "field3": [1, 2]}  # field2 is missing
    weights = {"field1": 10, "field2": 20, "field3": 30}
    # Achieved score: 10 (field1) + 30 (field3) = 40
    # Total possible score: 10 + 20 + 30 = 60
    # Normalized score: (40 / 60) * 100 = 66.66...
    score = calculate_completeness_score(data, weights)
    assert score == pytest.approx(66.666, 0.001)


def test_calculate_completeness_score_empty_data():
    """Test calculate_completeness_score with empty data."""
    data = {}
    weights = {"field1": 10, "field2": 20, "field3": 30}
    score = calculate_completeness_score(data, weights)
    assert score == 0.0


def test_calculate_completeness_score_empty_weights():
    """Test calculate_completeness_score with empty weights."""
    data = {"field1": "value1", "field2": 123}
    weights = {}
    score = calculate_completeness_score(data, weights)
    assert score == 0.0


def test_calculate_completeness_score_zero_total_weights():
    """Test calculate_completeness_score with zero total weights."""
    data = {"field1": "value1", "field2": 123}
    weights = {"field1": 0, "field2": 0}
    score = calculate_completeness_score(data, weights)
    assert score == 0.0


def test_calculate_completeness_score_empty_list_or_dict():
    """Test calculate_completeness_score with empty list or dict fields."""
    data = {"field1": [], "field2": {}}
    weights = {"field1": 10, "field2": 20}
    score = calculate_completeness_score(data, weights)
    assert score == 0.0


def test_calculate_completeness_score_none_or_empty_string():
    """Test calculate_completeness_score with None or empty string fields."""
    data = {"field1": None, "field2": ""}
    weights = {"field1": 10, "field2": 20}
    score = calculate_completeness_score(data, weights)
    assert score == 0.0


def test_calculate_completeness_score_normalization():
    """Verify scores are normalized to 0-100 range."""
    data = {"field1": "value1"}
    weights = {"field1": 10, "field2": 90}
    score = calculate_completeness_score(data, weights)
    assert 0.0 <= score <= 100.0
    assert score == 10.0  # (10 / (10+90)) * 100 = 10.0


# --- 3. Fit Scorer Test ---


# Mock the internal Gemini API call function
@patch("src.services.scoring.fit_scorer._call_gemini_api")
def test_calculate_fit_score_boolean_true(mock_call_gemini_api):
    """Test calculate_fit_score with a boolean question answered True."""
    mock_call_gemini_api.return_value = (
        '{"is_relevant": true, "reason": "It is relevant"}'
    )
    data = {"some": "data"}
    questions = [
        {
            "question": "Is this relevant?",
            "weight": 100,
            "answer_type": "boolean",
            "expected_output_format": {"is_relevant": "boolean", "reason": "string"},
        }
    ]
    # Mock LLM service instance (though calculate_fit_score currently uses the function directly)
    mock_llm_service = MagicMock()
    score = calculate_fit_score(data, questions, mock_llm_service)

    mock_call_gemini_api.assert_called_once()
    assert score == 100.0  # 100% of the weight


@patch("src.services.scoring.fit_scorer._call_gemini_api")
def test_calculate_fit_score_boolean_false(mock_call_gemini_api):
    """Test calculate_fit_score with a boolean question answered False."""
    mock_call_gemini_api.return_value = (
        '{"is_relevant": false, "reason": "It is not relevant"}'
    )
    data = {"some": "data"}
    questions = [
        {
            "question": "Is this relevant?",
            "weight": 100,
            "answer_type": "boolean",
            "expected_output_format": {"is_relevant": "boolean", "reason": "string"},
        }
    ]
    mock_llm_service = MagicMock()
    score = calculate_fit_score(data, questions, mock_llm_service)

    mock_call_gemini_api.assert_called_once()
    assert score == 0.0  # 0% of the weight


@patch("src.services.scoring.fit_scorer._call_gemini_api")
def test_calculate_fit_score_numerical(mock_call_gemini_api):
    """Test calculate_fit_score with a numerical question."""
    # Assuming LLM returns a score between 0 and 100 for numerical questions based on fit_scorer logic
    mock_call_gemini_api.return_value = '{"score": 75, "reason": "Score is 75"}'
    data = {"some": "data"}
    questions = [
        {
            "question": "Rate the relevance (0-100).",
            "weight": 100,
            "answer_type": "numerical",
            "expected_output_format": {"score": "integer", "reason": "string"},
        }
    ]
    mock_llm_service = MagicMock()
    score = calculate_fit_score(data, questions, mock_llm_service)

    mock_call_gemini_api.assert_called_once()
    # Score should be (75 / 100) * 100 = 75.0
    assert score == 75.0


@patch("src.services.scoring.fit_scorer._call_gemini_api")
def test_calculate_fit_score_multiple_questions(mock_call_gemini_api):
    """Test calculate_fit_score with multiple questions."""
    # Mock responses for two questions
    mock_call_gemini_api.side_effect = [
        '{"is_relevant": true, "reason": "Relevant"}',  # Boolean question
        '{"score": 50, "reason": "Score 50"}',  # Numerical question
    ]
    data = {"some": "data"}
    questions = [
        {
            "question": "Is this relevant?",
            "weight": 40,
            "answer_type": "boolean",
            "expected_output_format": {"is_relevant": "boolean", "reason": "string"},
        },
        {
            "question": "Rate the relevance (0-100).",
            "weight": 60,
            "answer_type": "numerical",
            "expected_output_format": {"score": "integer", "reason": "string"},
        },
    ]
    mock_llm_service = MagicMock()
    score = calculate_fit_score(data, questions, mock_llm_service)

    assert mock_call_gemini_api.call_count == 2
    # Achieved score: 40 (boolean True) + (50/100)*60 (numerical 50) = 40 + 30 = 70
    # Total possible score: 40 + 60 = 100
    # Normalized score: (70 / 100) * 100 = 70.0
    assert score == 70.0


@patch(
    "src.services.scoring.fit_scorer._call_gemini_api",
    side_effect=Exception("LLM Error"),
)
def test_calculate_fit_score_llm_failure(mock_call_gemini_api):
    """Test error handling for LLM failures."""
    data = {"some": "data"}
    questions = [
        {
            "question": "Is this relevant?",
            "weight": 100,
            "answer_type": "boolean",
            "expected_output_format": {"is_relevant": "boolean", "reason": "string"},
        }
    ]
    mock_llm_service = MagicMock()
    score = calculate_fit_score(data, questions, mock_llm_service)

    mock_call_gemini_api.assert_called_once()
    assert score == 0.0  # Score should be 0 if LLM fails


@patch("src.services.scoring.fit_scorer._call_gemini_api")
def test_calculate_fit_score_empty_questions(mock_call_gemini_api):
    """Test calculate_fit_score with an empty questions list."""
    data = {"some": "data"}
    questions = []
    mock_llm_service = MagicMock()
    score = calculate_fit_score(data, questions, mock_llm_service)

    mock_call_gemini_api.assert_not_called()
    assert score == 0.0


@patch("src.services.scoring.fit_scorer._call_gemini_api")
def test_calculate_fit_score_zero_total_weights(mock_call_gemini_api):
    """Test calculate_fit_score with zero total question weights."""
    data = {"some": "data"}
    questions = [
        {
            "question": "Is this relevant?",
            "weight": 0,
            "answer_type": "boolean",
            "expected_output_format": {"is_relevant": "boolean", "reason": "string"},
        }
    ]
    mock_llm_service = MagicMock()
    score = calculate_fit_score(data, questions, mock_llm_service)

    mock_call_gemini_api.assert_not_called()  # Should not call LLM if weight is 0
    assert score == 0.0


def test_calculate_fit_score_normalization():
    """Verify fit scores are normalized to 0-100 range."""
    # This is covered by the other tests, but an explicit check is good.
    # With a single question of weight 100 and a boolean True response, score is 100.0
    # With a single question of weight 100 and a boolean False response, score is 0.0
    # With a single question of weight 100 and numerical 75 response, score is 75.0
    # All are within 0-100.

    # Test with weights that don't sum to 100
    @patch("src.services.scoring.fit_scorer._call_gemini_api")
    def test_normalization_non_100_weights(mock_call_gemini_api):
        mock_call_gemini_api.side_effect = [
            '{"is_relevant": true, "reason": "Relevant"}',  # Boolean question
            '{"score": 50, "reason": "Score 50"}',  # Numerical question
        ]
        data = {"some": "data"}
        questions = [
            {
                "question": "Is this relevant?",
                "weight": 10,
                "answer_type": "boolean",
                "expected_output_format": {
                    "is_relevant": "boolean",
                    "reason": "string",
                },
            },
            {
                "question": "Rate the relevance (0-100).",
                "weight": 20,
                "answer_type": "numerical",
                "expected_output_format": {"score": "integer", "reason": "string"},
            },
        ]
        mock_llm_service = MagicMock()
        score = calculate_fit_score(data, questions, mock_llm_service)

        assert mock_call_gemini_api.call_count == 2
        # Achieved score: 10 (boolean True) + (50/100)*20 (numerical 50) = 10 + 10 = 20
        # Total possible score: 10 + 20 = 30
        # Normalized score: (20 / 30) * 100 = 66.66...
        assert score == pytest.approx(66.666, 0.001)

    test_normalization_non_100_weights()


# --- 4. Pydantic Models Test ---


def test_pydantic_person_detail_scoring_fields():
    """Test that PersonDetail model includes optional scoring fields."""
    # Test with scoring fields
    person_data_with_scores = {
        "name": "Test Person",
        "data_completeness_score": 85.5,
        "fit_score": 92.1,
        "fit_score_reasoning": "Looks like a good fit",
    }
    person_with_scores = PersonDetail(**person_data_with_scores)
    assert person_with_scores.data_completeness_score == 85.5
    assert person_with_scores.fit_score == 92.1
    assert person_with_scores.fit_score_reasoning == "Looks like a good fit"

    # Test without scoring fields (should be optional)
    person_data_no_scores = {"name": "Another Person", "role": "Researcher"}
    person_no_scores = PersonDetail(**person_data_no_scores)
    assert person_no_scores.data_completeness_score is None
    assert person_no_scores.fit_score is None
    assert person_no_scores.fit_score_reasoning is None

    # Test with None values for scoring fields
    person_data_none_scores = {
        "name": "Person with None Scores",
        "data_completeness_score": None,
        "fit_score": None,
        "fit_score_reasoning": None,
    }
    person_none_scores = PersonDetail(**person_data_none_scores)
    assert person_none_scores.data_completeness_score is None
    assert person_none_scores.fit_score is None
    assert person_none_scores.fit_score_reasoning is None


def test_pydantic_lead_scoring_fields():
    """Test that Lead model includes optional scoring fields."""
    # Test with scoring fields
    lead_data_with_scores = {
        "name": "Test Lead",
        "data_completeness_score": 70.0,
        "fit_score": 88.0,
        "connections": [],
        "organization_links": [],
    }
    lead_with_scores = Lead(**lead_data_with_scores)
    assert lead_with_scores.data_completeness_score == 70.0
    assert lead_with_scores.fit_score == 88.0

    # Test without scoring fields (should be optional)
    lead_data_no_scores = {
        "name": "Another Lead",
        "connections": [],
        "organization_links": [],
    }
    lead_no_scores = Lead(**lead_data_no_scores)
    assert lead_no_scores.data_completeness_score is None
    assert lead_no_scores.fit_score is None

    # Test with None values for scoring fields
    lead_data_none_scores = {
        "name": "Lead with None Scores",
        "data_completeness_score": None,
        "fit_score": None,
        "connections": [],
        "organization_links": [],
    }
    lead_none_scores = Lead(**lead_data_none_scores)
    assert lead_none_scores.data_completeness_score is None
    assert lead_none_scores.fit_score is None


def test_pydantic_organization_scoring_fields():
    """Test that Organization model includes optional scoring fields."""
    # Test with scoring fields
    org_data_with_scores = {
        "name": "Test Org",
        "created_at": "2023-01-01T10:00:00Z",
        "source": "test",
        "data_completeness_score": 95.0,
        "fit_score": 75.5,
    }
    org_with_scores = Organization(**org_data_with_scores)
    assert org_with_scores.data_completeness_score == 95.0
    assert org_with_scores.fit_score == 75.5

    # Test without scoring fields (should be optional)
    org_data_no_scores = {
        "name": "Another Org",
        "created_at": "2023-01-01T10:00:00Z",
        "source": "test",
    }
    org_no_scores = Organization(**org_data_no_scores)
    assert org_no_scores.data_completeness_score is None
    assert org_no_scores.fit_score is None

    # Test with None values for scoring fields
    org_data_none_scores = {
        "name": "Org with None Scores",
        "created_at": "2023-01-01T10:00:00Z",
        "source": "test",
        "data_completeness_score": None,
        "fit_score": None,
    }
    org_none_scores = Organization(**org_data_none_scores)
    assert org_none_scores.data_completeness_score is None
    assert org_none_scores.fit_score is None


# --- 5. Integration Test ---


def test_integration_consolidated_config_import():
    """Test that the scoring configuration can be imported from the new consolidated config system."""
    # Verify that SCORING_CONFIG is accessible and has expected keys
    assert hasattr(config, "SCORING_CONFIG")
    assert "data_completeness_weights" in config.SCORING_CONFIG
    assert "fit_score_questions" in config.SCORING_CONFIG

    # Verify that other modules can import and potentially use config
    from src.services.scoring import completeness_scorer, fit_scorer
    from src.shared import pydantic_models

    assert hasattr(completeness_scorer, "calculate_completeness_score")
    assert hasattr(fit_scorer, "calculate_fit_score")
    assert hasattr(pydantic_models, "Lead")


def test_config_file_structure():
    """Test that the consolidated config.json file exists and is valid."""
    config_path = os.path.join(os.getcwd(), "config.json")
    assert os.path.exists(config_path), "Consolidated config.json file should exist"

    with open(config_path, "r") as f:
        config_data = json.load(f)

    # Verify essential sections exist
    assert "scoring" in config_data, "Scoring section should exist in config.json"
    assert "scrapers" in config_data, "Scrapers section should exist in config.json"
    assert "database" in config_data, "Database section should exist in config.json"


def test_environment_config_integration():
    """Test that environment configuration integrates properly."""
    # Test that we can access environment config
    env_config = config.get_environment_config()
    assert env_config is not None
    assert hasattr(env_config, "mongo_uri")


# Note: To run these tests, you would typically use a test runner like pytest.
# The command would be `pytest test_scoring_system.py` from the project root.
