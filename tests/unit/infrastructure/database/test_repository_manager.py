"""
Unit tests for RepositoryManager.
"""

import pytest
from infrastructure.database.repository_manager import RepositoryManager
from infrastructure.database.repositories.candidate_repository import (
    CandidateRepository,
)
from infrastructure.database.repositories.article_repository import ArticleRepository
from infrastructure.database.repositories.lead_repository import LeadRepository
from infrastructure.database.repositories.researcher_repository import (
    ResearcherRepository,
)
from infrastructure.database.repositories.organization_repository import (
    OrganizationRepository,
)


def test_repository_manager_singleton():
    """Test that RepositoryManager is a singleton."""
    manager1 = RepositoryManager()
    manager2 = RepositoryManager()

    assert manager1 is manager2


def test_repository_manager_get_repository():
    """Test getting repositories by type."""
    manager = RepositoryManager()

    # Test getting different repository types
    candidate_repo = manager.get_repository("candidate")
    article_repo = manager.get_repository("article")
    lead_repo = manager.get_repository("lead")
    researcher_repo = manager.get_repository("researcher")
    organization_repo = manager.get_repository("organization")

    assert isinstance(candidate_repo, CandidateRepository)
    assert isinstance(article_repo, ArticleRepository)
    assert isinstance(lead_repo, LeadRepository)
    assert isinstance(researcher_repo, ResearcherRepository)
    assert isinstance(organization_repo, OrganizationRepository)


def test_repository_manager_get_repository_invalid():
    """Test getting invalid repository type raises error."""
    manager = RepositoryManager()

    with pytest.raises(ValueError, match="Unknown repository type"):
        manager.get_repository("invalid_type")


def test_repository_manager_get_specific_repositories():
    """Test getting specific repository methods."""
    manager = RepositoryManager()

    candidate_repo = manager.get_candidate_repository()
    article_repo = manager.get_article_repository()
    lead_repo = manager.get_lead_repository()
    researcher_repo = manager.get_researcher_repository()
    organization_repo = manager.get_organization_repository()

    assert isinstance(candidate_repo, CandidateRepository)
    assert isinstance(article_repo, ArticleRepository)
    assert isinstance(lead_repo, LeadRepository)
    assert isinstance(researcher_repo, ResearcherRepository)
    assert isinstance(organization_repo, OrganizationRepository)


def test_repository_manager_repository_caching():
    """Test that repositories are cached and reused."""
    manager = RepositoryManager()

    repo1 = manager.get_repository("candidate")
    repo2 = manager.get_repository("candidate")

    assert repo1 is repo2  # Should be the same instance due to caching
