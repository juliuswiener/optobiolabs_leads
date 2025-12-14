"""
Unit tests for the Author Publications fetch command.
"""

import pytest
from typer.testing import CliRunner
from unittest.mock import patch, MagicMock

from app.commands.fetch.author_publications import fetch_publications_for_authors


def test_author_publications_command_help():
    """Test that the Author Publications command help works."""
    runner = CliRunner()

    # Test help command
    result = runner.invoke(fetch_publications_for_authors, ["--help"])
    assert result.exit_code == 0
    assert "Fetch publications for known authors" in result.output


@patch("app.commands.fetch.author_publications.AuthorPublicationsScraper")
def test_author_publications_command_execution(mock_scraper_class):
    """Test that the Author Publications command executes correctly."""
    # Setup mock
    mock_scraper_instance = MagicMock()
    mock_scraper_class.return_value = mock_scraper_instance
    mock_scraper_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 25,
        "articles_stored": 20,
        "duplicates_skipped": 5,
    }

    runner = CliRunner()

    # Test basic execution
    result = runner.invoke(
        fetch_publications_for_authors,
        ["--author-names", "John Smith,Jane Doe", "--max-results-per-author", "10"],
    )

    assert result.exit_code == 0
    # Verify the scraper was called with correct parameters
    mock_scraper_class.assert_called_once()
    call_args = mock_scraper_class.call_args[1]["runtime_params"]
    assert call_args["author_names"] == "John Smith,Jane Doe"
    assert call_args["max_results_per_author"] == 10


@patch("app.commands.fetch.author_publications.AuthorPublicationsScraper")
def test_author_publications_command_multiple_authors(mock_scraper_class):
    """Test Author Publications command with multiple authors."""
    mock_scraper_instance = MagicMock()
    mock_scraper_class.return_value = mock_scraper_instance
    mock_scraper_instance.fetch_and_store_publications.return_value = {
        "articles_processed": 30,
        "articles_stored": 25,
    }

    runner = CliRunner()

    result = runner.invoke(
        fetch_publications_for_authors,
        [
            "--author-names",
            "Albert Einstein,Isaac Newton,Niels Bohr",
            "--max-results-per-author",
            "15",
        ],
    )

    assert result.exit_code == 0
    call_args = mock_scraper_class.call_args[1]["runtime_params"]
    assert call_args["author_names"] == "Albert Einstein,Isaac Newton,Niels Bohr"
    assert call_args["max_results_per_author"] == 15


@patch("app.commands.fetch.author_publications.AuthorPublicationsScraper")
def test_author_publications_command_dry_run(mock_scraper_class):
    """Test Author Publications command with dry-run option."""
    mock_scraper_instance = MagicMock()
    mock_scraper_class.return_value = mock_scraper_instance

    runner = CliRunner()

    result = runner.invoke(
        fetch_publications_for_authors,
        ["--author-names", "Test Author", "--max-results-per-author", "5", "--dry-run"],
    )

    # Dry run should not call the scraper
    mock_scraper_class.assert_not_called()
    assert result.exit_code == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
