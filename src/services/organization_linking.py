import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from bson import ObjectId

from src.services.ror_client import (
    get_organization_by_id,
    search_organization_by_affiliation,
)
from src.shared import config, llm_service, mongo_handler
from src.shared.logging_setup import log_with_context, set_correlation_id
from src.shared.pydantic_models import (
    OrganizationExtraction,
    OrganizationLink,
    OrganizationMatch,
)

logger = logging.getLogger(__name__)


class OrganizationLinkingService:
    """
    Manages the complex process of identifying, deduplicating, and linking organizations.

    This service is central to maintaining a clean and accurate database of organizations.
    It takes raw affiliation strings (e.g., "Dept. of Biology, University of Example"),
    extracts potential organization details, and intelligently matches them against
    existing records. It leverages both AI/LLM services for nuanced matching and the
    Research Organization Registry (ROR) for authoritative data enrichment.

    Key Responsibilities:
    - Extracting organization entities from unstructured text.
    - AI-powered deduplication to find and merge duplicate organization records.
    - Enriching organization data with canonical information from the ROR API.
    - Linking people (leads) to their respective organizations.
    - Providing batch processing capabilities for large-scale affiliation data.
    - Supporting cancellation of long-running operations.
    """

    def __init__(self, runtime_params: Optional[Dict[str, Any]] = None):
        """
        Initializes the OrganizationLinkingService.

        Args:
            runtime_params (Optional[Dict[str, Any]]): A dictionary of parameters
                that can override default service settings at runtime.
                Supported parameters:
                - 'confidenceThreshold': Overrides the minimum confidence score for
                  AI-powered organization matching.
        """
        self.min_match_confidence = 0.8
        self._ror_cache: Dict[
            str, Optional[Dict[str, Any]]
        ] = {}  # Cache ROR API results to avoid redundant calls.
        self._cancelled = False  # Flag to support cancellation of ongoing processes.

        # Apply runtime parameters if provided, allowing for flexible configuration.
        if runtime_params:
            log_with_context(
                logger,
                logging.INFO,
                "Applying runtime parameters to OrganizationLinkingService",
                operation="service_init",
                count=len(runtime_params),
            )

            if "confidenceThreshold" in runtime_params:
                self.min_match_confidence = runtime_params["confidenceThreshold"]
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Overriding confidence threshold: {self.min_match_confidence}",
                    operation="service_init",
                )

    def cancel(self):
        """
        Requests cancellation of any ongoing batch operations.

        Sets a flag that is checked periodically during long-running processes like
        `batch_process_affiliations`.
        """
        self._cancelled = True
        log_with_context(
            logger,
            logging.INFO,
            "Organization Linking service cancellation requested",
            operation="service_cancel",
        )

    def extract_organizations_from_affiliations(
        self, affiliations: List[str]
    ) -> List[Dict[str, Any]]:
        """
        Uses an LLM to extract structured organization data from a list of raw affiliation strings.

        This method iterates through each affiliation, calls an LLM service to parse it,
        and returns a list of extracted organizations that meet a minimum confidence threshold.

        Args:
            affiliations: A list of affiliation strings (e.g., "University of Example, USA").

        Returns:
            A list of dictionaries, where each dictionary represents a successfully
            extracted organization with details like name, type, location, and the
            confidence of the extraction.
        """
        organizations = []

        log_with_context(
            logger,
            logging.INFO,
            f"Extracting organizations from {len(affiliations)} affiliations",
            operation="extract_organizations",
            count=len(affiliations),
        )

        for affiliation in affiliations:
            if not affiliation or not affiliation.strip():
                continue

            # Check for cancellation
            if self._cancelled:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Organization extraction cancelled",
                    operation="extract_organizations",
                )
                break

            # Use AI to extract organization information
            extraction = llm_service.extract_organizations_from_text(
                affiliation, context="academic_affiliation"
            )

            if extraction and extraction.organizations:
                for org in extraction.organizations:
                    confidence = org.get("confidence", 0)
                    if confidence >= 0.5:  # Minimum confidence threshold
                        organizations.append(
                            {
                                "name": org.get("name"),
                                "type": org.get("type", "unknown"),
                                "location": org.get("location"),
                                "department": org.get("department"),
                                "source_affiliation": affiliation,
                                "confidence": confidence,
                            }
                        )
                        log_with_context(
                            logger,
                            logging.DEBUG,
                            f"Extracted organization: {org.get('name')} (confidence: {confidence})",
                            operation="extract_organizations",
                        )

        log_with_context(
            logger,
            logging.INFO,
            f"Extracted {len(organizations)} organizations with sufficient confidence",
            operation="extract_organizations",
            count=len(organizations),
        )
        return organizations

    def find_or_create_organization(
        self, org_name: str, org_details: Dict[str, Any] = None
    ) -> Optional[str]:
        """
        Finds an existing organization or creates a new one, with robust deduplication.

        This is a core method that encapsulates the "find or create" logic. It first
        uses an AI service to see if the `org_name` matches any existing organizations
        in the database. If a high-confidence match is found, it returns the existing
        organization's ID. Otherwise, it creates a new organization, attempts to enrich
        it with data from the ROR API, and then returns the new ID.

        Args:
            org_name: The name of the organization to find or create.
            org_details: A dictionary containing additional details about the
                organization, such as 'type' or 'location', typically extracted
                from an affiliation string.

        Returns:
            The ObjectId (as a string) of the matched or newly created organization,
            or None if the operation fails.
        """
        try:
            logger.debug(f"Finding or creating organization: {org_name}")

            # Get existing organizations for matching
            existing_orgs = mongo_handler.get_organizations_by_filter({})
            existing_names = []
            for org in existing_orgs:
                name = org.get("name")
                if name and isinstance(name, str):
                    existing_names.append(name)

            if existing_names:
                # Use AI to match organization names
                match_result = llm_service.match_organization_names(
                    org_name, existing_names
                )

                if (
                    match_result
                    and match_result.is_match
                    and match_result.confidence_score >= self.min_match_confidence
                    and match_result.matched_organization_id is not None
                ):
                    # Find the matched organization
                    try:
                        matched_org_name = None
                        if match_result.matched_organization_id is None:
                            logger.warning(
                                f"Match result has None matched_organization_id for {org_name}"
                            )
                        else:
                            matched_index = int(match_result.matched_organization_id)
                            if matched_index < 0 or matched_index >= len(
                                existing_names
                            ):
                                logger.warning(
                                    f"Invalid matched_index {matched_index} for {org_name}, must be between 0 and {len(existing_names)-1}"
                                )
                            else:
                                matched_org_name = existing_names[matched_index]

                        if matched_org_name:
                            matched_org = next(
                                (
                                    org
                                    for org in existing_orgs
                                    if org.get("name") == matched_org_name
                                ),
                                None,
                            )

                            if matched_org:
                                org_id = str(matched_org["_id"])

                                # Update organization with new name variation
                                self._add_name_variation(org_id, org_name)

                                logger.info(
                                    f"Matched organization '{org_name}' to existing '{matched_org_name}' (confidence: {match_result.confidence_score})"
                                )
                                return org_id
                    except (ValueError, IndexError, TypeError) as e:
                        logger.warning(
                            f"Error processing match result for {org_name}: {e}"
                        )

            # No match found, create new organization
            org_data = {
                "name": org_name,
                "canonical_name": org_name,
                "name_variations": [org_name],
                "organization_type": (
                    org_details.get("type", "unknown") if org_details else "unknown"
                ),
                "location": org_details.get("location") if org_details else None,
                "created_at": datetime.now().isoformat(),
                "source": "affiliation_extraction",
                "member_count": 0,
                "needs_ror_review": False,  # Will be set to True if no ROR match found
            }

            if org_details:
                # Add any additional details
                for key, value in org_details.items():
                    if key not in ["name", "type", "location"] and value is not None:
                        org_data[key] = value

            # Try ROR lookup for the new organization
            try:
                ror_data = self._get_ror_data_with_cache(org_name)
                if ror_data:
                    # Update organization with ROR data
                    org_data.update(
                        {
                            "ror_id": ror_data["ror_id"],
                            "ror_canonical_name": ror_data["canonical_name"],
                            "ror_country": (
                                ror_data["country"].get("country_name")
                                if ror_data["country"]
                                else None
                            ),
                            "ror_types": ror_data["types"],
                            "ror_matched_at": datetime.now().isoformat(),
                            "canonical_name": ror_data[
                                "canonical_name"
                            ],  # Use ROR canonical name
                        }
                    )
                    logger.info(
                        f"Enhanced organization '{org_name}' with ROR data: {ror_data['canonical_name']}"
                    )
                else:
                    # No ROR match found, flag for potential manual review
                    org_data["needs_ror_review"] = True
                    logger.info(f"No ROR match found for organization: {org_name}")
            except Exception as e:
                # ROR lookup failed, continue with AI-only organization creation
                logger.warning(f"ROR lookup failed for organization '{org_name}': {e}")
                org_data["needs_ror_review"] = True

            org_id = mongo_handler.store_organization(org_data)
            if org_id:
                logger.info(f"Created new organization: {org_name}")
                return org_id
            else:
                logger.error(f"Failed to create organization: {org_name}")
                return None

        except Exception as e:
            logger.error(f"Error finding/creating organization '{org_name}': {e}")
            return None

    def link_person_to_organization(
        self,
        person_id: str,
        org_id: str,
        role: str = None,
        department: str = None,
        source: str = "affiliation_extraction",
    ) -> bool:
        """
        Creates a link between a person and an organization in the database.

        This method adds an `OrganizationLink` to a person's record, creating the
        relationship between them and an organization. It also increments the
        `member_count` on the organization's record. It prevents the creation of
        duplicate links.

        Args:
            person_id: The ObjectId of the person (lead).
            org_id: The ObjectId of the organization.
            role: The person's role at the organization (e.g., "Professor").
            department: The specific department (e.g., "Computer Science").
            source: The origin of this affiliation information (e.g., "pubmed_scraper").

        Returns:
            True if the link was successfully created or already existed, False otherwise.
        """
        try:
            # Check if link already exists
            if self._organization_link_exists(person_id, org_id):
                logger.debug(
                    f"Organization link already exists: person {person_id} -> org {org_id}"
                )
                return True

            # Create organization link
            org_link = OrganizationLink(
                organization_id=org_id,
                role=role,
                department=department,
                affiliation_source=source,
                current=True,
                start_date=None,
                end_date=None,
                confidence_score=0.9,
            )

            # Add link to person's document
            success = mongo_handler.add_organization_link_to_lead(person_id, org_link)

            if success:
                # Increment member count for organization
                self._increment_organization_member_count(org_id)
                logger.info(f"Linked person {person_id} to organization {org_id}")
                return True
            else:
                logger.error(
                    f"Failed to link person {person_id} to organization {org_id}"
                )
                return False

        except Exception as e:
            logger.error(
                f"Error linking person {person_id} to organization {org_id}: {e}"
            )
            return False

    def batch_process_affiliations(
        self,
        person_affiliations: List[Dict[str, Any]],
        progress_callback=None,
        task_id=None,
    ) -> Dict[str, int]:
        """
        Processes a batch of affiliations for multiple people.

        This is the main entry point for large-scale data processing. It iterates
        through a list of people and their associated affiliation strings, and for each,
        it extracts, finds/creates, and links organizations. It's designed to be
        resilient and supports cancellation.

        Args:
            person_affiliations: A list of dictionaries, each containing a 'person_id'
                and a list of 'affiliations'.
            progress_callback: An optional function that can be called to report
                progress during the batch operation.
            task_id: An optional identifier for the task, used for correlated logging.

        Returns:
            A dictionary containing statistics about the batch run, including the number
            of items processed, organizations created, links made, and errors encountered.
        """
        stats = {
            "processed": 0,
            "organizations_created": 0,
            "links_created": 0,
            "errors": 0,
        }

        log_with_context(
            logger,
            logging.INFO,
            f"Batch processing affiliations for {len(person_affiliations)} people",
            operation="batch_process_affiliations",
            task_id=task_id,
            count=len(person_affiliations),
        )

        for i, item in enumerate(person_affiliations):
            # Check for cancellation
            if self._cancelled:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Batch processing cancelled after {stats['processed']} affiliations",
                    operation="batch_process_affiliations",
                    task_id=task_id,
                    count=stats["processed"],
                )
                break

            person_id = item.get("person_id")
            affiliations = item.get("affiliations", [])

            if not person_id or not affiliations:
                continue

            try:
                stats["processed"] += 1

                log_with_context(
                    logger,
                    logging.DEBUG,
                    f"Processing affiliations for person {person_id}",
                    operation="process_person_affiliations",
                    task_id=task_id,
                )

                # Extract organizations from affiliations
                organizations = self.extract_organizations_from_affiliations(
                    affiliations
                )

                for org_info in organizations:
                    org_name = org_info.get("name")
                    if not org_name:
                        continue

                    # Check if organization is new before creation
                    org_count_before = len(
                        mongo_handler.get_organizations_by_filter({})
                    )

                    # Find or create organization
                    org_id = self.find_or_create_organization(
                        org_name,
                        {
                            "type": org_info.get("type"),
                            "location": org_info.get("location"),
                        },
                    )

                    if org_id:
                        # Check if this is a new organization
                        org_count_after = len(
                            mongo_handler.get_organizations_by_filter({})
                        )
                        if org_count_after > org_count_before:
                            stats["organizations_created"] += 1
                            log_with_context(
                                logger,
                                logging.INFO,
                                f"Created new organization: {org_name}",
                                operation="create_organization",
                                task_id=task_id,
                            )

                        # Link person to organization
                        success = self.link_person_to_organization(
                            person_id,
                            org_id,
                            role=org_info.get("role"),
                            department=org_info.get("department"),
                            source="affiliation_extraction",
                        )

                        if success:
                            stats["links_created"] += 1
                            log_with_context(
                                logger,
                                logging.DEBUG,
                                f"Linked person {person_id} to organization {org_id}",
                                operation="link_person_organization",
                                task_id=task_id,
                            )

            except Exception as e:
                log_with_context(
                    logger,
                    logging.ERROR,
                    f"Error processing affiliations for person {person_id}",
                    operation="batch_process_affiliations",
                    task_id=task_id,
                    error_context=str(e),
                )
                stats["errors"] += 1

        log_with_context(
            logger,
            logging.INFO,
            f"Batch processing completed",
            operation="batch_process_affiliations",
            task_id=task_id,
            processed=stats["processed"],
            organizations_created=stats["organizations_created"],
            links_created=stats["links_created"],
            errors=stats["errors"],
        )
        return stats

    def get_organization_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves a single organization document from the database by its name.

        It performs a multi-stage search:
        1. Exact match on the 'name' field.
        2. Match against the 'name_variations' array.
        3. Case-insensitive match on the 'name' field.

        Args:
            name: The organization name to search for.

        Returns:
            The full organization document as a dictionary if found, otherwise None.
        """
        try:
            # Try exact name match first
            org = mongo_handler.get_organizations_by_filter({"name": name}, limit=1)
            if org:
                return org[0]

            # Try name variations
            org = mongo_handler.get_organizations_by_filter(
                {"name_variations": name}, limit=1
            )
            if org:
                return org[0]

            # Try case-insensitive regex match
            org = mongo_handler.get_organizations_by_filter(
                {"name": {"$regex": f"^{name}$", "$options": "i"}}, limit=1
            )
            if org:
                return org[0]

            return None

        except Exception as e:
            logger.error(f"Error finding organization by name {name}: {e}")
            return None

    def _get_ror_data_with_cache(self, org_name: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves ROR data for an organization, using an in-memory cache to avoid redundant API calls.

        This private helper wraps the call to the ROR client. It caches results,
        including `None` results, for the lifetime of the service instance to ensure
        that the same name is not looked up multiple times.

        Args:
            org_name: The organization name to search for in the ROR database.

        Returns:
            A dictionary containing the ROR data if a match is found, otherwise None.
        """
        # Check cache first
        cache_key = org_name.lower().strip()
        if cache_key in self._ror_cache:
            logger.debug(f"Using cached ROR data for: {org_name}")
            return self._ror_cache[cache_key]

        try:
            # Perform ROR lookup
            ror_data = search_organization_by_affiliation(org_name)

            # Cache the result (including None results to avoid repeated failed lookups)
            self._ror_cache[cache_key] = ror_data

            return ror_data

        except Exception as e:
            logger.error(f"Error during ROR lookup for '{org_name}': {e}")
            # Cache None result to avoid repeated failed lookups
            self._ror_cache[cache_key] = None
            return None

    def _add_name_variation(self, org_id: str, name_variation: str) -> bool:
        """
        Adds a new name variation to an existing organization's record.

        This is used when a new affiliation string matches an existing organization.
        The new name is added to the `name_variations` array to improve future
        matching accuracy.

        Args:
            org_id: The ObjectId of the organization to update.
            name_variation: The new name to add to the list of variations.

        Returns:
            True if the update was successful, False otherwise.
        """
        try:
            # Update organization document with new name variation
            object_id = mongo_handler._safe_object_id(org_id)
            if not object_id:
                logger.error(f"Invalid org_id for name variation: {org_id}")
                return False
            result = mongo_handler.get_organizations_collection().update_one(
                {"_id": object_id}, {"$addToSet": {"name_variations": name_variation}}
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error(f"Error adding name variation to organization {org_id}: {e}")
            return False

    def _organization_link_exists(self, person_id: str, org_id: str) -> bool:
        """
        Checks if a specific person is already linked to a specific organization.

        Args:
            person_id: The ObjectId of the person.
            org_id: The ObjectId of the organization.

        Returns:
            True if a link already exists, False otherwise.
        """
        try:
            object_id = mongo_handler._safe_object_id(person_id)
            if not object_id:
                logger.error(
                    f"Invalid person_id for organization link check: {person_id}"
                )
                return False
            person_doc = mongo_handler.get_leads_by_filter({"_id": object_id}, limit=1)
            if not person_doc:
                return False

            org_links = person_doc[0].get("organization_links", [])
            return any(link.get("organization_id") == org_id for link in org_links)
        except Exception as e:
            logger.error(f"Error checking organization link existence: {e}")
            return False

    def _increment_organization_member_count(self, org_id: str) -> bool:
        """
        Increments the `member_count` for an organization.

        This is called each time a new person is successfully linked to the organization.

        Args:
            org_id: The ObjectId of the organization to update.

        Returns:
            True if the increment operation was successful, False otherwise.
        """
        try:
            object_id = mongo_handler._safe_object_id(org_id)
            if not object_id:
                logger.error(f"Invalid org_id for member count increment: {org_id}")
                return False
            result = mongo_handler.get_organizations_collection().update_one(
                {"_id": object_id}, {"$inc": {"member_count": 1}}
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error(
                f"Error incrementing member count for organization {org_id}: {e}"
            )
            return False

    def _merge_organizations(self, organizations: List[Dict[str, Any]]) -> int:
        """
        Merges a list of duplicate organization documents into a single primary record.

        The oldest organization (by `created_at`) is chosen as the primary record.
        Data from the other duplicates (name variations, member counts) is merged into
        the primary record. All links from people to the old duplicate organizations
        are updated to point to the new primary organization. Finally, the duplicate
        records are deleted.

        Args:
            organizations: A list of two or more organization documents to be merged.

        Returns:
            The number of organization records that were merged and deleted.
        """
        if len(organizations) < 2:
            return 0

        try:
            # Sort by creation date to keep the oldest as the primary
            sorted_orgs = sorted(
                organizations, key=lambda x: x.get("created_at", ""), reverse=False
            )

            primary_org = sorted_orgs[0]
            orgs_to_merge = sorted_orgs[1:]

            primary_id = str(primary_org["_id"])
            merged_ids = []

            logger.info(
                f"Merging {len(orgs_to_merge)} organizations into primary: {primary_org.get('name')}"
            )

            # Collect all name variations and other data
            all_name_variations = set(primary_org.get("name_variations", []))
            total_member_count = primary_org.get("member_count", 0)
            merged_from_ids = list(primary_org.get("merged_from_ids", []))

            for org in orgs_to_merge:
                org_id = str(org["_id"])
                merged_ids.append(org_id)

                # Collect name variations
                all_name_variations.update(org.get("name_variations", []))
                all_name_variations.add(org.get("name", ""))

                # Add member count
                total_member_count += org.get("member_count", 0)

                # Update all person links to point to primary organization
                self._update_person_organization_links(org_id, primary_id)

                # Add to merged_from_ids
                merged_from_ids.append(org_id)

            # Update primary organization with merged data
            primary_object_id = mongo_handler._safe_object_id(primary_id)
            if primary_object_id:
                update_data = {
                    "name_variations": list(all_name_variations),
                    "member_count": total_member_count,
                    "merged_from_ids": merged_from_ids,
                    "last_updated": datetime.now().isoformat(),
                }

                # Use ROR canonical name if available
                if primary_org.get("ror_canonical_name"):
                    update_data["canonical_name"] = primary_org["ror_canonical_name"]

                mongo_handler.get_organizations_collection().update_one(
                    {"_id": primary_object_id}, {"$set": update_data}
                )

            # Remove merged organizations
            for org_id in merged_ids:
                org_object_id = mongo_handler._safe_object_id(org_id)
                if org_object_id:
                    mongo_handler.get_organizations_collection().delete_one(
                        {"_id": org_object_id}
                    )

            logger.info(
                f"Successfully merged {len(merged_ids)} organizations into {primary_id}"
            )
            return len(merged_ids)

        except Exception as e:
            logger.error(f"Error merging organizations: {e}")
            return 0

    def _update_person_organization_links(
        self, old_org_id: str, new_org_id: str
    ) -> bool:
        """
        Updates all person records to point from an old organization ID to a new one.

        This is a critical step in the merge process. It finds all `organization_links`
        across all leads that point to `old_org_id` and updates them to `new_org_id`.

        Args:
            old_org_id: The organization ObjectId to be replaced.
            new_org_id: The organization ObjectId to be the new target.

        Returns:
            True if the database update operation was initiated successfully.
        """
        try:
            # Update all person documents that have links to the old organization
            result = mongo_handler.get_leads_collection().update_many(
                {"organization_links.organization_id": old_org_id},
                {"$set": {"organization_links.$.organization_id": new_org_id}},
            )

            logger.debug(
                f"Updated {result.modified_count} person documents with new organization ID"
            )
            return True

        except Exception as e:
            logger.error(
                f"Error updating person organization links from {old_org_id} to {new_org_id}: {e}"
            )
            return False

    def _check_for_duplicates_and_merge(self, org_data: Dict[str, Any]) -> str:
        """
        Checks for and merges duplicates of a given organization based on its ROR ID.

        If the provided organization has a ROR ID, this method searches for other
        organizations with the same ROR ID and merges them.

        Args:
            org_data: The document of the organization to check for duplicates.

        Returns:
            The final organization ID. This will be the ID of the primary organization
            if a merge occurred, or the original `org_id` if no duplicates were found.
        """
        try:
            org_id = str(org_data["_id"])
            ror_id = org_data.get("ror_id")

            if not ror_id:
                # No ROR ID, can't do ROR-based deduplication
                return org_id

            # Find other organizations with the same ROR ID
            duplicates = mongo_handler.get_organizations_by_filter(
                {"ror_id": ror_id, "_id": {"$ne": org_data["_id"]}}
            )

            if duplicates:
                logger.info(
                    f"Found {len(duplicates)} duplicate organizations with ROR ID {ror_id}"
                )

                # Include current organization in the merge
                all_orgs = [org_data] + duplicates

                # Merge organizations
                merged_count = self._merge_organizations(all_orgs)

                if merged_count > 0:
                    # Return the ID of the primary organization (oldest one)
                    sorted_orgs = sorted(
                        all_orgs, key=lambda x: x.get("created_at", ""), reverse=False
                    )
                    return str(sorted_orgs[0]["_id"])

            return org_id

        except Exception as e:
            logger.error(f"Error checking for duplicates: {e}")
            return str(org_data["_id"])

    def get_organization_stats(self) -> Dict[str, Any]:
        """
        Calculates and returns statistics about the organizations in the database.

        Provides insights into the overall state of the organization data, including
        total counts, distribution of types, and member statistics.

        Returns:
            A dictionary containing key statistics.
        """
        try:
            all_orgs = mongo_handler.get_organizations_by_filter({})

            stats = {
                "total_organizations": len(all_orgs),
                "organization_types": {},
                "average_member_count": 0,
                "organizations_with_members": 0,
            }

            total_members = 0
            orgs_with_members = 0

            for org in all_orgs:
                org_type = org.get("organization_type", "unknown")
                stats["organization_types"][org_type] = (
                    stats["organization_types"].get(org_type, 0) + 1
                )

                member_count = org.get("member_count", 0)
                total_members += member_count
                if member_count > 0:
                    orgs_with_members += 1

            stats["organizations_with_members"] = orgs_with_members
            stats["average_member_count"] = (
                total_members / len(all_orgs) if all_orgs else 0
            )

            return stats

        except Exception as e:
            logger.error(f"Error getting organization stats: {e}")
            return {}

    def cleanup_duplicate_organizations(self, dry_run: bool = True) -> Dict[str, Any]:
        """
        Scans the entire database for duplicate organizations using AI matching.

        This method performs a pair-wise comparison of all organizations, using the
        LLM service to identify potential duplicates. It's intended for periodic
        database cleanup. The actual merge logic is not yet implemented.

        Args:
            dry_run: If True, the method will only report the duplicates it finds
                without performing any merge operations. Defaults to True.

        Returns:
            A dictionary with statistics on the duplicates found.
        """
        try:
            all_orgs = mongo_handler.get_organizations_by_filter({})
            duplicates_found = []

            logger.info(f"Checking {len(all_orgs)} organizations for duplicates")

            for i, org1 in enumerate(all_orgs):
                for j, org2 in enumerate(all_orgs[i + 1 :], i + 1):
                    # Use AI to check if these are duplicates
                    match_result = llm_service.match_organization_names(
                        org1.get("name", ""), [org2.get("name", "")]
                    )

                    if (
                        match_result
                        and match_result.is_match
                        and match_result.confidence_score >= self.min_match_confidence
                    ):
                        duplicates_found.append(
                            {
                                "org1": org1,
                                "org2": org2,
                                "confidence": match_result.confidence_score,
                                "reasoning": match_result.reasoning,
                            }
                        )

            stats = {
                "total_organizations_checked": len(all_orgs),
                "duplicates_found": len(duplicates_found),
                "dry_run": dry_run,
                "duplicate_pairs": duplicates_found if dry_run else [],
            }

            if not dry_run and duplicates_found:
                # TODO: Implement actual merging logic
                logger.warning(
                    "Actual merging not yet implemented - this was a dry run"
                )

            logger.info(f"Duplicate cleanup completed: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Error during duplicate cleanup: {e}")
            return {"error": str(e)}

    def enrich_organization_with_ror(self, org_id: str, org_name: str) -> bool:
        """
        Enriches a single existing organization with data from the ROR API.

        It looks up the organization by name via the ROR client and, if a match is
        found, updates the organization's record with the ROR ID, canonical name,
        country, and other details. If no match is found, it flags the organization
        for manual review.

        Args:
            org_id: The ObjectId of the organization to enrich.
            org_name: The name of the organization to use for the ROR lookup.

        Returns:
            True if the organization was successfully updated with ROR data, False otherwise.
        """
        try:
            logger.info(
                f"Enriching organization {org_id} with ROR data for name: {org_name}"
            )

            # Get ROR data
            ror_data = self._get_ror_data_with_cache(org_name)
            if not ror_data:
                logger.info(f"No ROR data found for organization: {org_name}")

                # Mark organization as needing ROR review
                object_id = mongo_handler._safe_object_id(org_id)
                if object_id:
                    mongo_handler.get_organizations_collection().update_one(
                        {"_id": object_id}, {"$set": {"needs_ror_review": True}}
                    )
                return False

            # Update organization with ROR data
            object_id = mongo_handler._safe_object_id(org_id)
            if not object_id:
                logger.error(f"Invalid org_id: {org_id}")
                return False

            update_data = {
                "ror_id": ror_data["ror_id"],
                "ror_canonical_name": ror_data["canonical_name"],
                "ror_country": (
                    ror_data["country"].get("country_name")
                    if ror_data["country"]
                    else None
                ),
                "ror_types": ror_data["types"],
                "ror_matched_at": datetime.now().isoformat(),
                "needs_ror_review": False,
            }

            result = mongo_handler.get_organizations_collection().update_one(
                {"_id": object_id}, {"$set": update_data}
            )

            if result.modified_count > 0:
                logger.info(
                    f"Successfully enriched organization {org_id} with ROR data: {ror_data['canonical_name']}"
                )
                return True
            else:
                logger.warning(
                    f"No organization found with ID {org_id} for ROR enrichment"
                )
                return False

        except Exception as e:
            logger.error(f"Error enriching organization {org_id} with ROR data: {e}")
            return False

    def deduplicate_organizations_with_ror(
        self, dry_run: bool = True
    ) -> Dict[str, Any]:
        """
        Finds and merges duplicate organizations using a ROR-centric approach.

        This is a more advanced deduplication strategy than the simple AI-based one.
        It operates in two stages:
        1.  **ROR ID Matching**: Identifies and merges all organizations that share the
            same ROR ID, as these are definitively duplicates.
        2.  **AI Matching with ROR Verification**: For organizations without a ROR ID,
            it uses AI to find potential matches. It then attempts a ROR lookup on
            both organizations in a potential pair to confirm if they resolve to the
            same ROR ID.

        Args:
            dry_run: If True, reports the duplicates that would be merged without
                actually performing the merge operations.

        Returns:
            A dictionary containing detailed statistics about the deduplication process.
        """
        try:
            logger.info(
                f"Starting ROR-based organization deduplication (dry_run={dry_run})"
            )

            all_orgs = mongo_handler.get_organizations_by_filter({})
            duplicates_found = []
            ror_duplicates = []
            merged_count = 0

            # Step 1: Find organizations with same ROR ID (definite duplicates)
            ror_groups = {}
            for org in all_orgs:
                ror_id = org.get("ror_id")
                if ror_id:
                    if ror_id not in ror_groups:
                        ror_groups[ror_id] = []
                    ror_groups[ror_id].append(org)

            for ror_id, orgs in ror_groups.items():
                if len(orgs) > 1:
                    ror_duplicates.append(
                        {"ror_id": ror_id, "organizations": orgs, "type": "ror_match"}
                    )

            # Step 2: Use AI matching for organizations without ROR data
            orgs_without_ror = [org for org in all_orgs if not org.get("ror_id")]

            for i, org1 in enumerate(orgs_without_ror):
                for j, org2 in enumerate(orgs_without_ror[i + 1 :], i + 1):
                    # Use AI to check if these are duplicates
                    match_result = llm_service.match_organization_names(
                        org1.get("name", ""), [org2.get("name", "")]
                    )

                    if (
                        match_result
                        and match_result.is_match
                        and match_result.confidence_score >= self.min_match_confidence
                    ):
                        # Try ROR lookup for both organizations
                        org1_ror = self._get_ror_data_with_cache(org1.get("name", ""))
                        org2_ror = self._get_ror_data_with_cache(org2.get("name", ""))

                        duplicate_entry = {
                            "org1": org1,
                            "org2": org2,
                            "confidence": match_result.confidence_score,
                            "reasoning": match_result.reasoning,
                            "org1_ror": org1_ror,
                            "org2_ror": org2_ror,
                            "type": "ai_match_with_ror_verification",
                        }

                        # If both have same ROR ID, they're definitely duplicates
                        if (
                            org1_ror
                            and org2_ror
                            and org1_ror["ror_id"] == org2_ror["ror_id"]
                        ):
                            duplicate_entry["confirmed_by_ror"] = True
                        else:
                            duplicate_entry["confirmed_by_ror"] = False

                        duplicates_found.append(duplicate_entry)

            # Step 3: Perform actual merging if not dry run
            if not dry_run:
                # Merge ROR duplicates first
                for ror_group in ror_duplicates:
                    orgs = ror_group["organizations"]
                    merged_count += self._merge_organizations(orgs)

                # Merge AI-detected duplicates confirmed by ROR
                for dup in duplicates_found:
                    if dup.get("confirmed_by_ror", False):
                        merged_count += self._merge_organizations(
                            [dup["org1"], dup["org2"]]
                        )

            stats = {
                "total_organizations_checked": len(all_orgs),
                "ror_duplicate_groups": len(ror_duplicates),
                "ai_duplicates_found": len(duplicates_found),
                "ror_confirmed_duplicates": len(
                    [d for d in duplicates_found if d.get("confirmed_by_ror")]
                ),
                "organizations_merged": merged_count,
                "dry_run": dry_run,
                "ror_duplicate_details": ror_duplicates if dry_run else [],
                "ai_duplicate_details": duplicates_found if dry_run else [],
            }

            logger.info(f"ROR-based deduplication completed: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Error during ROR-based deduplication: {e}")
            return {"error": str(e)}

    def process_new_affiliation_with_ror(
        self, person_id: str, affiliation_text: str
    ) -> Optional[str]:
        """
        Processes a single new affiliation, applying the full find/create/enrich/deduplicate workflow.

        This method orchestrates the entire pipeline for a new piece of data:
        1. Extracts organization details from the raw affiliation text.
        2. Calls `find_or_create_organization`, which includes an initial ROR lookup.
        3. Explicitly runs an enrichment step if the organization is new.
        4. Runs a targeted deduplication check based on the new organization's ROR ID.
        5. Links the person to the final, authoritative organization record.

        Args:
            person_id: The ObjectId of the person to whom the affiliation belongs.
            affiliation_text: The raw affiliation string to be processed.

        Returns:
            The ObjectId of the final, authoritative organization that the person was
            linked to, or None if the process failed.
        """
        try:
            logger.info(
                f"Processing affiliation for person {person_id}: {affiliation_text}"
            )

            # Step 1: Extract organizations from affiliation text
            organizations = self.extract_organizations_from_affiliations(
                [affiliation_text]
            )

            if not organizations:
                logger.warning(
                    f"No organizations extracted from affiliation: {affiliation_text}"
                )
                return None

            # Process the first (highest confidence) organization
            org_info = organizations[0]
            org_name = org_info.get("name")
            if not org_name:
                logger.warning(
                    f"No organization name found in extracted data: {org_info}"
                )
                return None

            # Step 2: Find or create organization (this will include ROR lookup)
            org_id = self.find_or_create_organization(
                org_name,
                {"type": org_info.get("type"), "location": org_info.get("location")},
            )

            if not org_id:
                logger.error(f"Failed to find or create organization: {org_name}")
                return None

            # Step 3: Check if organization needs ROR enrichment
            org_doc = mongo_handler.get_organizations_by_filter(
                {"_id": mongo_handler._safe_object_id(org_id)}, limit=1
            )

            if org_doc and not org_doc[0].get("ror_id"):
                # Try to enrich with ROR data
                self.enrich_organization_with_ror(org_id, org_name)

            # Step 4: Run targeted deduplication for this organization
            # Get updated organization data after potential ROR enrichment
            org_doc = mongo_handler.get_organizations_by_filter(
                {"_id": mongo_handler._safe_object_id(org_id)}, limit=1
            )

            if org_doc:
                org_data = org_doc[0]
                final_org_id = self._check_for_duplicates_and_merge(org_data)
            else:
                final_org_id = org_id

            # Step 5: Link person to final organization
            success = self.link_person_to_organization(
                person_id,
                final_org_id,
                role=org_info.get("role"),
                department=org_info.get("department"),
                source="affiliation_extraction_with_ror",
            )

            if success:
                logger.info(
                    f"Successfully processed affiliation and linked person {person_id} to organization {final_org_id}"
                )
                return final_org_id
            else:
                logger.error(
                    f"Failed to link person {person_id} to organization {final_org_id}"
                )
                return None

        except Exception as e:
            logger.error(f"Error processing affiliation for person {person_id}: {e}")
            return None
