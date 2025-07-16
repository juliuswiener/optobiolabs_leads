"""
Connection Detection Service

This service is responsible for identifying and managing relationships (connections)
between researchers based on shared affiliations, co-authorship on articles, and
AI-powered analysis of unstructured text. It plays a crucial role in building a
network graph of the research landscape.

Why this service exists:
- To centralize the logic for relationship detection, making it reusable across
  different data processing pipelines (e.g., lab website scraping, article processing).
- To provide a clear and consistent way to create, store, and query connections
  between individuals in the database.
- To abstract the complexities of relationship detection (e.g., AI-based analysis,
  database lookups, duplicate prevention) from the main application logic.
"""

import logging
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from bson import ObjectId

from src.shared import config, llm_service, mongo_handler
from src.shared.logging_setup import log_with_context, set_correlation_id
from src.shared.pydantic_models import Connection, PersonDetail, RelationshipDetection

logger = logging.getLogger(__name__)


class ConnectionDetectionService:
    """
    Service for detecting and managing connections between researchers.

    This class encapsulates all business logic related to identifying, creating,
    and storing relationships between individuals based on various data sources.
    """

    def __init__(self, runtime_params: dict = None):
        """
        Initializes the ConnectionDetectionService.

        Args:
            runtime_params (dict, optional): A dictionary of runtime parameters
                that can override default configurations, such as confidence thresholds.
                This allows for dynamic adjustment of the service's behavior.
        """
        self.min_confidence = 0.5
        self._cancelled = False  # Flag for supporting task cancellation

        # Apply runtime parameters to override default settings
        if runtime_params:
            log_with_context(
                logger,
                logging.INFO,
                "Applying runtime parameters to ConnectionDetectionService",
                operation="service_init",
                count=len(runtime_params),
            )

            if "confidenceThreshold" in runtime_params:
                self.min_confidence = runtime_params["confidenceThreshold"]
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Overriding confidence threshold: {self.min_confidence}",
                    operation="service_init",
                )

    def cancel(self):
        """
        Signals the service to gracefully cancel its ongoing operations.
        This is essential for managing long-running batch processes.
        """
        self._cancelled = True
        log_with_context(
            logger,
            logging.INFO,
            "Connection Detection service cancellation requested",
            operation="service_cancel",
        )

    def detect_lab_connections(
        self, personnel_list: List[PersonDetail], source_url: str
    ) -> List[Tuple[str, Connection]]:
        """
        Creates connections between people found on the same lab website.

        This method assumes that individuals listed together on a single lab page
        are colleagues, creating a high-confidence "lab_colleague" connection
        between all pairs of individuals found.

        Args:
            personnel_list: A list of `PersonDetail` objects representing the
                            individuals found on the webpage.
            source_url: The URL of the lab website where the personnel were found,
                        used as the source reference for the connection.

        Returns:
            A list of (person_id, Connection) tuples, ready to be stored.
        """
        connections = []

        if len(personnel_list) < 2:
            return connections

        logger.info(
            f"Detecting lab connections for {len(personnel_list)} people from {source_url}"
        )

        # Create connections between all pairs of individuals (lab colleagues)
        for i, person1 in enumerate(personnel_list):
            for j, person2 in enumerate(personnel_list[i + 1 :], i + 1):
                # Get MongoDB IDs for both people to establish the link
                person1_id = self._find_person_id(person1.name, person1.email)
                person2_id = self._find_person_id(person2.name, person2.email)

                if person1_id and person2_id:
                    # Create a bidirectional connection
                    connection = Connection(
                        connected_person_id=person2_id,
                        connection_type="lab_colleague",
                        relationship_description=f"Found together on lab website",
                        source_type="lab_website",
                        source_reference=source_url,
                        confidence_score=0.9,  # High confidence for same lab website
                        detected_at=datetime.now().isoformat(),
                    )
                    connections.append((person1_id, connection))

                    reverse_connection = Connection(
                        connected_person_id=person1_id,
                        connection_type="lab_colleague",
                        relationship_description=f"Found together on lab website",
                        source_type="lab_website",
                        source_reference=source_url,
                        confidence_score=0.9,
                        detected_at=datetime.now().isoformat(),
                    )
                    connections.append((person2_id, reverse_connection))
                else:
                    if not person1_id:
                        logger.debug(f"Could not find person ID for {person1.name}")
                    if not person2_id:
                        logger.debug(f"Could not find person ID for {person2.name}")

        logger.info(f"Created {len(connections)} lab colleague connections")
        return connections

    def detect_article_coauthors(
        self, article_authors: List[str], article_doi: str
    ) -> List[Tuple[str, Connection]]:
        """
        Creates connections between co-authors of a research article.

        Co-authorship is a strong indicator of a professional relationship. This
        method creates high-confidence "co_author" connections between all
        authors listed on a single publication.

        Args:
            article_authors: A list of author names from the article.
            article_doi: The DOI of the article, used as the source reference.

        Returns:
            A list of (person_id, Connection) tuples, ready to be stored.
        """
        connections = []

        if len(article_authors) < 2:
            return connections

        logger.info(
            f"Detecting co-author connections for {len(article_authors)} authors from {article_doi}"
        )

        # Create connections between all pairs of co-authors
        for i, author1 in enumerate(article_authors):
            for j, author2 in enumerate(article_authors[i + 1 :], i + 1):
                # Find person IDs in the database
                person1_id = self._find_person_id(author1)
                person2_id = self._find_person_id(author2)

                if person1_id and person2_id:
                    # Create a bidirectional connection
                    connection = Connection(
                        connected_person_id=person2_id,
                        connection_type="co_author",
                        relationship_description=f"Co-authors on research article",
                        source_type="research_article",
                        source_reference=article_doi,
                        confidence_score=0.95,  # Very high confidence for co-authorship
                        detected_at=datetime.now().isoformat(),
                    )
                    connections.append((person1_id, connection))

                    reverse_connection = Connection(
                        connected_person_id=person1_id,
                        connection_type="co_author",
                        relationship_description=f"Co-authors on research article",
                        source_type="research_article",
                        source_reference=article_doi,
                        confidence_score=0.95,
                        detected_at=datetime.now().isoformat(),
                    )
                    connections.append((person2_id, reverse_connection))

        logger.info(f"Created {len(connections)} co-author connections")
        return connections

    def detect_ai_relationships(
        self, relationships: RelationshipDetection, source_url: str
    ) -> List[Tuple[str, Connection]]:
        """
        Creates connections from AI-detected relationships in unstructured text.

        This method processes the output of an LLM that has analyzed text to
        identify relationships (e.g., supervisor-student). It converts these
        detections into structured `Connection` objects.

        Args:
            relationships: A `RelationshipDetection` object containing the
                           AI-detected relationship data.
            source_url: The source URL of the text that was analyzed.

        Returns:
            A list of (person_id, Connection) tuples, ready to be stored.
        """
        connections = []

        if not relationships or not relationships.relationships:
            return connections

        logger.info(
            f"Processing {len(relationships.relationships)} AI-detected relationships from {source_url}"
        )

        for rel in relationships.relationships:
            confidence = rel.get("confidence", 0)
            if confidence < self.min_confidence:
                logger.debug(f"Skipping relationship with low confidence: {confidence}")
                continue

            person1_name = rel.get("person1")
            person2_name = rel.get("person2")

            if not person1_name or not person2_name:
                logger.warning(f"Skipping relationship with missing names: {rel}")
                continue

            person1_id = self._find_person_id(person1_name)
            person2_id = self._find_person_id(person2_name)

            if person1_id and person2_id:
                # Create the forward connection
                connection = Connection(
                    connected_person_id=person2_id,
                    connection_type=rel.get("relationship_type", "ai_detected"),
                    relationship_description=rel.get("description", ""),
                    source_type="ai_detected",
                    source_reference=source_url,
                    confidence_score=confidence,
                    detected_at=datetime.now().isoformat(),
                )
                connections.append((person1_id, connection))

                # Create the reverse connection with a swapped relationship type if applicable
                reverse_type = self._get_reverse_relationship_type(
                    rel.get("relationship_type", "ai_detected")
                )
                reverse_connection = Connection(
                    connected_person_id=person1_id,
                    connection_type=reverse_type,
                    relationship_description=rel.get("description", ""),
                    source_type="ai_detected",
                    source_reference=source_url,
                    confidence_score=confidence,
                    detected_at=datetime.now().isoformat(),
                )
                connections.append((person2_id, reverse_connection))

        logger.info(f"Created {len(connections)} AI-detected connections")
        return connections

    def store_connections(
        self, connections: List[Tuple[str, Connection]]
    ) -> Dict[str, int]:
        """
        Stores a list of connections in the database.

        This method efficiently adds new connections to the `leads` collection,
        checking for duplicates to avoid redundant entries.

        Args:
            connections: A list of (person_id, Connection) tuples to be stored.

        Returns:
            A dictionary containing statistics about the storage operation
            (e.g., number stored, skipped, errors).
        """
        stats = {"stored": 0, "skipped": 0, "errors": 0}

        logger.info(f"Storing {len(connections)} connections to database")

        for person_id, connection in connections:
            try:
                # Prevent duplicate connections from being added
                if self._connection_exists(person_id, connection):
                    stats["skipped"] += 1
                    continue

                # Add the connection to the person's document in the 'leads' collection
                success = mongo_handler.add_connection_to_lead(person_id, connection)
                if success:
                    stats["stored"] += 1
                else:
                    stats["errors"] += 1

            except Exception as e:
                logger.error(f"Error storing connection for person {person_id}: {e}")
                stats["errors"] += 1

        logger.info(f"Connection storage completed: {stats}")
        return stats

    def _find_person_id(self, name: str, email: str = None) -> Optional[str]:
        """
        Finds a person's document ID in the database by name and optionally email.

        This is a key utility for linking connections to the correct individuals.
        It employs a multi-step search strategy for robustness.

        Args:
            name: The name of the person to find.
            email: Optional email address for a more specific search.

        Returns:
            The person's MongoDB ObjectId as a string if found, otherwise None.
        """
        if not name or not isinstance(name, str) or not name.strip():
            logger.warning(f"Invalid name provided for person lookup: {name}")
            return None

        try:
            # 1. Try exact name match first
            query = {"name": name}
            leads = mongo_handler.get_leads_by_filter(query, limit=1)
            if leads and len(leads) > 0 and "_id" in leads[0]:
                return str(leads[0]["_id"])

            # 2. If email is provided, try a more specific combination
            if email and isinstance(email, str) and email.strip():
                query = {"name": name, "email": email}
                leads = mongo_handler.get_leads_by_filter(query, limit=1)
                if leads and len(leads) > 0 and "_id" in leads[0]:
                    return str(leads[0]["_id"])

            # 3. Fallback to a case-insensitive name match
            query = {"name": {"$regex": f"^{name}$", "$options": "i"}}
            leads = mongo_handler.get_leads_by_filter(query, limit=1)
            if leads and len(leads) > 0 and "_id" in leads[0]:
                return str(leads[0]["_id"])

            return None

        except Exception as e:
            logger.error(f"Error finding person ID for '{name}': {e}")
            return None

    def _connection_exists(self, person_id: str, connection: Connection) -> bool:
        """
        Checks if a specific connection already exists for a person.

        This prevents the creation of duplicate relationship entries, ensuring
        data integrity.

        Args:
            person_id: The ID of the person to check.
            connection: The `Connection` object to check for.

        Returns:
            True if the connection already exists, False otherwise.
        """
        if not person_id or not connection:
            return False

        try:
            object_id = mongo_handler._safe_object_id(person_id)
            if not object_id:
                logger.error(f"Invalid person_id for connection check: {person_id}")
                return False

            person_doc = mongo_handler.get_leads_by_filter({"_id": object_id}, limit=1)
            if not person_doc or len(person_doc) == 0:
                return False

            existing_connections = person_doc[0].get("connections", [])
            if not existing_connections or not isinstance(existing_connections, list):
                return False

            # Check for a connection with the same target person, type, and source
            for existing in existing_connections:
                if not isinstance(existing, dict):
                    continue
                if (
                    existing.get("connected_person_id")
                    == connection.connected_person_id
                    and existing.get("connection_type") == connection.connection_type
                    and existing.get("source_reference") == connection.source_reference
                ):
                    return True
            return False

        except Exception as e:
            logger.error(
                f"Error checking connection existence for person {person_id}: {e}"
            )
            return False

    def _get_reverse_relationship_type(self, relationship_type: str) -> str:
        """
        Determines the reverse relationship type for creating bidirectional connections.
        For example, the reverse of "supervisor_student" is "student_supervisor".

        Args:
            relationship_type: The original relationship type.

        Returns:
            The corresponding reverse relationship type.
        """
        reverse_map = {
            "supervisor_student": "student_supervisor",
            "student_supervisor": "supervisor_student",
            "collaboration": "collaboration",
            "same_lab": "same_lab",
            "lab_colleague": "lab_colleague",
            "co_author": "co_author",
        }
        return reverse_map.get(relationship_type, relationship_type)

    def get_connection_stats(self) -> Dict[str, Any]:
        """
        Retrieves statistics about the connections stored in the database.

        Provides insights into the overall state of the relationship graph,
        including total connections and breakdown by type.

        Returns:
            A dictionary containing connection statistics.
        """
        try:
            # Get all leads that have at least one connection
            leads_with_connections = mongo_handler.get_leads_by_filter(
                {"connections": {"$exists": True, "$ne": []}}
            )

            total_connections = 0
            connection_types = {}

            for lead in leads_with_connections:
                connections = lead.get("connections", [])
                total_connections += len(connections)

                for conn in connections:
                    conn_type = conn.get("connection_type", "unknown")
                    connection_types[conn_type] = connection_types.get(conn_type, 0) + 1

            return {
                "total_leads_with_connections": len(leads_with_connections),
                "total_connections": total_connections,
                "connection_types": connection_types,
                "average_connections_per_lead": (
                    total_connections / len(leads_with_connections)
                    if leads_with_connections
                    else 0
                ),
            }

        except Exception as e:
            logger.error(f"Error getting connection stats: {e}")
            return {}

    def batch_detect_connections(
        self,
        personnel_batch: List[Dict[str, Any]],
        batch_size: int = 100,
        max_batches: int = None,
        connection_types: List[str] = None,
        progress_callback: Optional[Callable] = None,
        task_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Batch process personnel for connection detection with AI-powered relationship analysis.

        This method is designed for large-scale processing, iterating through batches
        of personnel records to detect and store connections efficiently.

        Args:
            personnel_batch: A list of personnel records to process.
            batch_size: The number of personnel to process in each batch.
            max_batches: An optional limit on the number of batches to process.
            connection_types: The types of connections to detect (e.g., "colleague").
            progress_callback: An optional callback function for progress updates.
            task_id: An optional task ID for logging and cancellation context.

        Returns:
            A dictionary containing statistics about the batch processing results.
        """
        stats = {
            "personnel_processed": 0,
            "batches_processed": 0,
            "connections_detected": 0,
            "connections_stored": 0,
            "ai_calls_made": 0,
            "errors": 0,
        }

        if not personnel_batch:
            log_with_context(
                logger,
                logging.INFO,
                "No personnel provided for connection detection",
                operation="batch_detect_connections",
                task_id=task_id,
            )
            return stats

        # Default connection types if not specified
        if not connection_types:
            connection_types = ["colleague", "coauthor", "collaboration"]

        log_with_context(
            logger,
            logging.INFO,
            f"Starting batch connection detection for {len(personnel_batch)} personnel",
            operation="batch_detect_connections",
            task_id=task_id,
            count=len(personnel_batch),
        )

        total_personnel = len(personnel_batch)
        total_batches = (
            min((total_personnel + batch_size - 1) // batch_size, max_batches)
            if max_batches
            else (total_personnel + batch_size - 1) // batch_size
        )

        if progress_callback:
            progress_callback(
                "Starting connection detection", 0, total_personnel, 0, total_batches
            )

        # Process in batches
        for batch_start in range(0, total_personnel, batch_size):
            # Check for cancellation request
            if self._cancelled:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Connection detection cancelled after {stats['personnel_processed']} personnel",
                    operation="batch_detect_connections",
                    task_id=task_id,
                    count=stats["personnel_processed"],
                )
                break

            # Check max batches limit
            if max_batches and stats["batches_processed"] >= max_batches:
                log_with_context(
                    logger,
                    logging.INFO,
                    f"Reached maximum batch limit: {max_batches}",
                    operation="batch_detect_connections",
                    task_id=task_id,
                )
                break

            batch_end = min(batch_start + batch_size, total_personnel)
            current_batch = personnel_batch[batch_start:batch_end]

            if progress_callback:
                progress_callback(
                    f"Processing batch {stats['batches_processed'] + 1}/{total_batches}",
                    stats["personnel_processed"],
                    total_personnel,
                    stats["batches_processed"],
                    total_batches,
                )

            # Process the current batch
            try:
                batch_result = self._process_personnel_batch(
                    current_batch, connection_types, task_id
                )

                # Update overall statistics
                stats["personnel_processed"] += batch_result.get(
                    "personnel_processed", 0
                )
                stats["connections_detected"] += batch_result.get(
                    "connections_detected", 0
                )
                stats["connections_stored"] += batch_result.get("connections_stored", 0)
                stats["ai_calls_made"] += batch_result.get("ai_calls_made", 0)
                stats["errors"] += batch_result.get("errors", 0)
                stats["batches_processed"] += 1

                if progress_callback:
                    progress_callback(
                        f"Completed batch {stats['batches_processed']}/{total_batches}",
                        stats["personnel_processed"],
                        total_personnel,
                        stats["batches_processed"],
                        total_batches,
                    )

                log_with_context(
                    logger,
                    logging.INFO,
                    f"Batch {stats['batches_processed']} completed: processed {len(current_batch)} personnel",
                    operation="batch_detect_connections",
                    task_id=task_id,
                    count=len(current_batch),
                )

            except Exception as e:
                log_with_context(
                    logger,
                    logging.ERROR,
                    f"Error processing batch {stats['batches_processed'] + 1}",
                    operation="batch_detect_connections",
                    task_id=task_id,
                    error_context=str(e),
                )
                stats["errors"] += 1
                stats["batches_processed"] += 1

        log_with_context(
            logger,
            logging.INFO,
            f"Batch connection detection completed",
            operation="batch_detect_connections",
            task_id=task_id,
            personnel_processed=stats["personnel_processed"],
            connections_detected=stats["connections_detected"],
            connections_stored=stats["connections_stored"],
            batches_processed=stats["batches_processed"],
        )

        return stats

    def _process_personnel_batch(
        self,
        personnel_batch: List[Dict[str, Any]],
        connection_types: List[str],
        task_id: Optional[str] = None,
    ) -> Dict[str, int]:
        """
        Processes a single batch of personnel for connection detection.

        This internal method handles the AI-based analysis for a given batch
        and stores the resulting connections.

        Args:
            personnel_batch: A list of personnel records for the current batch.
            connection_types: The types of connections to detect.
            task_id: An optional task ID for logging.

        Returns:
            A dictionary of statistics for the processed batch.
        """
        stats = {
            "personnel_processed": 0,
            "connections_detected": 0,
            "connections_stored": 0,
            "ai_calls_made": 0,
            "errors": 0,
        }

        all_connections = []

        try:
            # Use AI to detect relationships within this batch
            if len(personnel_batch) > 1:
                # Create a text description of personnel for AI analysis
                personnel_descriptions = []
                for person in personnel_batch:
                    name = person.get("name", "Unknown")
                    title = person.get("job_title", "")
                    affiliations = person.get("affiliations", [])
                    affiliation_text = ", ".join(affiliations) if affiliations else ""

                    description = f"{name}"
                    if title:
                        description += f" ({title})"
                    if affiliation_text:
                        description += f" - {affiliation_text}"

                    personnel_descriptions.append(description)

                # Call AI service to detect relationships
                log_with_context(
                    logger,
                    logging.DEBUG,
                    f"Analyzing relationships for {len(personnel_batch)} personnel",
                    operation="ai_relationship_detection",
                    task_id=task_id,
                    count=len(personnel_batch),
                )

                try:
                    # NOTE: AI relationship detection in batch mode is currently a placeholder.
                    # This can be enhanced with a more sophisticated LLM integration.
                    relationships = None
                    stats["ai_calls_made"] += 1

                    if relationships and relationships.relationships:
                        # Convert AI-detected relationships to Connection objects
                        ai_connections = self.detect_ai_relationships(
                            relationships, "batch_analysis"
                        )
                        all_connections.extend(ai_connections)
                        stats["connections_detected"] += len(ai_connections)

                        log_with_context(
                            logger,
                            logging.DEBUG,
                            f"AI detected {len(ai_connections)} relationships",
                            operation="ai_relationship_detection",
                            task_id=task_id,
                            count=len(ai_connections),
                        )

                except Exception as e:
                    log_with_context(
                        logger,
                        logging.ERROR,
                        f"Error in AI relationship detection",
                        operation="ai_relationship_detection",
                        task_id=task_id,
                        error_context=str(e),
                    )
                    stats["errors"] += 1

            # Store all detected connections for this batch
            if all_connections:
                storage_result = self.store_connections(all_connections)
                stats["connections_stored"] = storage_result.get("stored", 0)
                stats["errors"] += storage_result.get("errors", 0)

            stats["personnel_processed"] = len(personnel_batch)

        except Exception as e:
            log_with_context(
                logger,
                logging.ERROR,
                f"Error processing personnel batch",
                operation="_process_personnel_batch",
                task_id=task_id,
                error_context=str(e),
            )
            stats["errors"] += 1

        return stats
