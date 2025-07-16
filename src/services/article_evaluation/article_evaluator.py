import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pymongo import MongoClient

from src.shared import (
    config,
    llm_service,
    logging_setup,
    mongo_handler,
    pydantic_models,
)

logger = logging.getLogger(__name__)

# Note: initialize_gemini is now handled by the llm_service module's initialization.
# You just need to ensure GOOGLE_API_KEY is set in your environment or .env file.


def evaluate_article_relevance_and_store(
    article_id: Any,
    title: str,
    abstract: str,
    topic: str,
    mongo_client: MongoClient,  # Accept MongoClient instance
    db_name: str,  # Accept db_name
    articles_collection_name: str,  # Accept collection name
) -> Optional[pydantic_models.ArticleEvaluation]:
    """
    Evaluates the relevance of a scientific article using Gemini and stores the result in MongoDB.

    Args:
        article_id: The MongoDB _id of the article document.
        title: The title of the article.
        abstract: The abstract of the article.
        topic: The topic to evaluate relevance against.
        mongo_client: An initialized PyMongo MongoClient instance.
        db_name: The name of the database.
        articles_collection_name: The name of the articles collection.

    Returns:
        The ArticleEvaluation object if successful, None otherwise.
    """
    logger.info(f"Evaluating article {article_id} for topic: '{topic}'")

    evaluation = llm_service.evaluate_article_relevance(title, abstract, topic)

    if evaluation:
        try:
            db = mongo_client[db_name]
            articles_collection = db[articles_collection_name]

            # Sanitize topic to create a valid field name
            topic_key = topic.replace(" ", "_").replace(".", "_").lower()

            # Use $set to add the new fields to the document
            update_result = articles_collection.update_one(
                {"_id": article_id},
                {
                    "$set": {
                        f"evaluations.{topic_key}.score": evaluation.score,
                        f"evaluations.{topic_key}.reasoning": evaluation.reasoning,
                        f"evaluations.{topic_key}.evaluated_on": datetime.now(
                            timezone.utc
                        ),  # Use timezone-aware datetime
                    }
                },
            )
            if update_result.matched_count > 0:
                logger.info(
                    f"Successfully stored evaluation for article {article_id} on topic '{topic}'."
                )
            else:
                logger.warning(
                    f"Article {article_id} not found for updating evaluation."
                )

            return evaluation
        except Exception as e:
            logger.error(
                f"Error storing article evaluation for {article_id} on topic '{topic}': {e}"
            )
            return None
    else:
        logger.warning(
            f"Article evaluation failed for {article_id} on topic '{topic}'."
        )
        return None


# Example workflow function (adapted to use shared mongo_handler and config)
def process_articles_from_mongodb_for_evaluation(topic: str, limit: int = 10):
    """
    Fetches articles from MongoDB that haven't been evaluated for the given topic,
    evaluates them, and stores the results.
    """
    logging_setup.setup_logging(
        log_file="logs/article_evaluation.log", level=logging.INFO
    )
    logger.info(f"Starting article evaluation process for topic: '{topic}'...")

    try:
        client = mongo_handler.get_mongo_client()
        db = mongo_handler.get_db()
        articles_collection = db[
            config.MONGO_ARTICLES_COLLECTION
        ]  # Assuming articles collection name is in config

        # Sanitize topic for query
        topic_key = topic.replace(" ", "_").replace(".", "_").lower()

        # Find articles that do NOT have an evaluation for this topic
        query_filter = {f"evaluations.{topic_key}": {"$exists": False}}

        articles_to_evaluate = list(articles_collection.find(query_filter).limit(limit))

        if not articles_to_evaluate:
            logger.info(
                f"No articles found pending evaluation for topic '{topic}'. Exiting."
            )
            return

        logger.info(
            f"Found {len(articles_to_evaluate)} articles to evaluate for topic '{topic}'."
        )

        for article_doc in articles_to_evaluate:
            article_id = article_doc.get("_id")
            title = article_doc.get("title")
            abstract = article_doc.get("abstract")

            if not article_id or not title or not abstract:
                logger.warning(
                    f"Skipping article with missing data: {article_doc.get('_id', 'N/A')}"
                )
                continue

            evaluate_article_relevance_and_store(
                article_id=article_id,
                title=title,
                abstract=abstract,
                topic=topic,
                mongo_client=client,
                db_name=config.MONGO_DATABASE_NAME,
                articles_collection_name=config.MONGO_ARTICLES_COLLECTION,  # Assuming articles collection name is in config
            )
            time.sleep(
                config.GEMINI_API_CALL_DELAY_SECONDS
            )  # Add delay between LLM calls

        logger.info(
            f"Finished processing batch of {len(articles_to_evaluate)} articles for topic '{topic}'."
        )

    except Exception as e:
        logger.critical(
            f"An error occurred during article evaluation process for topic '{topic}': {e}",
            exc_info=True,
        )


if __name__ == "__main__":
    # Example usage:
    # Ensure your .env file has GOOGLE_API_KEY and MongoDB config
    # Add MONGO_ARTICLES_COLLECTION to your config.py and .env if not present
    # Example: MONGO_ARTICLES_COLLECTION = os.getenv("MONGO_ARTICLES_COLLECTION", "scientific_articles")
    # in config.py and MONGO_ARTICLES_COLLECTION="scientific_articles" in .env

    # You would typically call process_articles_from_mongodb_for_evaluation
    # with the desired topic and limit.
    # process_articles_from_mongodb_for_evaluation(topic="automated liquid handling", limit=5)
    pass  # Placeholder - actual execution logic should be added here or in a runner script
