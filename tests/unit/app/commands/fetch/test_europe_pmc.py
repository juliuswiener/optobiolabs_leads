"""
Unit tests for the Europe PMC fetch command.
"""

import pytest
from typer.testing import CliRunner
from unittest.mock import patch, MagicMock

from app.commands.fetch.europe_pmc import fetch_papers_europepmc


def test_europe_pmc_command_help():
    """Test that the Europe PMC command help works."""
    runner = CliRunner()

    # Test help command
    result = runner.invoke(fetch_papers_europepmc, ["--help"])
    assert result.exit_code == 0
    assert "Fetch papers from Europe PMC" in result.output


@patch("app.commands.fetch.europe_pmc.EuropePMCScraper")
def test_europe_pmc_command_execution(mock_scraper_class):
    """Test that the Europe PMC command executes correctly."""
    # Setup mock
    mock_scraper_instance = MagicMock()
    mock_scraper_class.return_value = mock_scraper_instance
    mock_scraper_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 12,
        "articles_stored": 10,
        "duplicates_skipped": 2,
    }

    runner = CliRunner()

    # Test basic execution
    result = runner.invoke(
        fetch_papers_europepmc,
        ["--query", "biomedical research", "--max-results", "25"],
    )

    assert result.exit_code == 0
    # Verify the scraper was called with correct parameters
    mock_scraper_class.assert_called_once()
    call_args = mock_scraper_class.call_args[1]["runtime_params"]
    assert call_args["query"] == "biomedical research"
    assert call_args["max_results"] == 25


@patch("app.commands.fetch.europe_pmc.EuropePMCScraper")
def test_europe_pmc_command_with_category(mock_scraper_class):
    """Test Europe PMC command with category filter."""
    mock_scraper_instance = MagicMock()
    mock_scraper_class.return_value = mock_scraper_instance
    mock_scraper_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 6,
        "articles_stored": 6,
    }

    runner = CliRunner()

    result = runner.invoke(
        fetch_papers_europepmc,
        [
            "--query",
            "cardiology",
            "--max-results",
            "15",
            "--category",
            "cardiovascular",
        ],
    )

    assert result.exit_code == 0
    call_args = mock_scraper_class.call_args[1]["runtime_params"]
    assert call_args["category"] == "cardiovascular"


@patch("app.commands.fetch.europe_pmc.EuropePMCScraper")
def test_europe_pmc_command_with_age_filter(mock_scraper_class):
    """Test Europe PMC command with max age filter."""
    mock_scraper_instance = MagicMock()
    mock_scraper_class.return_value = mock_scraper_instance
    mock_scraper_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 8,
        "articles_stored": 8,
    }

    runner = CliRunner()

    result = runner.invoke(
        fetch_papers_europepmc,
        ["--query", "genetics", "--max-results", "20", "--max-age-months", "12"],
    )

    assert result.exit_code == 0
    call_args = mock_scraper_class.call_args[1]["runtime_params"]
    assert call_args["max_age_months"] == 12


@patch("app.commands.fetch.europe_pmc.EuropePMCScraper")
def test_europe_pmc_command_dry_run(mock_scraper_class):
    """Test Europe PMC command with dry-run option."""
    mock_scraper_instance = MagicMock()
    mock_scraper_class.return_value = mock_scraper_instance

    runner = CliRunner()

    result = runner.invoke(
        fetch_papers_europepmc,
        ["--query", "test query", "--max-results", "10", "--dry-run"],
    )

    # Dry run should not call the scraper
    mock_scraper_class.assert_not_called()
    assert result.exit_code == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
