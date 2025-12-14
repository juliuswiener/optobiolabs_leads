"""
Organization repository implementation using the repository pattern.
"""

from typing import List, Optional
from core.interfaces.repository import MongoRepository
from core.entities.organization import Organization


class OrganizationRepository(MongoRepository[Organization]):
    """
    Repository for Organization entities.
    """

    def __init__(self):
        """Initialize the OrganizationRepository."""
        super().__init__("organizations")

    async def find_by_ror_id(self, ror_id: str) -> Optional[Organization]:
        """
        Find an organization by ROR identifier.

        Args:
            ror_id: ROR identifier to search for

        Returns:
            Organization entity or None if not found
        """
        return await self.find_one({"ror_id": ror_id})

    async def find_by_name(self, name: str) -> Optional[Organization]:
        """
        Find an organization by name.

        Args:
            name: Name to search for

        Returns:
            Organization entity or None if not found
        """
        return await self.find_one({"name": name})

    async def find_by_name_fuzzy(self, name: str) -> List[Organization]:
        """
        Find organizations with similar names.

        Args:
            name: Name to search for

        Returns:
            List of organizations with similar names
        """
        # MongoDB text search or regex
        filter = {
            "$or": [
                {"name": {"$regex": name, "$options": "i"}},
                {"name_variations": {"$regex": name, "$options": "i"}},
            ]
        }
        return await self.find_many(filter)

    async def find_all(self, limit: int = 100) -> List[Organization]:
        """
        Find all organizations.

        Args:
            limit: Maximum number of results to return

        Returns:
            List of all organizations
        """
        return await self.find_many({}, limit=limit)

    async def find_by_type(self, org_type: str, limit: int = 100) -> List[Organization]:
        """
        Find organizations by type.

        Args:
            org_type: Organization type to filter by
            limit: Maximum number of results to return

        Returns:
            List of organizations with the specified type
        """
        return await self.find_many({"type": org_type}, limit=limit)
