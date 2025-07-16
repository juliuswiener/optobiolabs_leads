"""
Database Analysis Service

This service provides reusable business logic for database analysis, health checking,
and data quality assessment. It was extracted from various maintenance scripts to
create a centralized, reusable, and testable module for database introspection.

Why this service exists:
- To provide a standardized way to assess the state and quality of the MongoDB
  database, independent of any single application component.
- To encapsulate complex database queries (e.g., for schema analysis, redundancy
  checks) into clean, well-defined methods.
- To support both automated reporting and ad-hoc analysis of the database's
  structure, content, and health.
"""

import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional

from src.shared import mongo_handler

logger = logging.getLogger(__name__)


class DatabaseAnalysisService:
    """
    Service for analyzing database state and data quality.

    This class provides methods to perform various database analysis tasks,
    such as analyzing collection metadata, checking for data redundancy,
    inspecting indexes, and assessing overall data quality.
    """

    def __init__(self):
        """Initializes the DatabaseAnalysisService and gets a database connection."""
        self.db = mongo_handler.get_db()

    def analyze_collections(self) -> Dict[str, Any]:
        """
        Analyzes the current collections in the database.

        This method provides a high-level overview of the database, returning
        key metadata for each collection, including document counts, storage sizes,
        and index information.

        Returns:
            A dictionary where keys are collection names and values are dictionaries
            containing metadata for each collection.
        """
        collections = {}

        try:
            collection_names = self.db.list_collection_names()

            for collection_name in collection_names:
                collection = self.db[collection_name]
                count = collection.count_documents({})

                # Get estimated storage size and average document size using collStats
                try:
                    stats = self.db.command("collStats", collection_name)
                    size_mb = stats.get("storageSize", 0) / (1024 * 1024)
                    avg_doc_size = stats.get("avgObjSize", 0)
                except Exception as e:
                    logger.warning(
                        f"Could not get stats for collection {collection_name}: {e}"
                    )
                    size_mb = 0
                    avg_doc_size = 0

                collections[collection_name] = {
                    "document_count": count,
                    "storage_size_mb": round(size_mb, 2),
                    "avg_doc_size": avg_doc_size,
                    "indexes": len(list(collection.list_indexes())),
                }

        except Exception as e:
            logger.error(f"Error analyzing collections: {e}")

        return collections

    def analyze_data_redundancy(self) -> Dict[str, Any]:
        """
        Analyzes data redundancy between related collections.

        This method is crucial for identifying opportunities for data consolidation.
        It checks for overlapping data between legacy and new collections (e.g.,
        `scientific_articles` vs. `articles`) and provides recommendations.

        Returns:
            A dictionary containing redundancy analysis and consolidation recommendations.
        """
        redundancy = {
            "articles_redundancy": {},
            "personnel_redundancy": {},
            "recommendations": [],
        }

        try:
            # Check for redundancy in articles collections based on DOI
            articles_collections = [
                "scientific_articles",
                "research_articles",
                "articles",
            ]
            articles_data = {}

            for coll_name in articles_collections:
                if coll_name in self.db.list_collection_names():
                    collection = self.db[coll_name]
                    articles_data[coll_name] = {
                        "total_count": collection.count_documents({}),
                        "with_doi": collection.count_documents(
                            {"doi": {"$exists": True, "$ne": None, "$ne": ""}}
                        ),
                        "unique_dois": len(
                            collection.distinct(
                                "doi",
                                {"doi": {"$exists": True, "$ne": None, "$ne": ""}},
                            )
                        ),
                    }

            redundancy["articles_redundancy"] = articles_data

            # Check for redundancy in personnel/author collections based on email and name
            personnel_collections = [
                "researchers_input",
                "extracted_personnel_data",
                "scientific_authors",
                "leads",
            ]
            personnel_data = {}

            for coll_name in personnel_collections:
                if coll_name in self.db.list_collection_names():
                    collection = self.db[coll_name]
                    personnel_data[coll_name] = {
                        "total_count": collection.count_documents({}),
                        "with_email": collection.count_documents(
                            {"email": {"$exists": True, "$ne": None, "$ne": ""}}
                        ),
                        "unique_emails": len(
                            collection.distinct(
                                "email",
                                {"email": {"$exists": True, "$ne": None, "$ne": ""}},
                            )
                        ),
                        "unique_names": len(
                            collection.distinct(
                                "name",
                                {"name": {"$exists": True, "$ne": None, "$ne": ""}},
                            )
                        ),
                    }

            redundancy["personnel_redundancy"] = personnel_data

            # Generate consolidation recommendations based on redundancy findings
            source_articles = [
                name
                for name in articles_collections
                if name in articles_data and name != "articles"
            ]
            if len(source_articles) > 0 and "articles" not in articles_data:
                redundancy["recommendations"].append(
                    "Consolidate articles collections into single 'articles' collection"
                )

            source_personnel = [
                name
                for name in personnel_collections
                if name in personnel_data and name != "leads"
            ]
            if len(source_personnel) > 0 and "leads" not in personnel_data:
                redundancy["recommendations"].append(
                    "Consolidate personnel collections into single 'leads' collection"
                )

        except Exception as e:
            logger.error(f"Error analyzing redundancy: {e}")

        return redundancy

    def analyze_indexes(self) -> Dict[str, Any]:
        """
        Analyzes the indexes for all collections in the database.

        This method provides a detailed report on the indexing strategy for each
        collection, which is essential for diagnosing performance issues and
        optimizing queries.

        Returns:
            A dictionary with index information for each collection.
        """
        index_analysis = {}

        try:
            for collection_name in self.db.list_collection_names():
                collection = self.db[collection_name]
                indexes = list(collection.list_indexes())

                index_info = []
                for index in indexes:
                    index_info.append(
                        {
                            "name": index.get("name"),
                            "keys": list(index.get("key", {}).keys()),
                            "unique": index.get("unique", False),
                            "sparse": index.get("sparse", False),
                            "background": index.get("background", False),
                        }
                    )

                index_analysis[collection_name] = {
                    "total_indexes": len(indexes),
                    "indexes": index_info,
                }

        except Exception as e:
            logger.error(f"Error analyzing indexes: {e}")

        return index_analysis

    def analyze_data_quality(
        self, collections_to_check: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Analyzes the data quality for a given list of collections.

        This method checks for data completeness (presence of critical fields)
        and identifies potential data integrity issues like duplicate entries.

        Args:
            collections_to_check: An optional list of collection names to analyze.
                                  If None, a default list of common collections is used.

        Returns:
            A dictionary containing data quality metrics for each checked collection.
        """
        if collections_to_check is None:
            collections_to_check = [
                "scientific_articles",
                "research_articles",
                "articles",
                "researchers_input",
                "scientific_authors",
                "extracted_personnel_data",
                "leads",
                "organizations",
            ]

        quality_analysis = {}

        try:
            for collection_name in collections_to_check:
                if collection_name not in self.db.list_collection_names():
                    continue

                collection = self.db[collection_name]
                total_docs = collection.count_documents({})

                quality_metrics = {
                    "total_documents": total_docs,
                    "completeness": {},
                    "issues": [],
                }

                if total_docs > 0:
                    # Check for missing critical fields based on collection type
                    if "article" in collection_name.lower():
                        quality_metrics["completeness"]["with_title"] = (
                            collection.count_documents(
                                {"title": {"$exists": True, "$ne": ""}}
                            )
                            / total_docs
                        )
                        quality_metrics["completeness"]["with_doi"] = (
                            collection.count_documents(
                                {"doi": {"$exists": True, "$ne": ""}}
                            )
                            / total_docs
                        )

                        # Check for duplicate DOIs, a key data integrity issue
                        dois = collection.distinct(
                            "doi", {"doi": {"$exists": True, "$ne": ""}}
                        )
                        doi_count = collection.count_documents(
                            {"doi": {"$exists": True, "$ne": ""}}
                        )
                        if len(dois) < doi_count:
                            quality_metrics["issues"].append("Duplicate DOIs detected")

                    elif any(
                        x in collection_name.lower()
                        for x in ["author", "personnel", "lead", "researcher"]
                    ):
                        quality_metrics["completeness"]["with_name"] = (
                            collection.count_documents(
                                {"name": {"$exists": True, "$ne": ""}}
                            )
                            / total_docs
                        )
                        quality_metrics["completeness"]["with_email"] = (
                            collection.count_documents(
                                {"email": {"$exists": True, "$ne": ""}}
                            )
                            / total_docs
                        )

                        # Check for duplicate emails
                        emails = collection.distinct(
                            "email", {"email": {"$exists": True, "$ne": ""}}
                        )
                        email_count = collection.count_documents(
                            {"email": {"$exists": True, "$ne": ""}}
                        )
                        if len(emails) < email_count:
                            quality_metrics["issues"].append(
                                "Duplicate emails detected"
                            )

                    elif "organization" in collection_name.lower():
                        quality_metrics["completeness"]["with_name"] = (
                            collection.count_documents(
                                {"name": {"$exists": True, "$ne": ""}}
                            )
                            / total_docs
                        )
                        quality_metrics["completeness"]["with_ror_id"] = (
                            collection.count_documents(
                                {"ror_id": {"$exists": True, "$ne": ""}}
                            )
                            / total_docs
                        )

                        # Check for duplicate organization names
                        names = collection.distinct(
                            "name", {"name": {"$exists": True, "$ne": ""}}
                        )
                        name_count = collection.count_documents(
                            {"name": {"$exists": True, "$ne": ""}}
                        )
                        if len(names) < name_count:
                            quality_metrics["issues"].append(
                                "Duplicate organization names detected"
                            )

                quality_analysis[collection_name] = quality_metrics

        except Exception as e:
            logger.error(f"Error analyzing data quality: {e}")

        return quality_analysis

    def get_collection_schemas(
        self, collections: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Analyzes the schema structure of collections by sampling documents.

        This method helps understand the fields present in each collection, which is
        essential for schema management and identifying inconsistencies.

        Args:
            collections: An optional list of collection names to analyze.
                         If None, a default list of common collections is used.

        Returns:
            A dictionary with schema information (field names) for each collection.
        """
        if collections is None:
            collections = [
                "scientific_articles",
                "research_articles",
                "articles",
                "researchers_input",
                "scientific_authors",
                "extracted_personnel_data",
                "leads",
                "organizations",
            ]

        schema_analysis = {}

        try:
            for collection_name in collections:
                if collection_name not in self.db.list_collection_names():
                    continue

                collection = self.db[collection_name]

                # Use an aggregation pipeline to efficiently get all unique field names
                try:
                    pipeline = [
                        {"$project": {"fields": {"$objectToArray": "$$ROOT"}}},
                        {"$unwind": "$fields"},
                        {"$group": {"_id": "$fields.k"}},
                        {"$sort": {"_id": 1}},
                    ]

                    fields = [doc["_id"] for doc in collection.aggregate(pipeline)]

                    schema_analysis[collection_name] = {
                        "total_fields": len(fields),
                        "fields": fields,
                    }
                except Exception as e:
                    logger.warning(
                        f"Could not analyze schema for {collection_name} using aggregation: {e}"
                    )
                    # Fallback to sampling a few documents if aggregation fails
                    sample_docs = list(collection.find().limit(5))
                    all_fields = set()
                    for doc in sample_docs:
                        all_fields.update(doc.keys())

                    schema_analysis[collection_name] = {
                        "total_fields": len(all_fields),
                        "fields": sorted(list(all_fields)),
                        "note": "Schema derived from document sampling due to aggregation failure",
                    }

        except Exception as e:
            logger.error(f"Error analyzing schemas: {e}")

        return schema_analysis

    def assess_migration_readiness(
        self, source_collections: List[str], target_collections: List[str]
    ) -> Dict[str, Any]:
        """
        Assesses the readiness of the database for a data migration.

        This method performs several checks to determine if a data migration can
        proceed, identifying potential blocking issues and warnings.

        Args:
            source_collections: A list of source collection names for the migration.
            target_collections: A list of target collection names for the migration.

        Returns:
            A dictionary with a comprehensive migration readiness assessment.
        """
        readiness = {
            "overall_status": "ready",
            "blocking_issues": [],
            "warnings": [],
            "recommendations": [],
            "estimated_documents_to_migrate": 0,
        }

        try:
            # Test MongoDB connection first
            mongo_handler.get_mongo_client().admin.command("ping")

            # Check for the existence of critical source collections
            collections_info = self.analyze_collections()

            found_collections = [
                coll for coll in source_collections if coll in collections_info
            ]
            if not found_collections:
                readiness["warnings"].append(
                    "No source collections found for migration"
                )

            # Check data quality of source collections
            quality_analysis = self.analyze_data_quality(source_collections)
            for collection_name, quality in quality_analysis.items():
                if quality["issues"]:
                    readiness["warnings"].append(
                        f"Data quality issues in {collection_name}: {', '.join(quality['issues'])}"
                    )

            # Check for data redundancy and generate recommendations
            redundancy_analysis = self.analyze_data_redundancy()
            if redundancy_analysis["recommendations"]:
                readiness["recommendations"].extend(
                    redundancy_analysis["recommendations"]
                )

            # Estimate the number of documents to be migrated
            total_docs_to_migrate = 0
            for coll_name in source_collections:
                if coll_name in collections_info:
                    total_docs_to_migrate += collections_info[coll_name][
                        "document_count"
                    ]

            readiness["estimated_documents_to_migrate"] = total_docs_to_migrate

            if total_docs_to_migrate > 100000:
                readiness["warnings"].append(
                    f"Large migration ({total_docs_to_migrate} documents) - consider running during off-peak hours"
                )

            # Check if target collections already exist and contain data
            for target_coll in target_collections:
                if target_coll in collections_info:
                    doc_count = collections_info[target_coll]["document_count"]
                    if doc_count > 0:
                        readiness["warnings"].append(
                            f"Target collection '{target_coll}' already contains {doc_count} documents"
                        )

        except Exception as e:
            logger.error(f"Error assessing migration readiness: {e}")
            readiness["blocking_issues"].append(f"Assessment error: {str(e)}")
            readiness["overall_status"] = "error"

        # Determine the final overall status based on the checks
        if readiness["blocking_issues"]:
            readiness["overall_status"] = "not_ready"
        elif readiness["warnings"]:
            readiness["overall_status"] = "ready_with_warnings"

        return readiness

    def get_sample_data(
        self, collections: Optional[List[str]] = None, sample_size: int = 2
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Retrieves sample data from specified collections for manual inspection.

        This is useful for developers to quickly see the structure and content
        of documents in various collections.

        Args:
            collections: An optional list of collection names to sample from.
            sample_size: The number of documents to sample from each collection.

        Returns:
            A dictionary where keys are collection names and values are lists
            of sample documents.
        """
        if collections is None:
            collections = [
                "scientific_articles",
                "research_articles",
                "articles",
                "researchers_input",
                "scientific_authors",
                "extracted_personnel_data",
                "leads",
                "organizations",
            ]

        samples = {}

        try:
            for collection_name in collections:
                if collection_name in self.db.list_collection_names():
                    collection = self.db[collection_name]
                    sample_docs = list(collection.find().limit(sample_size))

                    # Convert ObjectIds to strings for cleaner, JSON-serializable output
                    for doc in sample_docs:
                        if "_id" in doc:
                            doc["_id"] = str(doc["_id"])

                    samples[collection_name] = sample_docs

        except Exception as e:
            logger.error(f"Error getting sample data: {e}")

        return samples

    def generate_health_report(self) -> Dict[str, Any]:
        """
        Generates a comprehensive database health report.

        This method aggregates the results of various analysis functions to provide
        a single, holistic view of the database's health, including collection
        stats, redundancy, indexing, and data quality.

        Returns:
            A dictionary containing the complete database health analysis.
        """
        try:
            collections_info = self.analyze_collections()
            redundancy_info = self.analyze_data_redundancy()
            index_info = self.analyze_indexes()
            quality_info = self.analyze_data_quality()

            # Calculate summary statistics
            total_documents = sum(
                info["document_count"] for info in collections_info.values()
            )
            total_storage_mb = sum(
                info["storage_size_mb"] for info in collections_info.values()
            )
            total_indexes = sum(info["indexes"] for info in collections_info.values())

            # Identify and consolidate issues and recommendations
            issues = []
            for collection_name, quality in quality_info.items():
                if quality["issues"]:
                    issues.extend(
                        [f"{collection_name}: {issue}" for issue in quality["issues"]]
                    )

            recommendations = redundancy_info.get("recommendations", [])

            report = {
                "summary": {
                    "total_collections": len(collections_info),
                    "total_documents": total_documents,
                    "total_storage_mb": round(total_storage_mb, 2),
                    "total_indexes": total_indexes,
                    "issues_found": len(issues),
                    "recommendations_count": len(recommendations),
                },
                "collections": collections_info,
                "redundancy_analysis": redundancy_info,
                "index_analysis": index_info,
                "data_quality": quality_info,
                "issues": issues,
                "recommendations": recommendations,
            }

            logger.info(f"Generated database health report: {report['summary']}")
            return report

        except Exception as e:
            logger.error(f"Error generating health report: {e}")
            return {"error": str(e)}
