"""
Unit tests for the PubMed fetch command.
"""

import pytest
from typer.testing import CliRunner
from unittest.mock import patch, MagicMock

from app.commands.fetch.pubmed import fetch_papers_pubmed


def test_pubmed_command_help():
    """Test that the PubMed command help works."""
    runner = CliRunner()

    # Test help command
    result = runner.invoke(fetch_papers_pubmed, ["--help"])
    assert result.exit_code == 0
    assert "Fetch papers from PubMed" in result.output


@patch("app.commands.fetch.pubmed.PubMedScraper")
def test_pubmed_command_execution(mock_scraper_class):
    """Test that the PubMed command executes correctly."""
    # Setup mock
    mock_scraper_instance = MagicMock()
    mock_scraper_class.return_value = mock_scraper_instance
    mock_scraper_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 15,
        "articles_stored": 12,
        "duplicates_skipped": 3,
    }

    runner = CliRunner()

    # Test basic execution
    result = runner.invoke(
        fetch_papers_pubmed, ["--query", "cancer research", "--max-results", "30"]
    )

    assert result.exit_code == 0
    # Verify the scraper was called with correct parameters
    mock_scraper_class.assert_called_once()
    call_args = mock_scraper_class.call_args[1]["runtime_params"]
    assert call_args["query"] == "cancer research"
    assert call_args["max_results"] == 30


@patch("app.commands.fetch.pubmed.PubMedScraper")
def test_pubmed_command_with_filters(mock_scraper_class):
    """Test PubMed command with date range and MeSH terms filters."""
    mock_scraper_instance = MagicMock()
    mock_scraper_class.return_value = mock_scraper_instance
    mock_scraper_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 8,
        "articles_stored": 8,
    }

    runner = CliRunner()

    result = runner.invoke(
        fetch_papers_pubmed,
        [
            "--query",
            "diabetes",
            "--max-results",
            "15",
            "--date-range",
            "2020:2023",
            "--mesh-terms",
            "diabetes mellitus, type 2,insulin",
        ],
    )

    assert result.exit_code == 0
    call_args = mock_scraper_class.call_args[1]["runtime_params"]
    assert call_args["date_range"] == "2020:2023"
    assert call_args["mesh_terms"] == ["diabetes mellitus", "type 2", "insulin"]


@patch("app.commands.fetch.pubmed.PubMedScraper")
def test_pubmed_command_dry_run(mock_scraper_class):
    """Test PubMed command with dry-run option."""
    mock_scraper_instance = MagicMock()
    mock_scraper_class.return_value = mock_scraper_instance

    runner = CliRunner()

    result = runner.invoke(
        fetch_papers_pubmed,
        ["--query", "test query", "--max-results", "10", "--dry-run"],
    )

    # Dry run should not call the scraper
    mock_scraper_class.assert_not_called()
    assert result.exit_code == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
