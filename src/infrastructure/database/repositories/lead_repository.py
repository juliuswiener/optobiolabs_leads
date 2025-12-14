"""
Lead repository implementation using the repository pattern.
"""

from typing import List, Optional
from core.interfaces.repository import MongoRepository
from core.entities.lead import Lead


class LeadRepository(MongoRepository[Lead]):
    """
    Repository for Lead entities.
    """

    def __init__(self):
        """Initialize the LeadRepository."""
        super().__init__("researchers")

    def find_by_email(self, email: str) -> Optional[Lead]:
        """
        Find a lead by email.

        Args:
            email: Email to search for

        Returns:
            Lead entity or None if not found
        """
        return self.find_one({"email": email})

    def find_by_name(self, name: str) -> List[Lead]:
        """
        Find leads by name.

        Args:
            name: Name to search for

        Returns:
            List of leads with matching name
        """
        return self.find_many({"name": name})

    def find_by_organization(self, org_name: str) -> List[Lead]:
        """
        Find leads by organization.

        Args:
            org_name: Organization name to search for

        Returns:
            List of leads with matching organization
        """
        return self.find_many({"organization": org_name})

    def find_by_status(self, status: str) -> List[Lead]:
        """
        Find leads by status.

        Args:
            status: Status to filter by

        Returns:
            List of leads with matching status
        """
        return self.find_many({"status": status})

    def update_status(self, lead_id: str, status: str) -> bool:
        """
        Update the status of a lead.

        Args:
            lead_id: ID of the lead to update
            status: New status value

        Returns:
            True if update was successful, False otherwise
        """
        return self.update(lead_id, {"status": status})

    def update_organization(self, lead_id: str, org_name: str) -> bool:
        """
        Update the organization of a lead.

        Args:
            lead_id: ID of the lead to update
            org_name: New organization name

        Returns:
            True if update was successful, False otherwise
        """
        return self.update(lead_id, {"organization": org_name})
