"""
Repository manager for providing access to different repository instances.
"""

from typing import Dict, Any
from infrastructure.database.repositories.lead_repository import LeadRepository
from infrastructure.database.repositories.article_repository import ArticleRepository
from infrastructure.database.repositories.candidate_repository import (
    CandidateRepository,
)
from infrastructure.database.repositories.researcher_repository import (
    ResearcherRepository,
)
from infrastructure.database.repositories.organization_repository import (
    OrganizationRepository,
)
from infrastructure.database.repositories.personnel_repository import (
    PersonnelRepository,
)


class RepositoryManager:
    """
    Singleton manager for repository instances.
    """

    _instance = None
    _repositories: Dict[str, Any] = {}

    def __new__(cls):
        """Ensure only one instance exists."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def get_repository(self, repo_type: str) -> Any:
        """
        Get a repository instance by type.

        Args:
            repo_type: Type of repository to get

        Returns:
            Repository instance
        """
        if repo_type not in self._repositories:
            if repo_type == "lead":
                self._repositories[repo_type] = LeadRepository()
            elif repo_type == "article":
                self._repositories[repo_type] = ArticleRepository()
            elif repo_type == "candidate":
                self._repositories[repo_type] = CandidateRepository()
            elif repo_type == "researcher":
                self._repositories[repo_type] = ResearcherRepository()
            elif repo_type == "organization":
                self._repositories[repo_type] = OrganizationRepository()
            elif repo_type == "personnel":
                self._repositories[repo_type] = PersonnelRepository()
            else:
                raise ValueError(f"Unknown repository type: {repo_type}")

        return self._repositories[repo_type]

    def get_lead_repository(self) -> LeadRepository:
        """Get the LeadRepository instance."""
        return self.get_repository("lead")

    def get_article_repository(self) -> ArticleRepository:
        """Get the ArticleRepository instance."""
        return self.get_repository("article")

    def get_candidate_repository(self) -> CandidateRepository:
        """Get the CandidateRepository instance."""
        return self.get_repository("candidate")

    def get_researcher_repository(self) -> ResearcherRepository:
        """Get the ResearcherRepository instance."""
        return self.get_repository("researcher")

    def get_organization_repository(self) -> OrganizationRepository:
        """Get the OrganizationRepository instance."""
        return self.get_repository("organization")

    def get_personnel_repository(self) -> PersonnelRepository:
        """Get the PersonnelRepository instance."""
        return self.get_repository("personnel")
