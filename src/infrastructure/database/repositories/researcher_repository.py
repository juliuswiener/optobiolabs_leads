"""
Researcher repository implementation using the repository pattern.
"""

from typing import List, Optional
from core.interfaces.repository import MongoRepository
from core.entities.researcher import Researcher


class ResearcherRepository(MongoRepository[Researcher]):
    """
    Repository for Researcher entities.
    """

    def __init__(self):
        """Initialize the ResearcherRepository."""
        super().__init__("researchers")

    async def find_by_name(self, name: str) -> Optional[Researcher]:
        """
        Find a researcher by name.

        Args:
            name: Name to search for

        Returns:
            Researcher entity or None if not found
        """
        return await self.find_one({"name": name})

    async def find_by_affiliation(self, affiliation: str) -> List[Researcher]:
        """
        Find researchers by affiliation.

        Args:
            affiliation: Affiliation to search for

        Returns:
            List of researchers with the affiliation
        """
        return await self.find_many({"affiliation": affiliation})

    async def find_by_status(
        self, status: str, limit: int = 100
    ) -> List[Researcher]:
        """
        Find researchers by status.

        Args:
            status: Status to filter by
            limit: Maximum number of results to return

        Returns:
            List of researchers with the specified status
        """
        return await self.find_many({"status": status}, limit=limit)
