"""
Article repository implementation using the repository pattern.
"""

from typing import List, Optional
from core.interfaces.repository import MongoRepository
from core.entities.article import Article


class ArticleRepository(MongoRepository[Article]):
    """
    Repository for Article entities.
    """

    def __init__(self):
        """Initialize the ArticleRepository."""
        super().__init__("articles")

    async def find_by_title(self, title: str) -> Optional[Article]:
        """
        Find an article by title.

        Args:
            title: Title to search for

        Returns:
            Article entity or None if not found
        """
        return await self.find_one({"title": title})

    async def find_by_author(self, author: str) -> List[Article]:
        """
        Find articles by author.

        Args:
            author: Author name to search for

        Returns:
            List of articles by the author
        """
        return await self.find_many({"authors": author})

    async def find_by_source(self, source: str, limit: int = 100) -> List[Article]:
        """
        Find articles by source.

        Args:
            source: Source name to search for
            limit: Maximum number of results to return

        Returns:
            List of articles from the source
        """
        return await self.find_many({"source": source}, limit=limit)
