"""
Unit tests for the All Sources fetch command.
"""

import pytest
from typer.testing import CliRunner
from unittest.mock import patch, MagicMock

from app.commands.fetch.all_sources import fetch_papers_all


def test_all_sources_command_help():
    """Test that the All Sources command help works."""
    runner = CliRunner()

    # Test help command
    result = runner.invoke(fetch_papers_all, ["--help"])
    assert result.exit_code == 0
    assert "Fetch papers from all sources" in result.output


@patch("app.commands.fetch.all_sources.ArxivScraper")
@patch("app.commands.fetch.all_sources.PubMedScraper")
@patch("app.commands.fetch.all_sources.EuropePMCScraper")
def test_all_sources_command_execution(mock_europe_pmc, mock_pubmed, mock_arxiv):
    """Test that the All Sources command executes correctly."""
    # Setup mocks
    mock_arxiv_instance = MagicMock()
    mock_pubmed_instance = MagicMock()
    mock_europe_pmc_instance = MagicMock()

    mock_arxiv.return_value = mock_arxiv_instance
    mock_pubmed.return_value = mock_pubmed_instance
    mock_europe_pmc.return_value = mock_europe_pmc_instance

    mock_arxiv_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 10,
        "articles_stored": 8,
        "duplicates_skipped": 2,
    }
    mock_pubmed_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 15,
        "articles_stored": 12,
        "duplicates_skipped": 3,
    }
    mock_europe_pmc_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 12,
        "articles_stored": 10,
        "duplicates_skipped": 2,
    }

    runner = CliRunner()

    # Test basic execution
    result = runner.invoke(
        fetch_papers_all, ["--query", "machine learning", "--max-results", "50"]
    )

    assert result.exit_code == 0
    # Verify all scrapers were called
    mock_arxiv.assert_called_once()
    mock_pubmed.assert_called_once()
    mock_europe_pmc.assert_called_once()


@patch("app.commands.fetch.all_sources.ArxivScraper")
@patch("app.commands.fetch.all_sources.PubMedScraper")
@patch("app.commands.fetch.all_sources.EuropePMCScraper")
def test_all_sources_command_with_age_filter(mock_europe_pmc, mock_pubmed, mock_arxiv):
    """Test All Sources command with max age filter."""
    # Setup mocks
    mock_arxiv_instance = MagicMock()
    mock_pubmed_instance = MagicMock()
    mock_europe_pmc_instance = MagicMock()

    mock_arxiv.return_value = mock_arxiv_instance
    mock_pubmed.return_value = mock_pubmed_instance
    mock_europe_pmc.return_value = mock_europe_pmc_instance

    mock_arxiv_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 5,
        "articles_stored": 5,
    }
    mock_pubmed_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 8,
        "articles_stored": 8,
    }
    mock_europe_pmc_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 6,
        "articles_stored": 6,
    }

    runner = CliRunner()

    result = runner.invoke(
        fetch_papers_all,
        [
            "--query",
            "biomedical research",
            "--max-results",
            "20",
            "--max-age-months",
            "6",
        ],
    )

    assert result.exit_code == 0
    # Verify all scrapers were called with the age filter
    call_args = mock_pubmed.call_args[1]["runtime_params"]
    assert call_args["max_age_months"] == 6
    call_args = mock_europe_pmc.call_args[1]["runtime_params"]
    assert call_args["max_age_months"] == 6


@patch("app.commands.fetch.all_sources.ArxivScraper")
@patch("app.commands.fetch.all_sources.PubMedScraper")
@patch("app.commands.fetch.all_sources.EuropePMCScraper")
def test_all_sources_command_dry_run(mock_europe_pmc, mock_pubmed, mock_arxiv):
    """Test All Sources command with dry-run option."""
    # Setup mocks
    mock_arxiv_instance = MagicMock()
    mock_pubmed_instance = MagicMock()
    mock_europe_pmc_instance = MagicMock()

    mock_arxiv.return_value = mock_arxiv_instance
    mock_pubmed.return_value = mock_pubmed_instance
    mock_europe_pmc.return_value = mock_europe_pmc_instance

    runner = CliRunner()

    result = runner.invoke(
        fetch_papers_all, ["--query", "test query", "--max-results", "10", "--dry-run"]
    )

    # Dry run should not call the scrapers
    mock_arxiv.assert_not_called()
    mock_pubmed.assert_not_called()
    mock_europe_pmc.assert_not_called()
    assert result.exit_code == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
