"""Article reference model for publications."""

from datetime import date
from pydantic import BaseModel


class ArticleReference(BaseModel):
    """Reference to a publication with author position tracking."""

    article_mongo_id: str
    arxiv_id: str | None = None
    pubmed_id: str | None = None
    doi: str | None = None
    title: str
    type: str  # arxiv, pubmed, europepmc
    publication_date: date | None = None

    # Author position tracking
    author_position: str | None = None  # first, last, middle
    author_count: int | None = None
    is_corresponding: bool | None = None
    corresponding_email: str | None = None

    # Keywords and categorization
    keywords: list[str] = []
    mesh_terms: list[str] = []
    arxiv_categories: list[str] = []
