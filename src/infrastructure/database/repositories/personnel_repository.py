"""
Personnel repository implementation using the repository pattern.
"""

from typing import List, Optional
from core.interfaces.repository import MongoRepository
from core.entities.personnel import PersonDetail


class PersonnelRepository(MongoRepository[PersonDetail]):
    """
    Repository for Personnel entities.
    """

    def __init__(self):
        """Initialize the PersonnelRepository."""
        super().__init__("personnel")

    def find_by_name(self, name: str) -> List[PersonDetail]:
        """
        Find personnel by name.

        Args:
            name: Name to search for

        Returns:
            List of personnel with matching name
        """
        return self.find_many({"name": name})

    def find_by_email(self, email: str) -> Optional[PersonDetail]:
        """
        Find personnel by email.

        Args:
            email: Email to search for

        Returns:
            Personnel entity or None if not found
        """
        return self.find_one({"email": email})

    def find_by_institution(self, institution: str) -> List[PersonDetail]:
        """
        Find personnel by institution.

        Args:
            institution: Institution to search for

        Returns:
            List of personnel with matching institution
        """
        return self.find_many({"institution": institution})

    def find_by_research_field(self, field: str) -> List[PersonDetail]:
        """
        Find personnel by research field.

        Args:
            field: Research field to search for

        Returns:
            List of personnel with matching research field
        """
        return self.find_many({"research_fields": field})

    def update_role(self, personnel_id: str, role: str) -> bool:
        """
        Update the role of personnel.

        Args:
            personnel_id: ID of the personnel to update
            role: New role value

        Returns:
            True if update was successful, False otherwise
        """
        return self.update(personnel_id, {"role": role})

    def add_research_field(self, personnel_id: str, field: str) -> bool:
        """
        Add a research field to personnel.

        Args:
            personnel_id: ID of the personnel to update
            field: Research field to add

        Returns:
            True if update was successful, False otherwise
        """
        return self.update(personnel_id, {"$addToSet": {"research_fields": field}})
