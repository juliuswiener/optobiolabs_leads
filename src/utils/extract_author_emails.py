import logging
import re
from typing import Optional, Dict, Any, Iterable

from shared import config, logging_setup
from infrastructure.database.mongodb_client import get_db

logger = logging.getLogger(__name__)


def extract_emails_from_affiliations(
    *,
    articles_collection_name: Optional[str] = None,
    max_authors: int = 0,
) -> Dict[str, Any]:
    """
    Connects to MongoDB, streams author entries from articles, extracts emails
    from affiliation strings, and upserts people into the 'leads' collection.
    """
    logging_setup.setup_logging(log_file="logs/extract_emails.log", level=logging.INFO)
    logger.info("Starting email extraction from author affiliations...")

    try:
        # Use centralized MongoDB client
        db = get_db()

        # Resolve collection names (allow overrides from caller)
        articles_coll_name = (
            articles_collection_name or config.MONGO_ARTICLES_COLLECTION
        )

        articles_collection = db[articles_coll_name]
        leads_collection = db["researchers"]

        logger.info(
            f"Connected to database '{db.name}'. Using source '{articles_collection.name}' and target '{leads_collection.name}'."
        )

        # We'll stream authors directly from articles to avoid needing an authors collection
        # Estimate: sum of authors array lengths across articles
        try:
            total_authors = 0
            for doc in articles_collection.aggregate(
                [
                    {
                        "$project": {
                            "count": {
                                "$cond": [
                                    {"$isArray": "$authors"},
                                    {"$size": "$authors"},
                                    0,
                                ]
                            }
                        }
                    },
                    {"$group": {"_id": None, "total": {"$sum": "$count"}}},
                ]
            ):
                total_authors = int(doc.get("total", 0))
        except Exception:
            total_authors = articles_collection.count_documents({})

        authors_cursor = _iter_article_authors(articles_collection)
        logger.info(f"Processing {total_authors} authors...")

        processed_count = 0
        updated_count = 0

        for author_entry in authors_cursor:
            # Limit processing if requested
            if max_authors and processed_count >= max_authors:
                break

            processed_count += 1
            author_name = author_entry.get("name")
            affiliation_text_raw = author_entry.get("affiliation")
            article_id = author_entry.get("article_id")

            if not author_name or not affiliation_text_raw:
                continue

            # Pre-process affiliation text to handle common obfuscations
            affiliation_text_processed = affiliation_text_raw.lower()
            affiliation_text_processed = affiliation_text_processed.replace(
                " at ", "@"
            ).replace(" [at] ", "@")
            affiliation_text_processed = affiliation_text_processed.replace(
                " dot ", "."
            ).replace(" [dot] ", ".")
            affiliation_text_processed = affiliation_text_processed.replace(
                " @ ", "@"
            ).replace(" . ", ".")
            affiliation_text_processed = affiliation_text_processed.replace(
                "[", ""
            ).replace("]", "")

            # Use regex to find email patterns after processing
            email_pattern = r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"
            emails_in_affiliation = re.findall(
                email_pattern, affiliation_text_processed
            )

            # Filter out generic inboxes
            filtered = [
                e.lower()
                for e in emails_in_affiliation
                if not any(
                    e.lower().startswith(prefix)
                    for prefix in ("info@", "contact@", "admin@", "support@")
                )
            ]

            if not filtered:
                continue

            # Upsert into leads collection
            for email in filtered:
                try:
                    # Determine minimal article reference for publications
                    article_ref = None
                    if article_id:
                        atype = (
                            "arxiv"
                            if str(article_id).startswith("arxiv_")
                            else "pubmed"
                            if str(article_id).startswith("pubmed_")
                            else "europe_pmc"
                            if str(article_id).startswith("europe_pmc_")
                            else "article"
                        )
                        article_ref = {
                            "article_mongo_id": article_id,
                            "type": atype,
                        }

                    update_doc = {
                        "$setOnInsert": {
                            "name": author_name,
                            "email": email,
                            "affiliation": affiliation_text_raw,
                            "source": "paper_affiliation",
                        }
                    }
                    if article_ref:
                        update_doc["$addToSet"] = {"publications": article_ref}

                    # Upsert by email (primary key), fallback to name+email combo
                    filter_query = {"email": email}
                    res = leads_collection.update_one(
                        filter_query,
                        update_doc,
                        upsert=True,
                    )
                    # Count as updated if we inserted a new doc or matched an existing and added the article
                    updated_count += 1 if (res.upserted_id or res.matched_count) else 0
                except Exception as e:
                    logger.error(
                        f"Error upserting lead for '{author_name}' with email '{email}': {e}"
                    )

            if processed_count % 250 == 0:
                logger.info(f"Processed {processed_count} author entries...")

        logger.info(
            f"Finished email extraction. Processed {processed_count} authors, updated {updated_count} authors with new emails."
        )
        return {
            "processed_author_entries": processed_count,
            "leads_upserted": updated_count,
            "articles_collection": articles_coll_name,
            "target_collection": leads_collection.name,
            "estimated_total_authors": total_authors,
        }

    except Exception as e:
        logger.critical(
            f"Failed to connect to MongoDB or process emails: {e}", exc_info=True
        )
        return {"error": str(e), "processed_author_entries": 0, "leads_upserted": 0}


def _iter_article_authors(articles_collection) -> Iterable[Dict[str, Any]]:
    """Yield flat author entries with article_id, name, and affiliation."""
    cursor = articles_collection.find({}, {"authors": 1})
    for doc in cursor:
        article_id = doc.get("_id")
        authors = doc.get("authors") or []
        # Expect either list[dict] or list[str]; we only process dicts with affiliation
        for a in authors:
            if isinstance(a, dict):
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
                aff = a.get("affiliation")
                if aff:
                    yield {"name": name, "affiliation": aff, "article_id": article_id}


# Add a __main__ block to run the script
if __name__ == "__main__":
    extract_emails_from_affiliations()
