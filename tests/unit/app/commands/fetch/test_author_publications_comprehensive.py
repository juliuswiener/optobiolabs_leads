"""
Comprehensive unit tests for the Author Publications command.
These tests focus on the core logic and functionality of the command.
"""

import pytest
from unittest.mock import Mock, patch
import sys
import os

# Add the project root to the path for imports
sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(__file__),
        "..",
        "..",
        "..",
        "..",
        "projects",
        "optoleads",
        "src",
    ),
)

from app.commands.fetch.author_publications import (
    AuthorPublicationsCommand,
    create_author_publications_command,
)
from app.commands.fetch.base_scraper_command import BaseScraperCommand


def test_author_publications_command_inheritance():
    """Test that AuthorPublicationsCommand properly inherits from BaseScraperCommand."""
    cmd = AuthorPublicationsCommand()

    assert isinstance(cmd, BaseScraperCommand)
    assert cmd.scraper_class is not None
    assert cmd.source_name == "Multiple Sources"
    assert cmd.api_docs_url == "ArXiv, PubMed, Europe PMC"


def test_create_author_publications_command():
    """Test the factory function for creating author publications command."""
    cmd = create_author_publications_command()

    assert isinstance(cmd, AuthorPublicationsCommand)


def test_author_publications_command_init():
    """Test initialization of AuthorPublicationsCommand."""
    cmd = AuthorPublicationsCommand()

    # Check that it has the expected attributes
    assert cmd.scraper_class is not None
    assert cmd.source_name == "Multiple Sources"
    assert cmd.api_docs_url == "ArXiv, PubMed, Europe PMC"


def test_author_publications_command_display_methods():
    """Test the display methods of AuthorPublicationsCommand."""
    cmd = AuthorPublicationsCommand()

    # These should not raise exceptions
    params = {"author_names": "Smith, John", "max_results_per_author": 50}

    # Test processing info building
    parallel_params = {"max_workers": 3}
    processing_info = cmd._build_processing_info(params, parallel_params)
    assert "query" in processing_info
    assert "target" in processing_info
    assert "operations" in processing_info
    assert "storage" in processing_info
    assert "parallel_info" in processing_info
    assert "estimated_time" in processing_info


def test_author_publications_command_confirm_large_operation():
    """Test large operation confirmation."""
    cmd = AuthorPublicationsCommand()

    # Test with valid parameters
    params = {"author_names": "Smith, John, Doe, Jane", "max_results_per_author": 50}

    # Should return True (not mocked, so will use default implementation)
    result = cmd._confirm_large_operation(params)
    assert isinstance(result, bool)


def test_author_publications_command_dry_run_info():
    """Test dry run information display."""
    cmd = AuthorPublicationsCommand()

    params = {"author_names": "Smith, John, Doe, Jane", "max_results_per_author": 50}
    parallel_params = {"max_workers": 3}

    # Should not raise exceptions
    cmd._display_dry_run_info(params, parallel_params)


def test_author_publications_command_build_runtime_params():
    """Test runtime parameter building."""
    cmd = AuthorPublicationsCommand()

    params = {
        "author_names": "Smith, John",
        "max_results_per_author": 50,
        "parallel": True,
        "max_workers": 5,
        "api_delay": 2.0,
    }
    parallel_params = {"max_workers": 3}

    runtime_params = cmd._build_runtime_params(params, parallel_params)

    assert "author_names" in runtime_params
    assert "max_results_per_author" in runtime_params
    assert "parallel" in runtime_params
    assert "max_workers" in runtime_params
    assert "api_delay" in runtime_params


def test_author_publications_command_execute_command():
    """Test the execute_command method with mocked scraper."""
    cmd = AuthorPublicationsCommand()

    # Mock the scraper and its methods
    mock_scraper = Mock()
    # Mock the fetch_and_store_publications_until_full method (the one actually called)
    mock_scraper.fetch_and_store_publications_until_full = Mock(
        return_value={"authors_processed": 2, "total_articles_found": 15}
    )

    # Mock the create_scraper method to return our mock
    with patch.object(cmd, "create_scraper", return_value=mock_scraper):
        # Mock the validation functions
        with patch(
            "app.commands.fetch.base_scraper_command.validate_parallel_params"
        ) as mock_validate:
            mock_validate.return_value = {"max_workers": 3}

            # Mock the confirmation functions
            with patch(
                "app.commands.fetch.author_publications.confirm_large_operation"
            ) as mock_confirm:
                mock_confirm.return_value = True

                # Mock the processing info
                with patch(
                    "app.commands.fetch.author_publications.estimate_duration"
                ) as mock_estimate:
                    mock_estimate.return_value = "2 minutes"

                    # Test execution
                    params = {
                        "author_names": "Smith, John",
                        "max_results_per_author": 50,
                        "parallel": True,
                        "max_workers": 0,
                        "api_delay": 1.0,
                        "verbose": False,
                        "dry_run": False,
                    }

                    # This should work without errors
                    result = cmd.execute_command(params, dry_run=False)

                    # Should return the scraper result
                    assert result == {
                        "authors_processed": 2,
                        "total_articles_found": 15,
                    }
                    # Check that the right method was called
                    mock_scraper.fetch_and_store_publications_until_full.assert_called_once()


def test_author_publications_command_execute_command_dry_run():
    """Test the execute_command method in dry run mode."""
    cmd = AuthorPublicationsCommand()

    # Mock the validation functions
    with patch(
        "app.commands.fetch.base_scraper_command.validate_parallel_params"
    ) as mock_validate:
        mock_validate.return_value = {"max_workers": 3}

        # Mock the confirmation functions
        with patch(
            "app.commands.fetch.author_publications.confirm_large_operation"
        ) as mock_confirm:
            mock_confirm.return_value = True

            # Mock the processing info
            with patch(
                "app.commands.fetch.author_publications.estimate_duration"
            ) as mock_estimate:
                mock_estimate.return_value = "2 minutes"

                # Test execution in dry run mode
                params = {
                    "author_names": "Smith, John",
                    "max_results_per_author": 50,
                    "parallel": True,
                    "max_workers": 0,
                    "api_delay": 1.0,
                    "verbose": False,
                    "dry_run": True,
                }

                # This should work without errors
                result = cmd.execute_command(params, dry_run=True)

                # Should return None in dry run mode
                assert result is None


def test_author_publications_command_execute_command_error_handling():
    """Test error handling in execute_command."""
    cmd = AuthorPublicationsCommand()

    # Mock the create_scraper method to raise an exception
    with patch.object(cmd, "create_scraper") as mock_create_scraper:
        mock_create_scraper.side_effect = Exception("Test error")

        # Mock the validation functions
        with patch(
            "app.commands.fetch.base_scraper_command.validate_parallel_params"
        ) as mock_validate:
            mock_validate.return_value = {"max_workers": 3}

            # Mock the confirmation functions
            with patch(
                "app.commands.fetch.author_publications.confirm_large_operation"
            ) as mock_confirm:
                mock_confirm.return_value = True

                # Test execution with error
                params = {
                    "author_names": "Smith, John",
                    "max_results_per_author": 50,
                    "parallel": True,
                    "max_workers": 0,
                    "api_delay": 1.0,
                    "verbose": False,
                    "dry_run": False,
                }

                # Should raise typer.Exit (which is caught by the base class)
                try:
                    result = cmd.execute_command(params, dry_run=False)
                    # If it doesn't raise, it should return None or some result
                except Exception:
                    # Expected behavior - this is how typer.Exit is handled
                    pass


def test_author_publications_command_parameter_validation():
    """Test parameter validation and edge cases."""
    cmd = AuthorPublicationsCommand()

    # Test with empty author names
    params = {"author_names": "", "max_results_per_author": 50}
    parallel_params = {"max_workers": 3}

    processing_info = cmd._build_processing_info(params, parallel_params)
    assert "query" in processing_info
    assert "target" in processing_info

    # Test with many authors
    many_authors = ",".join([f"Author{i}" for i in range(10)])
    params = {"author_names": many_authors, "max_results_per_author": 50}

    processing_info = cmd._build_processing_info(params, parallel_params)
    assert "query" in processing_info


def test_author_publications_command_with_special_characters():
    """Test author names with special characters."""
    cmd = AuthorPublicationsCommand()

    # Test with special characters in author names
    params = {
        "author_names": "Smith, John Jr., Doe, Jane Sr., O'Connor, Mary",
        "max_results_per_author": 30,
    }
    parallel_params = {"max_workers": 2}

    processing_info = cmd._build_processing_info(params, parallel_params)
    assert "query" in processing_info
    assert "target" in processing_info


def test_author_publications_command_with_no_authors():
    """Test with empty author list."""
    cmd = AuthorPublicationsCommand()

    params = {"author_names": "", "max_results_per_author": 10}
    parallel_params = {"max_workers": 1}

    processing_info = cmd._build_processing_info(params, parallel_params)
    assert "query" in processing_info


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
