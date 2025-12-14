"""
Author-from-paper extractor.

Scans existing research articles and creates researcher candidate entries from
their author lists. This provides the functionality required by the
`authors-in-papers` CLI command.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, Iterable, List, Optional

from infrastructure.database.mongodb_client import get_db
from shared.config import config

logger = logging.getLogger(__name__)


class AuthorFromPaperScraper:
    """Extract authors from stored papers into the `leads` collection.

    Expected `runtime_params` keys:
      - collection: source collection alias or name (default: "research_articles")
      - max_papers: max number of papers to scan (default: 1000)
      - batch_size: not used in this simple implementation
      - parallel, max_workers: accepted but not used (sequential for simplicity)
    """

    def __init__(self, runtime_params: Optional[Dict[str, Any]] = None):
        self.runtime_params = runtime_params or {}

        # Resolve source collection
        collection_param = self.runtime_params.get("collection", "research_articles")
        try:
            db = get_db()
            if collection_param in {"research_articles", "articles"}:
                articles_coll_name = getattr(
                    config.app.database.collections, "research_articles", "articles"
                )
                self.source_collection = db[articles_coll_name]
            else:
                self.source_collection = db.get_collection(str(collection_param))
        except Exception as e:
            logger.error(
                f"Failed to resolve source collection '{collection_param}': {e}"
            )
            raise

        # Destination collection for leads
        self.dest_collection = get_db()["leads"]

        # Limits
        try:
            self.max_papers = int(self.runtime_params.get("max_papers", 1000))
        except Exception:
            self.max_papers = 1000

    def find_authors(self) -> Dict[str, Any]:
        """Scan articles and upsert author candidate records.

        Returns a result dict compatible with the CLI command's expectations.
        """
        start = time.time()
        papers_processed = 0
        authors_found = 0
        duplicates_skipped = 0

        try:
            cursor = self._iter_source_articles(limit=self.max_papers)
            for doc in cursor:
                papers_processed += 1
                article_id = doc.get("_id")

                authors = self._extract_authors_from_article(doc)
                for a in authors:
                    name = a.get("name")
                    if not name:
                        continue

                    # Minimal article reference for publications
                    atype = (
                        "arxiv"
                        if str(article_id).startswith("arxiv_")
                        else "pubmed"
                        if str(article_id).startswith("pubmed_")
                        else "europe_pmc"
                        if str(article_id).startswith("europe_pmc_")
                        else "article"
                    )
                    article_ref = {"article_mongo_id": article_id, "type": atype}

                    filt = {"name": name}
                    update = {
                        "$setOnInsert": {
                            "name": name,
                            "source": "papers",
                            "affiliation": a.get("affiliation"),
                            "created_at": time.time(),
                            "status": "pending",
                        },
                        "$addToSet": {"publications": article_ref},
                    }

                    res = self.dest_collection.update_one(filt, update, upsert=True)
                    # If matched existing without upserted_id, it's a duplicate
                    if res.upserted_id is None and res.matched_count > 0:
                        duplicates_skipped += 1
                    else:
                        authors_found += 1

            duration_ms = int((time.time() - start) * 1000)
            return {
                "papers_processed": papers_processed,
                "authors_found": authors_found,
                "duplicates_skipped": duplicates_skipped,
                "duration_ms": duration_ms,
            }

        except Exception as e:
            logger.error(f"Error extracting authors from papers: {e}", exc_info=True)
            return {
                "error": str(e),
                "papers_processed": papers_processed,
                "authors_found": authors_found,
                "duplicates_skipped": duplicates_skipped,
                "duration_ms": int((time.time() - start) * 1000),
            }

    def _iter_source_articles(self, limit: int) -> Iterable[Dict[str, Any]]:
        projection = {"authors": 1}
        cursor = self.source_collection.find({}, projection)
        if limit and limit > 0:
            cursor = cursor.limit(limit)
        return cursor

    @staticmethod
    def _extract_authors_from_article(article: Dict[str, Any]) -> List[Dict[str, str]]:
        authors = article.get("authors") or []
        out: List[Dict[str, str]] = []

        # Case 1: list of dicts with parts
        if isinstance(authors, list) and authors and isinstance(authors[0], dict):
            for a in authors:
                lastname = str(a.get("lastname") or "").strip()
                firstname = str(a.get("firstname") or "").strip()
                initials = str(a.get("initials") or "").strip()
                name = None
                if firstname and lastname:
                    name = f"{firstname} {lastname}".strip()
                elif lastname and initials:
                    name = f"{lastname} {initials}".strip()
                else:
                    name = (firstname or lastname or "").strip()
                if not name:
                    continue
                out.append({"name": name, "affiliation": a.get("affiliation")})
            return out

        # Case 2: list of strings
        if isinstance(authors, list):
            for a in authors:
                if isinstance(a, str) and a.strip():
                    out.append({"name": a.strip()})
        return out
