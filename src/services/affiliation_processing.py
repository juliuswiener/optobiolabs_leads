"""
Affiliation Processing Service for OptoBioLabs Lead Generation Pipeline

This service handles the core logic for processing lead affiliations and upserting
them into the organizations collection. It provides intelligent deduplication,
data migration capabilities, and seamless integration with the existing LLM
and database infrastructure.

Key Features:
- Process StructuredAffiliation objects into organization records
- Intelligent deduplication using AI-powered organization matching
- Support for migrating single affiliation strings to arrays
- Robust error handling and comprehensive logging
- Integration with existing mongo_handler and llm_service

Dependencies:
- split_affiliation_into_components function from LLM service
- StructuredAffiliation model from pydantic_models
- match_organization_names AI function for advanced matching
- mongo_handler for database operations
"""

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId

from src.shared import llm_service, mongo_handler
from src.shared.logging_setup import log_with_context, set_correlation_id
from src.shared.pydantic_models import StructuredAffiliation

logger = logging.getLogger(__name__)


class AffiliationProcessingService:
    """
    Service for processing lead affiliations and managing organization records.

    This service orchestrates the complete workflow for affiliation processing:
    1. Parse affiliation strings into structured components
    2. Find or create organization records with intelligent deduplication
    3. Link leads to their organizations
    4. Support data migration from legacy affiliation formats
    """

    def __init__(self, confidence_threshold: float = 0.8):
        """
        Initialize the AffiliationProcessingService.

        Args:
            confidence_threshold: Minimum confidence score for organization matching (0.0-1.0)
        """
        self.confidence_threshold = confidence_threshold
        self._organization_cache: Dict[
            str, str
        ] = {}  # Cache for organization name -> ID mapping

        logger.info(
            f"AffiliationProcessingService initialized with confidence threshold: {self.confidence_threshold}"
        )

    def process_lead_affiliations(self, lead_id: str) -> Dict[str, Any]:
        """
        Process all affiliations for a specific lead.

        This method handles the complete workflow:
        1. Retrieve lead data from database
        2. Process existing affiliation field (if present)
        3. Migrate to affiliations array format
        4. Parse each affiliation into structured components
        5. Create or update organization records
        6. Link lead to organizations

        Args:
            lead_id: ObjectId string of the lead to process

        Returns:
            Dictionary containing processing statistics and results
        """
        stats = {
            "lead_id": lead_id,
            "affiliations_processed": 0,
            "organizations_created": 0,
            "organizations_matched": 0,
            "links_created": 0,
            "errors": 0,
            "migration_performed": False,
        }

        try:
            # Set correlation ID for tracking
            correlation_id = f"affiliation_proc_{lead_id}_{int(time.time())}"
            set_correlation_id(correlation_id)

            log_with_context(
                logger,
                logging.INFO,
                f"Starting affiliation processing for lead {lead_id}",
                operation="process_lead_affiliations",
                lead_id=lead_id,
            )

            # Retrieve lead data
            lead_object_id = mongo_handler._safe_object_id(lead_id)
            if not lead_object_id:
                logger.error(f"Invalid lead_id format: {lead_id}")
                stats["errors"] += 1
                return stats

            lead_data = mongo_handler.get_leads_by_filter(
                {"_id": lead_object_id}, limit=1
            )
            if not lead_data:
                logger.error(f"Lead not found: {lead_id}")
                stats["errors"] += 1
                return stats

            lead = lead_data[0]

            # Check if migration is needed (single affiliation to array)
            affiliation_strings = self._get_affiliation_strings(lead)
            if self._needs_migration(lead):
                migration_result = self.migrate_lead_affiliation_to_array(lead_id)
                stats["migration_performed"] = migration_result
                if migration_result:
                    # Re-fetch lead data after migration
                    lead_data = mongo_handler.get_leads_by_filter(
                        {"_id": lead_object_id}, limit=1
                    )
                    if lead_data:
                        lead = lead_data[0]
                        affiliation_strings = self._get_affiliation_strings(lead)

            # Process each affiliation string
            for affiliation_string in affiliation_strings:
                if not affiliation_string or not affiliation_string.strip():
                    continue

                try:
                    stats["affiliations_processed"] += 1

                    # Parse affiliation into structured components
                    structured_affiliation = (
                        llm_service.split_affiliation_into_components(
                            affiliation_string
                        )
                    )

                    if not structured_affiliation:
                        logger.warning(
                            f"Failed to parse affiliation: {affiliation_string}"
                        )
                        stats["errors"] += 1
                        continue

                    # Check confidence threshold
                    if (
                        structured_affiliation.confidence_score
                        < self.confidence_threshold
                    ):
                        logger.warning(
                            f"Low confidence ({structured_affiliation.confidence_score}) for affiliation: {affiliation_string}"
                        )

                    # Upsert organization
                    org_result = self.upsert_organization(structured_affiliation)

                    if org_result["success"]:
                        if org_result["created"]:
                            stats["organizations_created"] += 1
                        else:
                            stats["organizations_matched"] += 1

                        # Link lead to organization
                        link_success = self._link_lead_to_organization(
                            lead_id,
                            org_result["organization_id"],
                            structured_affiliation,
                        )

                        if link_success:
                            stats["links_created"] += 1
                        else:
                            stats["errors"] += 1
                    else:
                        stats["errors"] += 1

                except Exception as e:
                    logger.error(
                        f"Error processing affiliation '{affiliation_string}': {e}"
                    )
                    stats["errors"] += 1

            # Mark lead as processed if successful and no errors
            if stats["errors"] == 0 and stats["affiliations_processed"] > 0:
                if self.mark_lead_as_processed(lead_id):
                    logger.info(f"Marked lead {lead_id} as successfully processed")
                else:
                    logger.warning(f"Failed to mark lead {lead_id} as processed")

            log_with_context(
                logger,
                logging.INFO,
                f"Completed affiliation processing for lead {lead_id}",
                operation="process_lead_affiliations",
                lead_id=lead_id,
                processed=stats["affiliations_processed"],
                created=stats["organizations_created"],
                matched=stats["organizations_matched"],
                errors=stats["errors"],
            )

            return stats

        except Exception as e:
            logger.error(
                f"Critical error processing affiliations for lead {lead_id}: {e}"
            )
            stats["errors"] += 1
            return stats

    def upsert_organization(
        self, structured_affiliation: StructuredAffiliation
    ) -> Dict[str, Any]:
        """
        Create or update organization record based on StructuredAffiliation data.

        This method implements intelligent deduplication:
        1. Search for existing organizations using AI matching
        2. If match found, update with new name variations
        3. If no match, create new organization record

        Args:
            structured_affiliation: Parsed affiliation data

        Returns:
            Dictionary with success status, organization_id, and whether it was created
        """
        result = {
            "success": False,
            "organization_id": None,
            "created": False,
            "matched_organization": None,
            "error": None,
        }

        try:
            institution_name = structured_affiliation.institution_name
            if not institution_name or not institution_name.strip():
                result["error"] = "No institution name provided"
                return result

            # Check cache first
            cache_key = institution_name.lower().strip()
            if cache_key in self._organization_cache:
                result["success"] = True
                result["organization_id"] = self._organization_cache[cache_key]
                result["created"] = False
                logger.debug(f"Found organization in cache: {institution_name}")
                return result

            # Search for matching organization
            matching_org = self.find_matching_organization(
                {
                    "name": institution_name,
                    "department": structured_affiliation.department,
                    "city": structured_affiliation.city,
                    "country": structured_affiliation.country,
                }
            )

            if matching_org:
                # Organization exists, update with new variation if needed
                org_id = str(matching_org["_id"])
                self._add_name_variation_if_new(org_id, institution_name)

                # Cache the result
                self._organization_cache[cache_key] = org_id

                result["success"] = True
                result["organization_id"] = org_id
                result["created"] = False
                result["matched_organization"] = matching_org["name"]

                logger.info(
                    f"Matched organization '{institution_name}' to existing '{matching_org['name']}'"
                )
                return result

            # No match found, create new organization
            org_data = self._build_organization_data(structured_affiliation)
            org_id = mongo_handler.store_organization(org_data)

            if org_id:
                # Cache the result
                self._organization_cache[cache_key] = org_id

                result["success"] = True
                result["organization_id"] = org_id
                result["created"] = True

                logger.info(f"Created new organization: {institution_name}")
                return result
            else:
                result["error"] = "Failed to store organization in database"
                return result

        except Exception as e:
            logger.error(
                f"Error upserting organization for '{structured_affiliation.institution_name}': {e}"
            )
            result["error"] = str(e)
            return result

    def find_matching_organization(
        self, affiliation_data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Find matching organization using intelligent matching logic.

        This method implements a multi-stage matching approach:
        1. Exact name match
        2. Name variations match
        3. AI-powered semantic matching

        Args:
            affiliation_data: Dictionary containing organization details

        Returns:
            Organization document if match found, None otherwise
        """
        try:
            org_name = affiliation_data.get("name")
            if not org_name:
                return None

            # Stage 1: Exact name match
            exact_match = mongo_handler.get_organizations_by_filter(
                {"name": org_name}, limit=1
            )
            if exact_match:
                logger.debug(f"Found exact match for organization: {org_name}")
                return exact_match[0]

            # Stage 2: Name variations match
            variation_match = mongo_handler.get_organizations_by_filter(
                {"name_variations": org_name}, limit=1
            )
            if variation_match:
                logger.debug(f"Found variation match for organization: {org_name}")
                return variation_match[0]

            # Stage 3: AI-powered matching
            all_orgs = mongo_handler.get_organizations_by_filter(
                {}, limit=1000
            )  # Reasonable limit for matching
            if not all_orgs:
                return None

            existing_names = [
                org.get("name", "") for org in all_orgs if org.get("name")
            ]

            if existing_names:
                match_result = llm_service.match_organization_names(
                    org_name, existing_names
                )

                if (
                    match_result
                    and match_result.is_match
                    and match_result.confidence_score >= self.confidence_threshold
                    and match_result.matched_organization_id is not None
                ):
                    try:
                        # Find the matched organization
                        matched_index = int(match_result.matched_organization_id)
                        if 0 <= matched_index < len(existing_names):
                            matched_name = existing_names[matched_index]
                            matched_org = next(
                                (
                                    org
                                    for org in all_orgs
                                    if org.get("name") == matched_name
                                ),
                                None,
                            )

                            if matched_org:
                                logger.info(
                                    f"AI matched organization '{org_name}' to '{matched_name}' "
                                    f"(confidence: {match_result.confidence_score})"
                                )
                                return matched_org

                    except (ValueError, IndexError) as e:
                        logger.warning(
                            f"Error processing AI match result for '{org_name}': {e}"
                        )

            return None

        except Exception as e:
            logger.error(
                f"Error finding matching organization for '{affiliation_data.get('name')}': {e}"
            )
            return None

    def migrate_lead_affiliation_to_array(self, lead_id: str) -> bool:
        """
        Convert single affiliation string to affiliations array format.

        This method handles the data migration from the legacy single affiliation
        field to the new array-based affiliations field.

        Args:
            lead_id: ObjectId string of the lead to migrate

        Returns:
            True if migration was successful or not needed, False if error occurred
        """
        try:
            lead_object_id = mongo_handler._safe_object_id(lead_id)
            if not lead_object_id:
                logger.error(f"Invalid lead_id for migration: {lead_id}")
                return False

            # Get current lead data
            lead_data = mongo_handler.get_leads_by_filter(
                {"_id": lead_object_id}, limit=1
            )
            if not lead_data:
                logger.error(f"Lead not found for migration: {lead_id}")
                return False

            lead = lead_data[0]

            # Check if migration is needed
            if not self._needs_migration(lead):
                logger.debug(f"Migration not needed for lead {lead_id}")
                return True

            # Perform migration
            single_affiliation = lead.get("affiliation", "").strip()
            if not single_affiliation:
                # No affiliation to migrate, just remove the old field
                update_result = mongo_handler.get_leads_collection().update_one(
                    {"_id": lead_object_id},
                    {"$set": {"affiliations": []}, "$unset": {"affiliation": ""}},
                )
            else:
                # Migrate single affiliation to array
                update_result = mongo_handler.get_leads_collection().update_one(
                    {"_id": lead_object_id},
                    {
                        "$set": {"affiliations": [single_affiliation]},
                        "$unset": {"affiliation": ""},
                    },
                )

            if update_result.modified_count > 0:
                logger.info(f"Successfully migrated affiliation for lead {lead_id}")
                return True
            else:
                logger.warning(f"No changes made during migration for lead {lead_id}")
                return True  # Consider it successful if no changes were needed

        except Exception as e:
            logger.error(f"Error migrating affiliation for lead {lead_id}: {e}")
            return False

    def _get_affiliation_strings(self, lead: Dict[str, Any]) -> List[str]:
        """
        Extract affiliation strings from lead data.

        Args:
            lead: Lead document from database

        Returns:
            List of affiliation strings
        """
        affiliations = []

        # Check for new array format
        if "affiliations" in lead and isinstance(lead["affiliations"], list):
            affiliations.extend(
                [aff for aff in lead["affiliations"] if aff and aff.strip()]
            )

        # Check for legacy single affiliation
        if "affiliation" in lead and isinstance(lead["affiliation"], str):
            affiliation = lead["affiliation"].strip()
            if affiliation:
                affiliations.append(affiliation)

        return affiliations

    def _needs_migration(self, lead: Dict[str, Any]) -> bool:
        """
        Check if lead needs migration from single affiliation to array format.

        Args:
            lead: Lead document from database

        Returns:
            True if migration is needed, False otherwise
        """
        has_single_affiliation = "affiliation" in lead and isinstance(
            lead["affiliation"], str
        )
        has_array_affiliations = "affiliations" in lead and isinstance(
            lead["affiliations"], list
        )

        # Migration needed if we have single affiliation but no array affiliations
        return has_single_affiliation and not has_array_affiliations

    def _build_organization_data(
        self, structured_affiliation: StructuredAffiliation
    ) -> Dict[str, Any]:
        """
        Build organization document from StructuredAffiliation data.

        Args:
            structured_affiliation: Parsed affiliation data

        Returns:
            Dictionary ready for database insertion
        """
        org_data = {
            "name": structured_affiliation.institution_name,
            "canonical_name": structured_affiliation.institution_name,
            "name_variations": [structured_affiliation.institution_name],
            "organization_type": "unknown",  # Will be determined by ROR enrichment if available
            "created_at": datetime.now().isoformat(),
            "source": "affiliation_processing",
            "member_count": 0,
            "needs_ror_review": True,  # Flag for potential ROR enrichment
        }

        # Add location information if available
        location_parts = []
        if structured_affiliation.city:
            org_data["city"] = structured_affiliation.city
            location_parts.append(structured_affiliation.city)

        if structured_affiliation.state:
            org_data["state"] = structured_affiliation.state
            location_parts.append(structured_affiliation.state)

        if structured_affiliation.country:
            org_data["country"] = structured_affiliation.country
            location_parts.append(structured_affiliation.country)

        if location_parts:
            org_data["location"] = ", ".join(location_parts)

        # Add department information
        if structured_affiliation.department:
            org_data["primary_department"] = structured_affiliation.department

        # Add contact information
        if structured_affiliation.contact_email:
            org_data["contact_email"] = str(structured_affiliation.contact_email)

        # Add metadata about the extraction
        org_data["extraction_metadata"] = {
            "confidence_score": structured_affiliation.confidence_score,
            "extraction_method": structured_affiliation.extraction_method
            or "gemini_ai",
            "raw_affiliation": structured_affiliation.raw_text,
            "extracted_at": datetime.now().isoformat(),
        }

        return org_data

    def _add_name_variation_if_new(self, org_id: str, name_variation: str) -> bool:
        """
        Add name variation to organization if it's not already present.

        Args:
            org_id: Organization ObjectId string
            name_variation: New name variation to add

        Returns:
            True if variation was added or already existed, False if error occurred
        """
        try:
            org_object_id = mongo_handler._safe_object_id(org_id)
            if not org_object_id:
                return False

            # Check if variation already exists
            existing_org = mongo_handler.get_organizations_by_filter(
                {"_id": org_object_id}, limit=1
            )
            if not existing_org:
                return False

            org = existing_org[0]
            existing_variations = org.get("name_variations", [])

            # Add variation if it's new
            if name_variation not in existing_variations and name_variation != org.get(
                "name"
            ):
                result = mongo_handler.get_organizations_collection().update_one(
                    {"_id": org_object_id},
                    {"$addToSet": {"name_variations": name_variation}},
                )

                if result.modified_count > 0:
                    logger.debug(
                        f"Added name variation '{name_variation}' to organization {org_id}"
                    )

            return True

        except Exception as e:
            logger.error(f"Error adding name variation to organization {org_id}: {e}")
            return False

    def _link_lead_to_organization(
        self, lead_id: str, org_id: str, structured_affiliation: StructuredAffiliation
    ) -> bool:
        """
        Create link between lead and organization.

        Args:
            lead_id: Lead ObjectId string
            org_id: Organization ObjectId string
            structured_affiliation: Source affiliation data

        Returns:
            True if link was created successfully, False otherwise
        """
        try:
            # Check if link already exists
            lead_object_id = mongo_handler._safe_object_id(lead_id)
            if not lead_object_id:
                return False

            lead_data = mongo_handler.get_leads_by_filter(
                {"_id": lead_object_id}, limit=1
            )
            if not lead_data:
                return False

            lead = lead_data[0]
            existing_links = lead.get("organization_links", [])

            # Check for existing link to this organization
            for link in existing_links:
                if link.get("organization_id") == org_id:
                    logger.debug(
                        f"Organization link already exists: lead {lead_id} -> org {org_id}"
                    )
                    return True

            # Create new organization link
            org_link_data = {
                "organization_id": org_id,
                "role": None,  # Could be extracted from affiliation in future
                "department": structured_affiliation.department,
                "affiliation_source": "affiliation_processing",
                "current": structured_affiliation.is_current,
                "start_date": None,
                "end_date": None,
                "confidence_score": structured_affiliation.confidence_score,
                "raw_affiliation": structured_affiliation.raw_text,
                "linked_at": datetime.now().isoformat(),
            }

            # Add link to lead document
            result = mongo_handler.get_leads_collection().update_one(
                {"_id": lead_object_id},
                {
                    "$addToSet": {"organization_links": org_link_data},
                    "$set": {"last_organization_update": datetime.now().isoformat()},
                },
            )

            if result.modified_count > 0:
                # Increment organization member count
                self._increment_organization_member_count(org_id)
                logger.info(f"Linked lead {lead_id} to organization {org_id}")
                return True

            return False

        except Exception as e:
            logger.error(f"Error linking lead {lead_id} to organization {org_id}: {e}")
            return False

    def _increment_organization_member_count(self, org_id: str) -> bool:
        """
        Increment member count for organization.

        Args:
            org_id: Organization ObjectId string

        Returns:
            True if increment was successful, False otherwise
        """
        try:
            org_object_id = mongo_handler._safe_object_id(org_id)
            if not org_object_id:
                return False

            result = mongo_handler.get_organizations_collection().update_one(
                {"_id": org_object_id}, {"$inc": {"member_count": 1}}
            )

            return result.modified_count > 0

        except Exception as e:
            logger.error(
                f"Error incrementing member count for organization {org_id}: {e}"
            )
            return False

    def get_processing_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the affiliation processing service.

        Returns:
            Dictionary containing service statistics
        """
        try:
            # Get organization statistics
            total_orgs = len(mongo_handler.get_organizations_by_filter({}))
            orgs_from_processing = len(
                mongo_handler.get_organizations_by_filter(
                    {"source": "affiliation_processing"}
                )
            )

            # Get lead statistics
            leads_with_affiliations = len(
                mongo_handler.get_leads_by_filter(
                    {"affiliations": {"$exists": True, "$ne": []}}
                )
            )
            leads_with_org_links = len(
                mongo_handler.get_leads_by_filter(
                    {"organization_links": {"$exists": True, "$ne": []}}
                )
            )

            stats = {
                "total_organizations": total_orgs,
                "organizations_from_processing": orgs_from_processing,
                "leads_with_affiliations": leads_with_affiliations,
                "leads_with_organization_links": leads_with_org_links,
                "cache_size": len(self._organization_cache),
                "confidence_threshold": self.confidence_threshold,
            }

            return stats

        except Exception as e:
            logger.error(f"Error getting processing stats: {e}")
            return {"error": str(e)}

    def mark_lead_as_processed(self, lead_id: str) -> bool:
        """
        Mark a lead as successfully processed by setting the affiliation_processed timestamp.

        Args:
            lead_id: ObjectId string of the lead to mark as processed

        Returns:
            True if marking was successful, False otherwise
        """
        try:
            lead_object_id = mongo_handler._safe_object_id(lead_id)
            if not lead_object_id:
                logger.error(f"Invalid lead_id for marking as processed: {lead_id}")
                return False

            # Set the affiliation_processed timestamp with timezone
            processed_timestamp = datetime.now(timezone.utc)

            result = mongo_handler.get_leads_collection().update_one(
                {"_id": lead_object_id},
                {
                    "$set": {
                        "affiliation_processed": processed_timestamp,
                        "last_affiliation_processing": processed_timestamp.isoformat(),
                    }
                },
            )

            if result.modified_count > 0:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Marked lead {lead_id} as processed",
                    operation="mark_lead_as_processed",
                    lead_id=lead_id,
                    timestamp=processed_timestamp.isoformat(),
                )
                return True
            else:
                logger.warning(
                    f"No changes made when marking lead {lead_id} as processed"
                )
                return False

        except Exception as e:
            logger.error(f"Error marking lead {lead_id} as processed: {e}")
            return False

    def is_lead_processed(self, lead_id: str) -> bool:
        """
        Check if a lead has already been processed.

        Args:
            lead_id: ObjectId string of the lead to check

        Returns:
            True if lead has been processed, False otherwise
        """
        try:
            lead_object_id = mongo_handler._safe_object_id(lead_id)
            if not lead_object_id:
                logger.error(f"Invalid lead_id for processing check: {lead_id}")
                return False

            lead_data = mongo_handler.get_leads_collection().find_one(
                {"_id": lead_object_id}, {"affiliation_processed": 1}
            )

            if not lead_data:
                logger.error(f"Lead not found for processing check: {lead_id}")
                return False

            # Check if affiliation_processed field exists and is not None
            processed_timestamp = lead_data.get("affiliation_processed")
            is_processed = processed_timestamp is not None

            logger.debug(f"Lead {lead_id} processing status: {is_processed}")
            return is_processed

        except Exception as e:
            logger.error(f"Error checking if lead {lead_id} is processed: {e}")
            return False

    def get_processing_timestamp(self, lead_id: str) -> Optional[datetime]:
        """
        Get the processing timestamp for a lead if it has been processed.

        Args:
            lead_id: ObjectId string of the lead to get timestamp for

        Returns:
            Processing timestamp as datetime object, or None if not processed or error
        """
        try:
            lead_object_id = mongo_handler._safe_object_id(lead_id)
            if not lead_object_id:
                logger.error(f"Invalid lead_id for timestamp retrieval: {lead_id}")
                return None

            lead_data = mongo_handler.get_leads_collection().find_one(
                {"_id": lead_object_id}, {"affiliation_processed": 1}
            )

            if not lead_data:
                logger.error(f"Lead not found for timestamp retrieval: {lead_id}")
                return None

            processed_timestamp = lead_data.get("affiliation_processed")

            if processed_timestamp is None:
                logger.debug(f"Lead {lead_id} has not been processed")
                return None

            # Handle both datetime objects and string timestamps
            if isinstance(processed_timestamp, datetime):
                return processed_timestamp
            elif isinstance(processed_timestamp, str):
                try:
                    # Try to parse ISO format timestamp
                    return datetime.fromisoformat(
                        processed_timestamp.replace("Z", "+00:00")
                    )
                except ValueError:
                    logger.warning(
                        f"Invalid timestamp format for lead {lead_id}: {processed_timestamp}"
                    )
                    return None
            else:
                logger.warning(
                    f"Unexpected timestamp type for lead {lead_id}: {type(processed_timestamp)}"
                )
                return None

        except Exception as e:
            logger.error(f"Error getting processing timestamp for lead {lead_id}: {e}")
            return None
