#!/usr/bin/env python3
"""
Fix MongoDB DOI Unique Index Issue

This script fixes the MongoDB DOI unique index constraint that's preventing
articles with null DOI values from being inserted. The issue occurs because:

1. MongoDB has a unique index on the `doi` field
2. Many articles from PubMed don't have DOIs (they're null)
3. Multiple null values violate the unique constraint
4. This causes E11000 duplicate key errors

Solution:
- Drop the existing unique index on DOI field
- Create a new non-unique index on DOI field (for query performance)
- Use MongoDB's default _id field for document uniqueness

Usage:
    python scripts/fix_doi_unique_index.py
"""

import logging
import os
import sys
from datetime import datetime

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


class DOIIndexFixer:
    """Fixes the DOI unique index constraint issue."""

    def __init__(self):
        self.db = get_db()
        self.articles_collection = self.db["articles"]

    def diagnose_issue(self):
        """Diagnose the current DOI index situation."""
        logger.info("🔍 Diagnosing DOI index issue...")

        # Get current indexes
        indexes = list(self.articles_collection.list_indexes())
        doi_indexes = [idx for idx in indexes if "doi" in str(idx.get("key", {}))]

        print("\n📊 CURRENT DOI INDEX STATUS")
        print("=" * 50)

        for idx in doi_indexes:
            print(f"Index Name: {idx.get('name')}")
            print(f"Index Key: {idx.get('key')}")
            print(f"Unique: {idx.get('unique', False)}")
            print(f"Sparse: {idx.get('sparse', False)}")
            print("-" * 30)

        # Check for null DOI articles
        null_doi_count = self.articles_collection.count_documents({"doi": None})
        total_articles = self.articles_collection.count_documents({})
        non_null_doi_count = total_articles - null_doi_count

        print(f"\n📈 ARTICLE DOI STATISTICS")
        print(f"Total articles: {total_articles}")
        print(f"Articles with DOI: {non_null_doi_count}")
        print(f"Articles with null DOI: {null_doi_count}")

        if null_doi_count > 1:
            print(f"\n❌ PROBLEM IDENTIFIED: {null_doi_count} articles with null DOI")
            print("   This violates the unique constraint on the DOI field.")
        else:
            print(f"\n⚠️  POTENTIAL ISSUE: Unique DOI constraint exists")
            print(
                "   This will prevent insertion of multiple articles with null DOI during scraping."
            )

        # Check if DOI index has unique constraint
        doi_unique_index = None
        for idx in doi_indexes:
            if idx.get("unique", False):
                doi_unique_index = idx
                break

        if doi_unique_index:
            print(f"\n❌ UNIQUE CONSTRAINT DETECTED: {doi_unique_index.get('name')}")
            print(
                "   This will cause E11000 duplicate key errors during PubMed scraping."
            )
            return True
        else:
            print(f"\n✅ No unique constraint on DOI field")
            return False

    def backup_collection(self):
        """Create a backup of the articles collection."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"articles_backup_{timestamp}"

        try:
            logger.info(f"📦 Creating backup: {backup_name}")
            # Use aggregate with $out to create backup
            self.articles_collection.aggregate([{"$match": {}}, {"$out": backup_name}])
            logger.info(f"✅ Backup created successfully: {backup_name}")
            return backup_name
        except Exception as e:
            logger.error(f"❌ Failed to create backup: {e}")
            raise

    def fix_doi_index(self):
        """Fix the DOI index by removing unique constraint."""
        logger.info("🔧 Fixing DOI index constraint...")

        try:
            # Step 1: Drop the existing unique DOI index
            logger.info("Dropping existing unique DOI index...")
            try:
                self.articles_collection.drop_index("doi_1")
                logger.info("✅ Dropped unique DOI index successfully")
            except pymongo_errors.OperationFailure as e:
                if "index not found" in str(e).lower():
                    logger.info(
                        "ℹ️  DOI index not found (may have been already dropped)"
                    )
                else:
                    raise

            # Step 2: Create new non-unique DOI index for query performance
            logger.info("Creating new non-unique DOI index...")
            self.articles_collection.create_index(
                [("doi", 1)],
                name="doi_1_non_unique",
                sparse=True,  # Don't index null values
                background=True,
            )
            logger.info("✅ Created new non-unique DOI index successfully")

            return True

        except Exception as e:
            logger.error(f"❌ Failed to fix DOI index: {e}")
            raise

    def verify_fix(self):
        """Verify that the fix worked by testing null DOI insertion."""
        logger.info("🧪 Verifying fix by testing null DOI insertion...")

        # Test document with null DOI
        test_doc1 = {
            "_id": "test_null_doi_1",
            "title": "Test Article 1 - Null DOI",
            "doi": None,
            "journal": "Test Journal",
            "created_at": datetime.now(),
        }

        test_doc2 = {
            "_id": "test_null_doi_2",
            "title": "Test Article 2 - Null DOI",
            "doi": None,
            "journal": "Test Journal",
            "created_at": datetime.now(),
        }

        try:
            # Try to insert multiple documents with null DOI
            self.articles_collection.insert_one(test_doc1)
            logger.info("✅ Successfully inserted first test document with null DOI")

            self.articles_collection.insert_one(test_doc2)
            logger.info("✅ Successfully inserted second test document with null DOI")

            # Clean up test documents
            self.articles_collection.delete_many(
                {"_id": {"$in": ["test_null_doi_1", "test_null_doi_2"]}}
            )
            logger.info("🧹 Cleaned up test documents")

            return True

        except pymongo_errors.DuplicateKeyError as e:
            logger.error(f"❌ Fix failed - still getting duplicate key error: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Verification failed with error: {e}")
            return False

    def print_summary(self):
        """Print a summary of the fix."""
        print("\n" + "=" * 80)
        print("DOI INDEX FIX SUMMARY")
        print("=" * 80)

        # Get updated index info
        indexes = list(self.articles_collection.list_indexes())
        doi_indexes = [idx for idx in indexes if "doi" in str(idx.get("key", {}))]

        print(f"\n📊 UPDATED DOI INDEX STATUS")
        for idx in doi_indexes:
            print(
                f"   Index: {idx.get('name')} | Unique: {idx.get('unique', False)} | Sparse: {idx.get('sparse', False)}"
            )

        # Check articles stats
        null_doi_count = self.articles_collection.count_documents({"doi": None})
        total_articles = self.articles_collection.count_documents({})

        print(f"\n📈 CURRENT ARTICLE STATISTICS")
        print(f"   Total articles: {total_articles}")
        print(f"   Articles with null DOI: {null_doi_count}")

        print(f"\n✅ FIX COMPLETED SUCCESSFULLY")
        print("   The DOI field no longer has a unique constraint.")
        print("   Articles with null DOI values can now be inserted.")
        print("   MongoDB's default _id field provides document uniqueness.")
        print("   A non-unique index on DOI maintains query performance.")

        print("\n🎯 NEXT STEPS")
        print("   1. Test PubMed scraper: python src/scrapers/pubmed_scraper.py")
        print("   2. Run full scraping session via API")
        print("   3. Monitor for successful article insertions")

        print("=" * 80 + "\n")


def main():
    """Main function to fix the DOI index issue."""
    try:
        fixer = DOIIndexFixer()

        # Test connection first
        get_mongo_client().admin.command("ping")
        logger.info("✅ Successfully connected to MongoDB")

        # Diagnose the issue
        has_issue = fixer.diagnose_issue()

        if not has_issue:
            logger.info("No DOI index issue detected. Exiting.")
            return 0

        # Create backup
        backup_name = fixer.backup_collection()

        # Fix the index
        fixer.fix_doi_index()

        # Verify the fix
        if fixer.verify_fix():
            logger.info("✅ DOI index fix completed successfully!")
            fixer.print_summary()
            return 0
        else:
            logger.error("❌ Fix verification failed!")
            return 1

    except Exception as e:
        logger.error(f"❌ Script failed: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    exit(main())
