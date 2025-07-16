#!/usr/bin/env python3
"""
Diagnostic script to investigate MongoDB duplicate key errors in migration.

This script will:
1. Check existing indexes on the leads collection
2. Identify conflicting index definitions
3. Analyze data state that might cause conflicts
4. Provide recommendations for fixing the issues
"""

import logging
import sys
from pathlib import Path
from typing import Any, Dict, List

# Add src to path for imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src"))

try:
    from pymongo import errors as pymongo_errors

    from src.shared.config import config
    from src.shared.logging_setup import setup_logging
    from src.shared.mongo_handler import get_db, get_mongo_client
except ImportError as e:
    print(f"❌ Failed to import required modules: {e}")
    sys.exit(1)


class DuplicateKeyDiagnostic:
    """Diagnostic tool for MongoDB duplicate key issues."""

    def __init__(self):
        self.db = get_db()
        self.logger = logging.getLogger(__name__)
        self.leads_collection_name = config.app.database.collections["leads"]

    def check_database_connection(self) -> bool:
        """Test database connectivity."""
        try:
            get_mongo_client().admin.command("ping")
            self.logger.info("✓ Database connection successful")
            return True
        except Exception as e:
            self.logger.error(f"❌ Database connection failed: {e}")
            return False

    def analyze_existing_indexes(self) -> Dict[str, Any]:
        """Analyze all existing indexes on the leads collection."""
        self.logger.info("🔍 Analyzing existing indexes on leads collection...")

        try:
            leads_collection = self.db[self.leads_collection_name]
            indexes = list(leads_collection.list_indexes())

            index_analysis = {
                "total_indexes": len(indexes),
                "indexes": [],
                "problematic_indexes": [],
                "email_indexes": [],
            }

            for idx in indexes:
                index_info = {
                    "name": idx.get("name"),
                    "key": idx.get("key"),
                    "unique": idx.get("unique", False),
                    "sparse": idx.get("sparse", False),
                    "partialFilterExpression": idx.get("partialFilterExpression"),
                }
                index_analysis["indexes"].append(index_info)

                # Check for email-related indexes
                key_fields = list(idx.get("key", {}).keys())
                if "email" in key_fields:
                    index_analysis["email_indexes"].append(index_info)

                    # Check if this is a problematic email index
                    if (
                        idx.get("unique", False)
                        and "email" in key_fields
                        and not idx.get("partialFilterExpression")
                    ):
                        index_analysis["problematic_indexes"].append(index_info)
                        self.logger.warning(
                            f"⚠️ Found problematic email index: {idx.get('name')}"
                        )

            # Log analysis results
            self.logger.info(f"Found {len(indexes)} total indexes")
            self.logger.info(
                f"Found {len(index_analysis['email_indexes'])} email-related indexes"
            )
            self.logger.info(
                f"Found {len(index_analysis['problematic_indexes'])} problematic indexes"
            )

            for idx in index_analysis["email_indexes"]:
                self.logger.info(
                    f"Email index: {idx['name']} - Unique: {idx['unique']}, "
                    f"Partial: {bool(idx['partialFilterExpression'])}"
                )

            return index_analysis

        except Exception as e:
            self.logger.error(f"Error analyzing indexes: {e}")
            return {"error": str(e)}

    def analyze_data_conflicts(self) -> Dict[str, Any]:
        """Analyze data that could cause duplicate key conflicts."""
        self.logger.info("🔍 Analyzing data for potential conflicts...")

        try:
            leads_collection = self.db[self.leads_collection_name]

            # Count total documents
            total_docs = leads_collection.count_documents({})

            # Count documents with null emails
            null_email_count = leads_collection.count_documents(
                {"$or": [{"email": None}, {"email": {"$exists": False}}, {"email": ""}]}
            )

            # Count documents with non-null emails
            non_null_email_count = leads_collection.count_documents(
                {"email": {"$exists": True, "$ne": None, "$ne": ""}}
            )

            # Check for duplicate emails (non-null)
            pipeline = [
                {"$match": {"email": {"$exists": True, "$ne": None, "$ne": ""}}},
                {"$group": {"_id": "$email", "count": {"$sum": 1}}},
                {"$match": {"count": {"$gt": 1}}},
            ]
            duplicate_emails = list(leads_collection.aggregate(pipeline))

            # Check for duplicate name+email combinations
            name_email_pipeline = [
                {
                    "$match": {
                        "email": {"$exists": True, "$ne": None, "$ne": ""},
                        "name": {"$exists": True, "$ne": None, "$ne": ""},
                    }
                },
                {
                    "$group": {
                        "_id": {"email": "$email", "name": "$name"},
                        "count": {"$sum": 1},
                    }
                },
                {"$match": {"count": {"$gt": 1}}},
            ]
            duplicate_name_email = list(leads_collection.aggregate(name_email_pipeline))

            analysis = {
                "total_documents": total_docs,
                "null_email_count": null_email_count,
                "non_null_email_count": non_null_email_count,
                "duplicate_emails": len(duplicate_emails),
                "duplicate_name_email_combinations": len(duplicate_name_email),
                "sample_duplicate_emails": duplicate_emails[:5]
                if duplicate_emails
                else [],
                "null_email_percentage": (null_email_count / total_docs * 100)
                if total_docs > 0
                else 0,
            }

            self.logger.info(f"Total documents: {total_docs:,}")
            self.logger.info(
                f"Documents with null emails: {null_email_count:,} ({analysis['null_email_percentage']:.1f}%)"
            )
            self.logger.info(
                f"Documents with non-null emails: {non_null_email_count:,}"
            )
            self.logger.info(f"Duplicate email addresses: {len(duplicate_emails)}")
            self.logger.info(
                f"Duplicate name+email combinations: {len(duplicate_name_email)}"
            )

            if duplicate_emails:
                self.logger.warning("⚠️ Found duplicate email addresses:")
                for dup in duplicate_emails[:5]:
                    self.logger.warning(
                        f"  - Email '{dup['_id']}': {dup['count']} occurrences"
                    )

            return analysis

        except Exception as e:
            self.logger.error(f"Error analyzing data conflicts: {e}")
            return {"error": str(e)}

    def check_migration_state(self) -> Dict[str, Any]:
        """Check the current state of migration."""
        self.logger.info("🔍 Checking migration state...")

        try:
            leads_collection = self.db[self.leads_collection_name]

            # Count migrated documents by source
            migration_sources = [
                "researchers_input",
                "scientific_authors",
                "extracted_personnel_data_v4",
            ]
            migration_stats = {}

            for source in migration_sources:
                count = leads_collection.count_documents({"migrated_from": source})
                migration_stats[source] = count
                self.logger.info(f"Documents migrated from {source}: {count:,}")

            # Check for documents without migration metadata
            no_migration_metadata = leads_collection.count_documents(
                {"migrated_from": {"$exists": False}}
            )
            migration_stats["no_migration_metadata"] = no_migration_metadata

            self.logger.info(
                f"Documents without migration metadata: {no_migration_metadata:,}"
            )

            return migration_stats

        except Exception as e:
            self.logger.error(f"Error checking migration state: {e}")
            return {"error": str(e)}

    def test_index_operations(self) -> Dict[str, Any]:
        """Test problematic index operations to identify specific issues."""
        self.logger.info("🔍 Testing index operations...")

        test_results = {
            "can_create_email_unique_index": False,
            "can_create_email_partial_index": False,
            "can_create_compound_email_name_index": False,
            "errors": [],
        }

        try:
            leads_collection = self.db[self.leads_collection_name]

            # Test 1: Try to create a unique email index (should fail if null values exist)
            try:
                # Use a temporary index name for testing
                leads_collection.create_index(
                    [("email", 1)], unique=True, name="test_email_unique"
                )
                leads_collection.drop_index("test_email_unique")
                test_results["can_create_email_unique_index"] = True
                self.logger.info("✓ Can create unique email index")
            except pymongo_errors.DuplicateKeyError as e:
                test_results["errors"].append(f"Unique email index fails: {e}")
                self.logger.warning(f"⚠️ Cannot create unique email index: {e}")
            except Exception as e:
                test_results["errors"].append(f"Unique email index error: {e}")
                self.logger.error(f"Error testing unique email index: {e}")

            # Test 2: Try to create a partial unique email index
            try:
                leads_collection.create_index(
                    [("email", 1)],
                    unique=True,
                    partialFilterExpression={"email": {"$exists": True, "$ne": None}},
                    name="test_email_partial",
                )
                leads_collection.drop_index("test_email_partial")
                test_results["can_create_email_partial_index"] = True
                self.logger.info("✓ Can create partial unique email index")
            except Exception as e:
                test_results["errors"].append(f"Partial email index error: {e}")
                self.logger.error(f"Error testing partial email index: {e}")

            # Test 3: Try to create compound email+name index with partial filter
            try:
                leads_collection.create_index(
                    [("email", 1), ("name", 1)],
                    unique=True,
                    partialFilterExpression={"email": {"$exists": True, "$ne": None}},
                    name="test_email_name_compound",
                )
                leads_collection.drop_index("test_email_name_compound")
                test_results["can_create_compound_email_name_index"] = True
                self.logger.info(
                    "✓ Can create compound email+name index with partial filter"
                )
            except Exception as e:
                test_results["errors"].append(f"Compound email+name index error: {e}")
                self.logger.error(f"Error testing compound email+name index: {e}")

            return test_results

        except Exception as e:
            self.logger.error(f"Error testing index operations: {e}")
            test_results["errors"].append(f"General error: {e}")
            return test_results

    def run_full_diagnosis(self) -> Dict[str, Any]:
        """Run complete diagnostic analysis."""
        self.logger.info("=" * 70)
        self.logger.info("MONGODB DUPLICATE KEY ERROR DIAGNOSIS")
        self.logger.info("=" * 70)

        diagnosis_results = {
            "timestamp": "2025-01-24",
            "database_connection": False,
            "index_analysis": {},
            "data_analysis": {},
            "migration_state": {},
            "index_tests": {},
            "recommendations": [],
        }

        # Step 1: Check database connection
        diagnosis_results["database_connection"] = self.check_database_connection()
        if not diagnosis_results["database_connection"]:
            return diagnosis_results

        # Step 2: Analyze existing indexes
        diagnosis_results["index_analysis"] = self.analyze_existing_indexes()

        # Step 3: Analyze data conflicts
        diagnosis_results["data_analysis"] = self.analyze_data_conflicts()

        # Step 4: Check migration state
        diagnosis_results["migration_state"] = self.check_migration_state()

        # Step 5: Test index operations
        diagnosis_results["index_tests"] = self.test_index_operations()

        # Step 6: Generate recommendations
        diagnosis_results["recommendations"] = self.generate_recommendations(
            diagnosis_results
        )

        # Summary
        self.logger.info("=" * 70)
        self.logger.info("DIAGNOSIS SUMMARY")
        self.logger.info("=" * 70)

        for rec in diagnosis_results["recommendations"]:
            self.logger.info(f"💡 {rec}")

        return diagnosis_results

    def generate_recommendations(self, diagnosis_results: Dict[str, Any]) -> List[str]:
        """Generate recommendations based on diagnosis results."""
        recommendations = []

        # Check for problematic indexes
        if diagnosis_results.get("index_analysis", {}).get("problematic_indexes"):
            recommendations.append(
                "CRITICAL: Drop problematic unique email indexes without partial filters before migration"
            )

        # Check for null email conflicts
        data_analysis = diagnosis_results.get("data_analysis", {})
        if data_analysis.get("null_email_count", 0) > 1:
            recommendations.append(
                f"HIGH: {data_analysis.get('null_email_count')} documents with null emails will conflict with unique indexes"
            )

        # Check for duplicate emails
        if data_analysis.get("duplicate_emails", 0) > 0:
            recommendations.append(
                f"HIGH: {data_analysis.get('duplicate_emails')} duplicate email addresses need deduplication"
            )

        # Check index test failures
        index_tests = diagnosis_results.get("index_tests", {})
        if not index_tests.get("can_create_email_partial_index", False):
            recommendations.append(
                "MEDIUM: Cannot create partial email index - check for data conflicts"
            )

        # Migration state recommendations
        migration_state = diagnosis_results.get("migration_state", {})
        if migration_state.get("no_migration_metadata", 0) > 0:
            recommendations.append(
                "LOW: Some documents lack migration metadata - consider cleanup"
            )

        return recommendations


def main():
    """Main entry point for the diagnostic script."""
    # Setup logging
    setup_logging(level=logging.INFO)
    logger = logging.getLogger(__name__)

    try:
        # Create and run diagnostic
        diagnostic = DuplicateKeyDiagnostic()
        results = diagnostic.run_full_diagnosis()

        if results.get("database_connection", False):
            logger.info("✅ Diagnosis completed successfully")
            return 0
        else:
            logger.error("❌ Diagnosis failed - database connection issues")
            return 1

    except KeyboardInterrupt:
        logger.info("Diagnosis interrupted by user")
        return 1
    except Exception as e:
        logger.error(f"Unexpected error during diagnosis: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    exit(main())
