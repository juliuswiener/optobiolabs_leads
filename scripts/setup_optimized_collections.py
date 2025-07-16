#!/usr/bin/env python3
"""
Setup Optimized Collections Script

This script sets up the optimized MongoDB collections with proper indexes
according to the consolidated schema design.

Usage:
    python scripts/setup_optimized_collections.py
"""

import logging
import os
import sys
from datetime import datetime, timezone

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(project_root)

from pymongo import errors as pymongo_errors

from src.shared.mongo_handler import get_db, get_mongo_client

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class OptimizedCollectionSetup:
    """Sets up optimized MongoDB collections with proper indexes."""

    def __init__(self):
        self.db = get_db()

    def setup_collections(self):
        """Set up all optimized collections with indexes."""
        logger.info("Setting up optimized MongoDB collections...")

        try:
            # Test connection
            get_mongo_client().admin.command("ping")
            logger.info("Successfully connected to MongoDB")

            # Setup each collection
            self._setup_leads_collection()
            self._setup_articles_collection()
            self._setup_organizations_collection()
            self._setup_operational_collections()

            logger.info("✅ All optimized collections set up successfully!")

            # Print summary
            self._print_setup_summary()

        except Exception as e:
            logger.error(f"Failed to set up collections: {e}", exc_info=True)
            raise

    def _setup_leads_collection(self):
        """Set up the leads collection with optimized indexes."""
        logger.info("Setting up 'leads' collection...")

        collection = self.db["leads"]

        # Create indexes for leads collection
        indexes = [
            # Primary deduplication index
            ([("email", 1)], {"unique": True, "sparse": True, "background": True}),
            # Compound index for name + email (secondary deduplication)
            ([("name", 1), ("email", 1)], {"sparse": True, "background": True}),
            # Index for source type (for filtering)
            ([("source_type", 1)], {"background": True}),
            # Index for LinkedIn URL (for enrichment and deduplication)
            ([("linkedin_url", 1)], {"sparse": True, "background": True}),
            # Index for data completeness score (for sorting/filtering)
            ([("data_completeness_score", -1)], {"sparse": True, "background": True}),
            # Index for fit score (for sorting/filtering)
            ([("fit_score", -1)], {"sparse": True, "background": True}),
            # Index for organization IDs (for relationships)
            ([("organization_ids", 1)], {"sparse": True, "background": True}),
            # Index for article IDs (for relationships)
            ([("article_ids", 1)], {"sparse": True, "background": True}),
            # Index for created_at (for time-based queries)
            ([("created_at", -1)], {"background": True}),
            # Text index for search across name, job_title, and research_fields
            (
                [("name", "text"), ("job_title", "text"), ("research_fields", "text")],
                {"background": True},
            ),
        ]

        self._create_indexes(collection, indexes, "leads")

        # Add a sample document to establish the collection structure
        if collection.count_documents({}) == 0:
            sample_lead = {
                "name": "Sample Lead (will be removed)",
                "email": "sample@example.com",
                "job_title": "Sample Job Title",
                "linkedin_url": None,
                "research_fields": ["sample field"],
                "source_urls": [],
                "source_type": "manual",
                "organization_ids": [],
                "article_ids": [],
                "data_completeness_score": 0,
                "fit_score": 0,
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
                "_sample_document": True,
            }
            collection.insert_one(sample_lead)
            logger.info("Added sample document to leads collection")

    def _setup_articles_collection(self):
        """Set up the articles collection with optimized indexes."""
        logger.info("Setting up 'articles' collection...")

        collection = self.db["articles"]

        # Create indexes for articles collection
        indexes = [
            # Primary deduplication index
            ([("doi", 1)], {"unique": True, "sparse": True, "background": True}),
            # Text index for title and abstract (for search)
            ([("title", "text"), ("abstract", "text")], {"background": True}),
            # Index for publication date (for time-based queries)
            ([("publication_date", -1)], {"sparse": True, "background": True}),
            # Index for journal (for filtering)
            ([("journal", 1)], {"sparse": True, "background": True}),
            # Index for author IDs (for relationships)
            ([("author_ids", 1)], {"sparse": True, "background": True}),
            # Index for organization IDs (for relationships)
            ([("organization_ids", 1)], {"sparse": True, "background": True}),
            # Index for created_at (for time-based queries)
            ([("created_at", -1)], {"background": True}),
            # Index for keywords (for filtering)
            ([("keywords", 1)], {"sparse": True, "background": True}),
            # Index for categories (for filtering)
            ([("categories", 1)], {"sparse": True, "background": True}),
        ]

        self._create_indexes(collection, indexes, "articles")

        # Add a sample document to establish the collection structure
        if collection.count_documents({}) == 0:
            sample_article = {
                "doi": "10.1000/sample.doi",
                "title": "Sample Article (will be removed)",
                "abstract": "This is a sample abstract for testing purposes.",
                "publication_date": datetime.now(timezone.utc),
                "journal": "Sample Journal",
                "author_ids": [],
                "organization_ids": [],
                "keywords": ["sample", "testing"],
                "categories": ["sample"],
                "created_at": datetime.now(timezone.utc),
                "_sample_document": True,
            }
            collection.insert_one(sample_article)
            logger.info("Added sample document to articles collection")

    def _setup_organizations_collection(self):
        """Set up the organizations collection with optimized indexes."""
        logger.info("Setting up 'organizations' collection...")

        collection = self.db["organizations"]

        # Create indexes for organizations collection
        indexes = [
            # Primary deduplication index
            ([("name", 1)], {"unique": True, "background": True}),
            # Index for ROR ID (for external integration)
            ([("ror_id", 1)], {"unique": True, "sparse": True, "background": True}),
            # Index for website URL (for deduplication)
            ([("website_url", 1)], {"sparse": True, "background": True}),
            # Index for organization type (for filtering)
            ([("organization_type", 1)], {"sparse": True, "background": True}),
            # Index for created_at (for time-based queries)
            ([("created_at", -1)], {"background": True}),
            # Index for country (for geographical filtering)
            ([("country", 1)], {"sparse": True, "background": True}),
            # Text index for search
            (
                [("name", "text"), ("canonical_name", "text"), ("location", "text")],
                {"background": True},
            ),
        ]

        self._create_indexes(collection, indexes, "organizations")

        # Add a sample document to establish the collection structure
        if collection.count_documents({}) == 0:
            sample_org = {
                "name": "Sample Organization (will be removed)",
                "ror_id": None,
                "website_url": "https://example.org",
                "organization_type": "university",
                "location": "Sample City",
                "country": "Sample Country",
                "canonical_name": "Sample Organization",
                "name_variations": [],
                "member_count": 0,
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
                "_sample_document": True,
            }
            collection.insert_one(sample_org)
            logger.info("Added sample document to organizations collection")

    def _setup_operational_collections(self):
        """Set up operational collections with basic indexes."""
        logger.info("Setting up operational collections...")

        # Setup candidate_urls collection
        candidate_urls = self.db["candidate_lab_urls"]
        candidate_indexes = [
            ([("url", 1)], {"background": True}),
            ([("status", 1)], {"background": True}),
            ([("original_researcher_doc_id", 1)], {"background": True}),
            ([("discovered_at", -1)], {"background": True}),
        ]
        self._create_indexes(candidate_urls, candidate_indexes, "candidate_lab_urls")

        # Setup researchers_input collection
        researchers_input = self.db["researchers_input"]
        researcher_indexes = [
            ([("name", 1)], {"background": True}),
            ([("pipeline_status", 1)], {"background": True}),
            ([("last_processed_at", -1)], {"sparse": True, "background": True}),
        ]
        self._create_indexes(researchers_input, researcher_indexes, "researchers_input")

        # Setup logs collection
        logs = self.db["logs"]
        log_indexes = [
            ([("timestamp", -1)], {"background": True}),
            ([("level", 1)], {"background": True}),
            ([("logger_name", 1)], {"background": True}),
        ]
        self._create_indexes(logs, log_indexes, "logs")

        # Setup api_data collection
        api_data = self.db["api_data"]
        api_indexes = [
            ([("created_at", -1)], {"background": True}),
            ([("data_type", 1)], {"background": True}),
        ]
        self._create_indexes(api_data, api_indexes, "api_data")

    def _create_indexes(self, collection, indexes, collection_name):
        """Create indexes for a collection with error handling."""
        created_count = 0

        for index_spec, options in indexes:
            try:
                collection.create_index(index_spec, **options)
                created_count += 1
            except pymongo_errors.DuplicateKeyError:
                logger.debug(f"Index {index_spec} already exists in {collection_name}")
            except Exception as e:
                logger.warning(
                    f"Could not create index {index_spec} in {collection_name}: {e}"
                )

        logger.info(
            f"Created/verified {created_count} indexes for {collection_name} collection"
        )

    def _print_setup_summary(self):
        """Print a summary of the setup."""
        print("\n" + "=" * 80)
        print("OPTIMIZED COLLECTIONS SETUP SUMMARY")
        print("=" * 80)

        collections_info = []
        for collection_name in [
            "leads",
            "articles",
            "organizations",
            "candidate_lab_urls",
            "researchers_input",
            "logs",
            "api_data",
        ]:
            if collection_name in self.db.list_collection_names():
                collection = self.db[collection_name]
                doc_count = collection.count_documents({})
                index_count = len(list(collection.list_indexes()))
                collections_info.append((collection_name, doc_count, index_count))

        print(f"\n📊 COLLECTIONS STATUS")
        for name, docs, indexes in collections_info:
            print(f"   {name:20} | {docs:6,} docs | {indexes:2} indexes")

        print(f"\n✅ READY FOR DATA INGESTION")
        print("   The optimized collections are now set up with proper indexes.")
        print("   You can now run scrapers and data extraction pipelines.")

        print("\nNext steps:")
        print("1. Run scrapers:       python run_all_scrapers.py")
        print("2. Extract personnel:  python run_researcher_extraction.py")
        print("3. Monitor via API:    Check http://localhost:5001/api/v1/collections")

        print("=" * 80 + "\n")


def main():
    """Main function to set up optimized collections."""
    try:
        setup = OptimizedCollectionSetup()
        setup.setup_collections()
        return 0
    except Exception as e:
        logger.error(f"Setup failed: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    exit(main())
