import logging
import re

from src.shared import config, logging_setup, mongo_handler

logger = logging.getLogger(__name__)


def extract_emails_from_affiliations():
    """
    Connects to MongoDB using shared handler, iterates through authors, finds their articles,
    extracts email addresses from affiliations in those articles, and
    updates the author documents with a list of unique emails.
    """
    logging_setup.setup_logging(log_file="logs/extract_emails.log", level=logging.INFO)
    logger.info("Starting email extraction from author affiliations...")

    try:
        # Use shared mongo_handler to get client and db
        client = mongo_handler.get_mongo_client()
        db = mongo_handler.get_db()

        # Use collection names from shared config
        articles_collection = db[config.MONGO_ARTICLES_COLLECTION]
        authors_collection = db[config.MONGO_AUTHORS_COLLECTION]

        logger.info(
            f"Connected to database '{db.name}'. Using collections '{articles_collection.name}' and '{authors_collection.name}'."
        )

        authors_cursor = authors_collection.find({})
        total_authors = authors_collection.count_documents({})
        logger.info(f"Processing {total_authors} authors...")

        processed_count = 0
        updated_count = 0

        for author_doc in authors_cursor:
            processed_count += 1
            author_name = author_doc.get("name")
            author_mongo_id = author_doc.get("_id")

            if not author_name:
                logger.warning(
                    f"Skipping author document with no name (ID: {author_mongo_id})"
                )
                continue

            found_emails = set()
            existing_emails = set(author_doc.get("emails", []))

            # Iterate through articles linked to this author
            for article_ref in author_doc.get("contributed_articles", []):
                article_mongo_id = article_ref.get("article_mongo_id")

                if not article_mongo_id:
                    continue

                # Retrieve the full article document
                article_doc = articles_collection.find_one({"_id": article_mongo_id})

                if not article_doc:
                    continue

                # Find the specific author entry within the article's authors list
                for article_author in article_doc.get("authors", []):
                    # Reconstruct the name from the article's author data for matching
                    article_author_name = f"{article_author.get('lastname', '')}, {article_author.get('firstname', '')}".strip()

                    if article_author_name == author_name and article_author.get(
                        "affiliation"
                    ):
                        affiliation_text_raw = article_author["affiliation"]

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
                        # Remove brackets around potential email parts
                        affiliation_text_processed = affiliation_text_processed.replace(
                            "[", ""
                        ).replace("]", "")

                        # Use regex to find email patterns after processing
                        email_pattern = (
                            r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"
                        )
                        emails_in_affiliation = re.findall(
                            email_pattern, affiliation_text_processed
                        )

                        for email in emails_in_affiliation:
                            # Basic check to exclude common non-personal emails
                            if not any(
                                email.lower().startswith(prefix)
                                for prefix in [
                                    "info@",
                                    "contact@",
                                    "admin@",
                                    "support@",
                                ]
                            ):
                                found_emails.add(email.lower())

            # Update the author document with new unique emails
            new_emails = list(
                found_emails - existing_emails
            )  # Emails found that are not already stored

            if new_emails:
                try:
                    authors_collection.update_one(
                        {"_id": author_mongo_id},
                        {"$addToSet": {"emails": {"$each": new_emails}}},
                    )
                    logger.info(
                        f"Added {len(new_emails)} new emails for author '{author_name}': {new_emails}"
                    )
                    updated_count += 1
                except Exception as e:
                    logger.error(
                        f"Error updating emails for author '{author_name}' (ID: {author_mongo_id}): {e}"
                    )

            processed_count += 1
            if processed_count % 100 == 0:
                logger.info(f"Processed {processed_count} authors...")

        logger.info(
            f"Finished email extraction. Processed {processed_count} authors, updated {updated_count} authors with new emails."
        )

    except Exception as e:
        logger.critical(
            f"Failed to connect to MongoDB or process emails: {e}", exc_info=True
        )


# Add a __main__ block to run the script
if __name__ == "__main__":
    extract_emails_from_affiliations()
