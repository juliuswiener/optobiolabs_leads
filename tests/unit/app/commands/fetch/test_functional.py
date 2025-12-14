"""
Functional tests for fetch command logic.
"""

import sys
import os

# Add the src directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../../src"))


def test_fetch_commands_exist_and_import():
    """Test that all fetch commands can be imported and exist."""
    try:
        from app.commands.fetch.arxiv import arxiv_command, ArxivCommand
        from app.commands.fetch.pubmed import pubmed_command, PubMedCommand
        from app.commands.fetch.europe_pmc import europe_pmc_command, EuropePMCCommand
        from app.commands.fetch.all_sources import (
            all_sources_command,
            AllSourcesCommand,
        )
        from app.commands.fetch.author_publications import (
            author_publications_command,
            AuthorPublicationsCommand,
        )

        # All should be callable
        assert callable(arxiv_command)
        assert callable(pubmed_command)
        assert callable(europe_pmc_command)
        assert callable(all_sources_command)
        assert callable(author_publications_command)

        # All should be classes
        assert isinstance(ArxivCommand(), ArxivCommand)
        assert isinstance(PubMedCommand(), PubMedCommand)
        assert isinstance(EuropePMCCommand(), EuropePMCCommand)
        assert isinstance(AllSourcesCommand(), AllSourcesCommand)
        assert isinstance(AuthorPublicationsCommand(), AuthorPublicationsCommand)

        print("✅ All fetch commands imported and instantiated successfully")
        return True

    except Exception as e:
        print(f"❌ Error importing fetch commands: {e}")
        return False


def test_command_structure():
    """Test that commands have expected structure."""
    try:
        from app.commands.fetch.arxiv import ArxivCommand
        from app.commands.fetch.pubmed import PubMedCommand
        from app.commands.fetch.europe_pmc import EuropePMCCommand
        from app.commands.fetch.all_sources import AllSourcesCommand
        from app.commands.fetch.author_publications import AuthorPublicationsCommand

        # Test that all commands inherit from BaseScraperCommand
        from app.commands.fetch.base_scraper_command import BaseScraperCommand

        arxiv_cmd = ArxivCommand()
        pubmed_cmd = PubMedCommand()
        europe_pmc_cmd = EuropePMCCommand()
        all_sources_cmd = AllSourcesCommand()
        author_publications_cmd = AuthorPublicationsCommand()

        # All should be instances of BaseScraperCommand
        assert isinstance(arxiv_cmd, BaseScraperCommand)
        assert isinstance(pubmed_cmd, BaseScraperCommand)
        assert isinstance(europe_pmc_cmd, BaseScraperCommand)
        assert isinstance(all_sources_cmd, BaseScraperCommand)
        assert isinstance(author_publications_cmd, BaseScraperCommand)

        print("✅ All commands properly inherit from BaseScraperCommand")
        return True

    except Exception as e:
        print(f"❌ Error testing command structure: {e}")
        return False


def test_command_functionality():
    """Test that commands have expected methods."""
    try:
        from app.commands.fetch.arxiv import ArxivCommand
        from app.commands.fetch.pubmed import PubMedCommand
        from app.commands.fetch.europe_pmc import EuropePMCCommand
        from app.commands.fetch.all_sources import AllSourcesCommand
        from app.commands.fetch.author_publications import AuthorPublicationsCommand

        # Test that commands have expected methods
        arxiv_cmd = ArxivCommand()
        pubmed_cmd = PubMedCommand()
        europe_pmc_cmd = EuropePMCCommand()
        all_sources_cmd = AllSourcesCommand()
        author_publications_cmd = AuthorPublicationsCommand()

        # Test that they have the expected methods
        methods_to_check = [
            "_display_command_header",
            "_display_data_source",
            "_build_processing_info",
            "_confirm_large_operation",
            "_display_dry_run_info",
            "_build_runtime_params",
            "_display_results",
            "execute_command",
        ]

        for method in methods_to_check:
            assert hasattr(arxiv_cmd, method), f"ArxivCommand missing method: {method}"
            assert hasattr(
                pubmed_cmd, method
            ), f"PubMedCommand missing method: {method}"
            assert hasattr(
                europe_pmc_cmd, method
            ), f"EuropePMCCommand missing method: {method}"
            assert hasattr(
                all_sources_cmd, method
            ), f"AllSourcesCommand missing method: {method}"
            assert hasattr(
                author_publications_cmd, method
            ), f"AuthorPublicationsCommand missing method: {method}"

        print("✅ All commands have expected methods")
        return True

    except Exception as e:
        print(f"❌ Error testing command functionality: {e}")
        return False


if __name__ == "__main__":
    print("Testing fetch command functionality...")

    success1 = test_fetch_commands_exist_and_import()
    success2 = test_command_structure()
    success3 = test_command_functionality()

    if success1 and success2 and success3:
        print("\n🎉 All tests passed!")
        sys.exit(0)
    else:
        print("\n❌ Some tests failed!")
        sys.exit(1)
