"""
Integration tests for repository pattern to verify data consistency.
"""

import pytest

from infrastructure.database.repository_manager import RepositoryManager
from infrastructure.database.repositories.candidate_repository import (
    CandidateRepository,
)
from infrastructure.database.repositories.article_repository import ArticleRepository
from infrastructure.database.repositories.lead_repository import LeadRepository
from infrastructure.database.repositories.organization_repository import (
    OrganizationRepository,
)
from infrastructure.database.repositories.researcher_repository import (
    ResearcherRepository,
)


@pytest.fixture
def repository_manager():
    """Create a repository manager instance."""
    return RepositoryManager()


def test_repository_manager_integration(repository_manager):
    """Test that repository manager works correctly with all repository types."""
    # Test getting all repository types
    candidate_repo = repository_manager.get_candidate_repository()
    article_repo = repository_manager.get_article_repository()
    lead_repo = repository_manager.get_lead_repository()
    organization_repo = repository_manager.get_organization_repository()
    researcher_repo = repository_manager.get_researcher_repository()

    # Verify they are the correct types
    assert isinstance(candidate_repo, CandidateRepository)
    assert isinstance(article_repo, ArticleRepository)
    assert isinstance(lead_repo, LeadRepository)
    assert isinstance(organization_repo, OrganizationRepository)
    assert isinstance(researcher_repo, ResearcherRepository)

    # Test that they are cached (same instances)
    candidate_repo2 = repository_manager.get_candidate_repository()
    assert candidate_repo is candidate_repo2


def test_candidate_repository_integration(repository_manager):
    """Test candidate repository integration with MongoDB."""
    # This test would require a real database connection
    # For now, we'll test the structure and method signatures

    candidate_repo = repository_manager.get_candidate_repository()

    # Check that all expected methods exist
    assert hasattr(candidate_repo, "find_one")
    assert hasattr(candidate_repo, "find_many")
    assert hasattr(candidate_repo, "save")
    assert hasattr(candidate_repo, "update")
    assert hasattr(candidate_repo, "delete")
    assert hasattr(candidate_repo, "find_by_status")
    assert hasattr(candidate_repo, "find_by_url")
    assert hasattr(candidate_repo, "find_pending")
    assert hasattr(candidate_repo, "find_by_candidate_id")
    assert hasattr(candidate_repo, "update_status")
    assert hasattr(candidate_repo, "update_status_details")
    assert hasattr(candidate_repo, "update_status_with_details")


def test_article_repository_integration(repository_manager):
    """Test article repository integration with MongoDB."""
    article_repo = repository_manager.get_article_repository()

    # Check that all expected methods exist
    assert hasattr(article_repo, "find_one")
    assert hasattr(article_repo, "find_many")
    assert hasattr(article_repo, "save")
    assert hasattr(article_repo, "update")
    assert hasattr(article_repo, "delete")
    assert hasattr(article_repo, "find_by_title")
    assert hasattr(article_repo, "find_by_author")
    assert hasattr(article_repo, "find_by_source")


def test_lead_repository_integration(repository_manager):
    """Test lead repository integration with MongoDB."""
    lead_repo = repository_manager.get_lead_repository()

    # Check that all expected methods exist
    assert hasattr(lead_repo, "find_one")
    assert hasattr(lead_repo, "find_many")
    assert hasattr(lead_repo, "save")
    assert hasattr(lead_repo, "update")
    assert hasattr(lead_repo, "delete")
    assert hasattr(lead_repo, "find_by_email")
    assert hasattr(lead_repo, "find_by_name")
    assert hasattr(lead_repo, "find_by_organization")
    assert hasattr(lead_repo, "find_by_status")
    assert hasattr(lead_repo, "update_status")
    assert hasattr(lead_repo, "update_organization")


def test_organization_repository_integration(repository_manager):
    """Test organization repository integration with MongoDB."""
    organization_repo = repository_manager.get_organization_repository()

    # Check that all expected methods exist
    assert hasattr(organization_repo, "find_one")
    assert hasattr(organization_repo, "find_many")
    assert hasattr(organization_repo, "save")
    assert hasattr(organization_repo, "update")
    assert hasattr(organization_repo, "delete")
    assert hasattr(organization_repo, "find_by_ror_id")
    assert hasattr(organization_repo, "find_by_name")
    assert hasattr(organization_repo, "find_by_name_fuzzy")
    assert hasattr(organization_repo, "find_all")
    assert hasattr(organization_repo, "find_by_type")


def test_researcher_repository_integration(repository_manager):
    """Test researcher repository integration with MongoDB."""
    researcher_repo = repository_manager.get_researcher_repository()

    # Check that all expected methods exist
    assert hasattr(researcher_repo, "find_one")
    assert hasattr(researcher_repo, "find_many")
    assert hasattr(researcher_repo, "save")
    assert hasattr(researcher_repo, "update")
    assert hasattr(researcher_repo, "delete")
    assert hasattr(researcher_repo, "find_by_name")
    assert hasattr(researcher_repo, "find_by_affiliation")
    assert hasattr(researcher_repo, "find_by_pipeline_status")


def test_repository_consistency(repository_manager):
    """Test that repositories maintain consistency in their interface."""
    # Get all repositories
    repos = [
        repository_manager.get_candidate_repository(),
        repository_manager.get_article_repository(),
        repository_manager.get_lead_repository(),
        repository_manager.get_organization_repository(),
        repository_manager.get_researcher_repository(),
    ]

    # All should have the same base methods
    base_methods = ["find_one", "find_many", "save", "update", "delete"]

    for repo in repos:
        for method in base_methods:
            assert hasattr(
                repo, method
            ), f"Repository {type(repo).__name__} missing method {method}"


def test_repository_caching_consistency(repository_manager):
    """Test that repository caching works correctly."""
    # Get the same repository multiple times
    repo1 = repository_manager.get_repository("candidate")
    repo2 = repository_manager.get_repository("candidate")
    repo3 = repository_manager.get_candidate_repository()

    # All should be the same instance
    assert repo1 is repo2
    assert repo2 is repo3


def test_repository_collection_names():
    """Test that repositories use correct collection names."""
    repo_manager = RepositoryManager()

    candidate_repo = repo_manager.get_candidate_repository()
    article_repo = repo_manager.get_article_repository()
    lead_repo = repo_manager.get_lead_repository()
    organization_repo = repo_manager.get_organization_repository()
    researcher_repo = repo_manager.get_researcher_repository()

    assert candidate_repo.collection_name == "candidate_urls"
    assert article_repo.collection_name == "articles"
    assert lead_repo.collection_name == "leads"
    assert organization_repo.collection_name == "organizations"
    assert researcher_repo.collection_name == "researchers"
