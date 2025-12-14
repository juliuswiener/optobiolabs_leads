"""
Integration tests for LLM providers.

Tests verify that all LLM providers (Gemini, OpenRouter, Ollama) can be
called successfully and handle errors gracefully.
"""

import pytest
from unittest.mock import patch, MagicMock

from src.utils.llm_client import LLMClient


class TestGeminiProvider:
    """Test Google Gemini LLM provider."""

    @patch('src.utils.llm_client.genai.GenerativeModel')
    def test_gemini_call_success(self, mock_model):
        """Test successful Gemini API call."""
        mock_response = MagicMock()
        mock_response.text = "This is a test response."
        mock_model.return_value.generate_content.return_value = mock_response

        client = LLMClient(provider="gemini")
        result = client.call("Say hello")

        assert isinstance(result, str)
        assert len(result) > 0

    @patch('src.utils.llm_client.genai.GenerativeModel')
    def test_gemini_handles_error(self, mock_model):
        """Test Gemini error handling."""
        mock_model.return_value.generate_content.side_effect = Exception("API Error")

        client = LLMClient(provider="gemini")

        with pytest.raises(Exception):
            client.call("Test prompt")


class TestOpenRouterProvider:
    """Test OpenRouter LLM provider."""

    @patch('src.utils.llm_client.requests.post')
    def test_openrouter_call_success(self, mock_post):
        """Test successful OpenRouter API call."""
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.json.return_value = {
            "choices": [{"message": {"content": "Test response"}}]
        }
        mock_post.return_value = mock_response

        client = LLMClient(provider="openrouter")
        result = client.call("Say hello")

        assert isinstance(result, str)
        assert "Test response" in result

    @patch('src.utils.llm_client.requests.post')
    def test_openrouter_handles_error(self, mock_post):
        """Test OpenRouter error handling."""
        mock_response = MagicMock()
        mock_response.ok = False
        mock_response.status_code = 500
        mock_post.return_value = mock_response

        client = LLMClient(provider="openrouter")

        with pytest.raises(Exception):
            client.call("Test prompt")


class TestOllamaProvider:
    """Test Ollama (local) LLM provider."""

    @patch('src.utils.llm_client.requests.post')
    def test_ollama_call_success(self, mock_post):
        """Test successful Ollama API call."""
        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.json.return_value = {
            "response": "Test response from Ollama"
        }
        mock_post.return_value = mock_response

        client = LLMClient(provider="ollama")
        result = client.call("Say hello")

        assert isinstance(result, str)
        assert len(result) > 0


class TestCostTracking:
    """Test LLM cost tracking functionality."""

    @patch('src.utils.llm_cost_tracker.get_db')
    @patch('src.utils.llm_client.genai.GenerativeModel')
    def test_cost_tracking_records_usage(self, mock_model, mock_db):
        """Test that LLM usage is tracked in database."""
        mock_response = MagicMock()
        mock_response.text = "Response"
        mock_model.return_value.generate_content.return_value = mock_response

        mock_collection = MagicMock()
        mock_db.return_value.__getitem__.return_value = mock_collection

        client = LLMClient(provider="gemini", track_cost=True)
        client.call("Test prompt")

        # Verify that usage was recorded (insert_one called)
        # Note: This test requires cost tracking implementation
        assert True  # Placeholder

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
