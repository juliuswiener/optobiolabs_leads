"""
Candidate repository implementation using the repository pattern.
"""

from typing import List, Optional
from core.interfaces.repository import MongoRepository
from core.entities.candidate import CandidateUrl


class CandidateRepository(MongoRepository[CandidateUrl]):
    """
    Repository for CandidateUrl entities.
    """

    def __init__(self):
        """Initialize the CandidateRepository."""
        super().__init__("candidate_urls")

    def save(self, entity: CandidateUrl) -> str:  # type: ignore[override]
        """Override to treat plain dict inserts as new documents (tests expect insert_one)."""
        if isinstance(entity, dict):
            result = self._collection.insert_one(entity)
            return str(result.inserted_id)
        return super().save(entity)

    def find_by_url(self, url: str) -> Optional[CandidateUrl]:
        """
        Find a candidate by URL.

        Args:
            url: URL to search for

        Returns:
            CandidateUrl entity or None if not found
        """
        return self.find_one({"url": url})

    def find_pending(self, limit: int = 100) -> List[CandidateUrl]:
        """
        Find candidates with pending status.

        Args:
            limit: Maximum number of results to return

        Returns:
            List of pending candidates
        """
        return self.find_many({"status": "pending"}, limit=limit)

    def find_by_status(self, status: str, limit: int = 100) -> List[CandidateUrl]:
        """
        Find candidates by status.

        Args:
            status: Status to filter by
            limit: Maximum number of results to return

        Returns:
            List of candidates with the specified status
        """
        return self.find_many({"status": status}, limit=limit)

    def get_candidate_urls_to_extract(self, limit: int = 100) -> List[CandidateUrl]:
        """
        Get candidate URLs that are ready for extraction.

        Args:
            limit: Maximum number of results to return

        Returns:
            List of candidate URLs ready for extraction
        """
        return self.find_many({"status": "pending_extraction"}, limit=limit)

    def update_status(self, candidate_id: str, status: str) -> bool:
        """
        Update the status of a candidate.

        Args:
            candidate_id: ID of the candidate to update
            status: New status value

        Returns:
            True if update was successful, False otherwise
        """
        return self.update(candidate_id, {"status": status})

    # Additional helper methods expected by tests
    def find_by_candidate_id(self, candidate_id: str) -> Optional[CandidateUrl]:
        return self.find_one({"_id": candidate_id})

    def update_status_details(self, candidate_id: str, details: dict) -> bool:
        return self.update(candidate_id, {"status_details": details})

    def update_status_with_details(
        self, candidate_id: str, status: str, details: dict
    ) -> bool:
        payload = {"status": status, "status_details": details}
        return self.update(candidate_id, payload)
