"""
Data Migration Service

This service provides reusable business logic for data transformation and migration
operations. It was extracted from various maintenance scripts (`scripts/`) to ensure
that critical data transformation logic is modular, reusable, and testable.

Why this service exists:
- To centralize the logic for transforming legacy data structures (e.g.,
  `scientific_articles`, `scientific_authors`) into the new, optimized schemas
  (e.g., `articles`, `leads`).
- To provide a consistent and reliable way to perform data consolidation,
  reducing the risk of errors during manual script execution.
- To abstract the complexities of data migration (e.g., schema mapping,
  deduplication logic, validation) from the main application and CLI.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pymongo import UpdateOne

from src.shared import mongo_handler

logger = logging.getLogger(__name__)


class DataMigrationService:
    """
    Service for handling data migration and transformation operations.

    This class encapsulates the logic for transforming and consolidating data
    from older, disparate collections into the new, unified `articles` and `leads`
    collections, which are optimized for downstream enrichment and analysis.
    """

    def __init__(self):
        """Initializes the DataMigrationService and gets a database connection."""
        self.db = mongo_handler.get_db()

    def transform_article_document(
        self, article: Dict, source_collection: str
    ) -> Optional[Dict]:
        """
        Transforms a single article document to the new, optimized schema.

        This function maps fields from the old article schemas (from collections
        like `scientific_articles`) to the new `articles` collection schema. It
        standardizes fields and preserves important legacy data.

        Args:
            article: The source article document to transform.
            source_collection: The name of the source collection, for provenance.

        Returns:
            A dictionary representing the transformed article, or None if the
            source article is invalid (e.g., missing a DOI).
        """
        try:
            # Articles require at least a title to be valid for migration
            title = article.get("title", "").strip()
            if not title:
                return None

            # DOI is now optional - articles without DOI can still be migrated
            doi = article.get("doi")

            # Create the optimized article document, mapping old fields to new ones
            transformed = {
                "doi": doi,  # DOI is optional
                "title": title,
                "abstract": article.get("abstract", ""),
                "publication_date": article.get("publication_date"),
                "journal": article.get("journal", ""),
                "author_ids": [],  # To be populated after lead consolidation
                "organization_ids": [],  # To be populated after organization linking
                "keywords": article.get("keywords", []),
                "categories": article.get("categories", []),
                "source_collection": source_collection,  # For data provenance
                "created_at": datetime.now(timezone.utc),
                "original_id": str(article.get("_id")),
                # Preserve additional potentially useful fields
                "pmid": article.get("pmid"),
                "arxiv_id": article.get("arxiv_id"),
                "pmc_id": article.get("pmc_id"),
                "mesh_headings": article.get("mesh_headings", []),
                "publication_types": article.get("publication_types", []),
            }

            return transformed

        except Exception as e:
            logger.error(f"Error transforming article document: {e}")
            return None

    def transform_lead_document(
        self, person: Dict, source_collection: str, source_type: str
    ) -> Optional[Dict]:
        """
        Transforms a person/author document to the new, optimized `leads` schema.

        This function consolidates data from various source collections
        (`researchers_input`, `extracted_personnel_data`, `scientific_authors`)
        into a single, unified `leads` document structure.

        Args:
            person: The source person or author document.
            source_collection: The name of the source collection for provenance.
            source_type: The type of source data (e.g., 'initial_input',
                         'website_extraction', 'article_author').

        Returns:
            A dictionary representing the transformed lead, or None if the
            source document is invalid (e.g., missing a name).
        """
        try:
            name = person.get("name", "").strip()
            if not name:
                return None

            # Map source types to a standardized pipeline status
            pipeline_status_map = {
                "initial_input": "initial_input",
                "website_extraction": "data_extracted",
                "article_author": "complete",
            }

            # Create the optimized lead document
            transformed = {
                "name": name,
                "email": person.get("email", "").strip() or None,
                "job_title": person.get("role") or person.get("job_title", ""),
                "linkedin_url": person.get("linkedin_url", "").strip() or None,
                "research_fields": person.get("research_fields", []) or [],
                "source_urls": [],
                "pipeline_status": pipeline_status_map.get(source_type, "complete"),
                "organization_ids": [],  # To be populated during organization linking
                "article_ids": [],  # To be populated during article linking
                "data_completeness_score": person.get("data_completeness_score", 0),
                "fit_score": person.get("fit_score", 0),
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
                "source_collection": source_collection,
                "original_id": str(person.get("_id")),
                # Preserve potentially useful source-specific fields
                "extracted_from_url": person.get("source_lab_url"),
                "article_doi": person.get("article_doi"),
                "affiliation": person.get("affiliation", ""),
                "phone": person.get("phone", ""),
                "address": person.get("address", ""),
                "publications": person.get("publications", []),
            }

            # Add structured source URLs for better tracking
            if person.get("source_lab_url"):
                transformed["source_urls"].append(
                    {
                        "url": person["source_lab_url"],
                        "source_type": "lab_website",
                        "extracted_at": datetime.now(timezone.utc),
                    }
                )

            # For researchers from initial input, try to extract a URL from the affiliation
            if source_type == "initial_input" and person.get("affiliation"):
                affiliation = person.get("affiliation", "").strip()
                if affiliation and ("http" in affiliation or "www." in affiliation):
                    transformed["source_urls"].append(
                        {
                            "url": affiliation,
                            "source_type": "profile_page",
                            "extracted_at": datetime.now(timezone.utc),
                        }
                    )

            return transformed

        except Exception as e:
            logger.error(f"Error transforming lead document: {e}")
            return None

    def transform_organization_document(self, org: Dict) -> Optional[Dict]:
        """
        Transforms an organization document to the new, optimized schema.

        This ensures that all organization documents, regardless of their original
        source, conform to a standardized structure.

        Args:
            org: The source organization document.

        Returns:
            A dictionary representing the transformed organization, or None on error.
        """
        try:
            # Ensure required fields exist and add any missing optimized fields
            optimized = {
                "name": org.get("name", "").strip(),
                "ror_id": org.get("ror_id", "").strip() or None,
                "website_url": org.get("website_url", "").strip() or None,
                "organization_type": org.get("organization_type", "unknown"),
                "created_at": org.get("created_at") or datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
                # Additional potentially useful fields
                "location": org.get("location", ""),
                "country": org.get("country", ""),
                "member_count": org.get("member_count", 0),
                "canonical_name": org.get("canonical_name")
                or org.get("name", "").strip(),
                "name_variations": org.get("name_variations", []),
            }

            return optimized

        except Exception as e:
            logger.error(f"Error transforming organization document: {e}")
            return None

    def consolidate_articles_from_collections(
        self,
        source_collections: List[str],
        target_collection: str = "articles",
        batch_size: int = 1000,
    ) -> Dict[str, int]:
        """
        Consolidates articles from multiple source collections into a single target collection.

        This method uses `bulk_write` for efficient database operations, processing
        articles in batches to manage memory usage. It uses `UpdateOne` with
        `upsert=True` on the DOI to prevent duplicate entries.

        Args:
            source_collections: A list of source collection names to pull articles from.
            target_collection: The name of the target collection for consolidated articles.
            batch_size: The number of documents to process in each batch.

        Returns:
            A dictionary of statistics about the consolidation process.
        """
        stats = {"articles_processed": 0, "articles_consolidated": 0, "errors": 0}

        target_coll = self.db[target_collection]

        for source_collection_name in source_collections:
            if source_collection_name not in self.db.list_collection_names():
                logger.info(
                    f"Collection '{source_collection_name}' not found, skipping..."
                )
                continue

            source_collection = self.db[source_collection_name]
            article_count = source_collection.count_documents({})
            logger.info(
                f"Processing {article_count} articles from '{source_collection_name}'"
            )

            operations = []
            for article in source_collection.find():
                try:
                    stats["articles_processed"] += 1

                    consolidated_article = self.transform_article_document(
                        article, source_collection_name
                    )
                    if consolidated_article:
                        # Use UpdateOne with upsert to insert if not exists
                        # Use DOI if available, otherwise use title for deduplication
                        if consolidated_article.get("doi"):
                            filter_query = {"doi": consolidated_article["doi"]}
                        else:
                            filter_query = {
                                "title": consolidated_article["title"],
                                "doi": {"$exists": False},
                            }

                        operations.append(
                            UpdateOne(
                                filter_query,
                                {"$setOnInsert": consolidated_article},
                                upsert=True,
                            )
                        )

                        # Process in batches for efficiency
                        if len(operations) >= batch_size:
                            result = target_coll.bulk_write(operations, ordered=False)
                            stats["articles_consolidated"] += (
                                result.upserted_count + result.modified_count
                            )
                            operations = []

                except Exception as e:
                    logger.error(f"Error processing article {article.get('_id')}: {e}")
                    stats["errors"] += 1

            # Process any remaining operations in the last batch
            if operations:
                result = target_coll.bulk_write(operations, ordered=False)
                stats["articles_consolidated"] += (
                    result.upserted_count + result.modified_count
                )

        logger.info(f"Articles consolidation completed: {stats}")
        return stats

    def consolidate_leads_from_collections(
        self,
        source_collections: List[tuple],
        target_collection: str = "leads",
        batch_size: int = 1000,
    ) -> Dict[str, int]:
        """
        Consolidates leads from multiple source collections into a single target collection.

        This method uses email for deduplication where available, falling back to
        the person's name. It processes documents in batches for efficiency.

        Args:
            source_collections: A list of tuples, where each tuple contains the
                                (collection_name, source_type).
            target_collection: The name of the target collection for consolidated leads.
            batch_size: The number of documents to process in each batch.

        Returns:
            A dictionary of statistics about the consolidation process.
        """
        stats = {"leads_processed": 0, "leads_consolidated": 0, "errors": 0}

        target_coll = self.db[target_collection]

        for source_collection_name, source_type in source_collections:
            if source_collection_name not in self.db.list_collection_names():
                logger.info(
                    f"Collection '{source_collection_name}' not found, skipping..."
                )
                continue

            source_collection = self.db[source_collection_name]
            person_count = source_collection.count_documents({})
            logger.info(
                f"Processing {person_count} people from '{source_collection_name}'"
            )

            operations = []
            for person in source_collection.find():
                try:
                    stats["leads_processed"] += 1

                    consolidated_lead = self.transform_lead_document(
                        person, source_collection_name, source_type
                    )
                    if consolidated_lead:
                        # Use email for deduplication if available, otherwise use name
                        filter_query = {}
                        if consolidated_lead.get("email"):
                            filter_query = {"email": consolidated_lead["email"]}
                        else:
                            filter_query = {
                                "name": consolidated_lead["name"],
                                "email": {"$exists": False},
                            }

                        operations.append(
                            UpdateOne(
                                filter_query,
                                {"$setOnInsert": consolidated_lead},
                                upsert=True,
                            )
                        )

                        # Process in batches
                        if len(operations) >= batch_size:
                            result = target_coll.bulk_write(operations, ordered=False)
                            stats["leads_consolidated"] += (
                                result.upserted_count + result.modified_count
                            )
                            operations = []

                except Exception as e:
                    logger.error(f"Error processing person {person.get('_id')}: {e}")
                    stats["errors"] += 1

            # Process remaining operations
            if operations:
                result = target_coll.bulk_write(operations, ordered=False)
                stats["leads_consolidated"] += (
                    result.upserted_count + result.modified_count
                )

        logger.info(f"Leads consolidation completed: {stats}")
        return stats

    def validate_data_migration(
        self, source_collections: List[str], target_collections: List[str]
    ) -> Dict[str, Any]:
        """
        Validates that the data migration was successful by comparing document counts.

        This provides a basic sanity check to ensure that data was not lost
        during the migration process.

        Args:
            source_collections: A list of source collection names.
            target_collections: A list of target collection names.

        Returns:
            A dictionary containing validation results, including document counts
            and any issues found.
        """
        validation_results = {
            "source_document_counts": {},
            "target_document_counts": {},
            "migration_reasonable": True,
            "issues": [],
        }

        try:
            # Count documents in all source collections
            total_source_docs = 0
            for collection_name in source_collections:
                if collection_name in self.db.list_collection_names():
                    count = self.db[collection_name].count_documents({})
                    validation_results["source_document_counts"][
                        collection_name
                    ] = count
                    total_source_docs += count
                else:
                    validation_results["issues"].append(
                        f"Source collection '{collection_name}' not found"
                    )

            # Count documents in all target collections
            total_target_docs = 0
            for collection_name in target_collections:
                if collection_name in self.db.list_collection_names():
                    count = self.db[collection_name].count_documents({})
                    validation_results["target_document_counts"][
                        collection_name
                    ] = count
                    total_target_docs += count
                else:
                    validation_results["issues"].append(
                        f"Target collection '{collection_name}' not found"
                    )

            # Basic reasonableness check: if there were source docs, there should be target docs
            if total_target_docs == 0 and total_source_docs > 0:
                validation_results["migration_reasonable"] = False
                validation_results["issues"].append(
                    "No documents found in target collections despite source data"
                )

            validation_results["total_source_documents"] = total_source_docs
            validation_results["total_target_documents"] = total_target_docs

            logger.info(f"Migration validation completed: {validation_results}")

        except Exception as e:
            logger.error(f"Error during migration validation: {e}")
            validation_results["issues"].append(f"Validation error: {str(e)}")
            validation_results["migration_reasonable"] = False

        return validation_results
