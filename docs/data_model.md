# Data Model

The project stores collected, extracted, and enriched data in a MongoDB database. This document describes the structure of the main collections used by the system.

The database name and collection names are configured via environment variables (see [Configuration Guide](configuration_guide.md)). The default names are:

*   **Database**: `researcher_db_v4`
*   **Collections**:
    *   `leads`
    *   `organizations`
    *   `research_articles`
    *   `api_data`
    *   `researchers_input_v4` (Legacy)
    *   `candidate_lab_urls_v4` (Legacy)
    *   `extracted_personnel_data_v4` (Legacy)

## `leads` Collection

This is the primary collection for storing information about individual researchers and potential leads. It consolidates data from various sources, including migrated data from legacy collections and enriched data from services like ProxyCurl.

Key fields include:

*   `_id` (ObjectId): The default MongoDB unique identifier.
*   `name` (string): The name of the researcher.
*   `email` (string, optional): Email address.
*   `job_title` (string, optional): Current job title.
*   `linkedin_url` (string, optional): URL to the LinkedIn profile.
*   `research_areas` (array of strings, optional): List of research focus areas.
*   `publications` (array of strings, optional): List of publication titles or references.
*   `affiliation` (string, optional): Raw affiliation text from source.
*   `source` (string): The original source of the lead data (e.g., `"scientific_authors"`, `"extracted_personnel_data_v4"`).
*   `source_id` (string, optional): The ID of the original record in the source collection.
*   `created_at` (ISO timestamp): Timestamp when the lead document was first created.
*   `last_updated` (ISO timestamp): Timestamp when the lead document was last updated.
*   `data_completeness_score` (float, optional): A numerical score (0-100) indicating the completeness of the data fields, calculated by the completeness scoring service.
*   `fit_score` (float, optional): A numerical score (0-100) indicating how well the person's profile fits predefined criteria, calculated by the AI-powered fit scoring service.
*   `fit_score_reasoning` (string, optional): The reasoning provided by the AI for the calculated fit score.
*   `proxycurl_data` (object, optional): Structured data obtained from ProxyCurl enrichment. This object contains detailed information from the LinkedIn profile. Key sub-fields may include:
    *   `full_name` (string)
    *   `occupation` (string)
    *   `headline` (string)
    *   `summary` (string)
    *   `country` (string)
    *   `city` (string)
    *   `experiences` (array of objects): Work experience details.
    *   `education` (array of objects): Education details.
    *   `skills` (array of strings)
    *   `public_identifier` (string)
    *   `contact_info` (object): Includes email, phone, etc.
*   `organization_links` (array of objects, optional): A list of links to organizations the person is affiliated with. Each object includes:
    *   `organization_id` (ObjectId): Reference to the linked organization document in the `organizations` collection.
    *   `role` (string, optional): The person's role at the organization.
    *   `department` (string, optional): The department within the organization.
    *   `affiliation_source` (string): Source of the affiliation information (e.g., `"affiliation_extraction"`, `"proxycurl_enrichment"`).
    *   `current` (boolean): Indicates if this is a current affiliation.
    *   `start_date` (string, optional): Start date of the affiliation.
    *   `end_date` (string, optional): End date of the affiliation.
    *   `confidence_score` (float, optional): Confidence in the accuracy of the link.
*   `connections` (array of objects, optional): A list of detected connections to other researchers. Each object includes:
    *   `connected_person_id` (ObjectId): Reference to the connected person's document in the `leads` collection.
    *   `connection_type` (string): Type of connection (e.g., `"co_author"`, `"lab_colleague"`, `"ai_detected"`).
    *   `relationship_description` (string, optional): A description of the relationship.
    *   `source_type` (string): Source of the connection information (e.g., `"research_article"`, `"lab_website"`, `"ai_detected"`).
    *   `source_reference` (string, optional): Reference to the source (e.g., article DOI, website URL).
    *   `confidence_score` (float, optional): Confidence in the accuracy of the connection.
    *   `detected_at` (ISO timestamp): Timestamp when the connection was detected.
*   `updates` (array of objects, optional): A history of updates applied to this document by different processes.

## `organizations` Collection

This collection stores information about organizations linked to researchers. Data is primarily extracted from affiliations and enriched with ROR and ProxyCurl data.

Key fields include:

*   `_id` (ObjectId): The default MongoDB unique identifier.
*   `name` (string): The primary name of the organization (often the name from the initial source).
*   `canonical_name` (string, optional): A standardized or preferred name for the organization, often derived from ROR.
*   `name_variations` (array of strings, optional): A list of different names or abbreviations found for the organization.
*   `organization_type` (string, optional): Type of organization (e.g., `"university"`, `"company"`).
*   `location` (string, optional): Location information.
*   `ror_id` (string, optional): Research Organization Registry (ROR) ID.
*   `ror_canonical_name` (string, optional): Canonical name from ROR.
*   `ror_country` (string, optional): Country name from ROR.
*   `ror_types` (array of strings, optional): Types of organization from ROR.
*   `ror_matched_at` (ISO timestamp, optional): Timestamp when the ROR match was made.
*   `needs_ror_review` (boolean, optional): Flag indicating if the organization needs manual review for ROR matching.
*   `linkedin_url` (string, optional): URL to the LinkedIn company profile.
*   `proxycurl_data` (object, optional): Structured data obtained from ProxyCurl company enrichment. Key sub-fields may include:
    *   `name` (string)
    *   `tagline` (string)
    *   `description` (string)
    *   `website` (string)
    *   `industry` (string)
    *   `company_size` (array of integers)
    *   `headquarters` (object): Location details.
    *   `company_type` (string)
    *   `founded_year` (integer)
    *   `specialties` (array of strings)
*   `member_count` (integer, optional): Count of leads linked to this organization.
*   `created_at` (ISO timestamp): Timestamp when the organization document was first created.
*   `last_updated` (ISO timestamp): Timestamp when the organization document was last updated.
*   `merged_from_ids` (array of ObjectId, optional): A list of IDs of organization documents that were merged into this one during deduplication.

## `research_articles` Collection

This collection stores metadata and abstract information for scientific publications, consolidating data from sources like PubMed and Arxiv. It is an evolution of the legacy `scientific_articles` collection.

Key fields include:

*   `_id` (ObjectId): The default MongoDB unique identifier.
*   `title` (string): The title of the publication.
*   `abstract` (string): The abstract of the article.
*   `publication_date` (string): The publication date (format may vary depending on source).
*   `journal` (string, optional): The journal name.
*   `doi` (string, optional): Digital Object Identifier.
*   `pubmed_id` (string, optional): PubMed ID.
*   `arxiv_id` (string, optional): Arxiv ID.
*   `source` (string): The source of the article (e.g., `"pubmed"`, `"arxiv"`).
*   `authors` (array of objects): A list of author information as provided by the source. Key fields for each author object may include:
    *   `name` (string)
    *   `firstname` (string, optional)
    *   `lastname` (string, optional)
    *   `affiliation` (string, optional)
*   `retrieved_at` (ISO timestamp): Timestamp when the article was first inserted.
*   `evaluation` (object, optional): Results from the article evaluation service. Key sub-fields may include:
    *   `topic` (string)
    *   `relevance_score` (float)
    *   `reasoning` (string)
    *   `evaluated_at` (ISO timestamp)
*   `updates` (array of objects, optional): A history of updates applied to this document.

## `api_data` Collection

This collection logs details of API calls made by the scrapers and services for monitoring and debugging.

Key fields include:

*   `_id` (ObjectId): The default MongoDB unique identifier.
*   `query_key` (string): A key identifying the specific query or operation.
*   `source` (string): The name of the component or service that made the API call (e.g., `"PubMedScraper"`, `"RORClient"`, `"ProxyCurlEnrichmentService"`).
*   `timestamp` (datetime): The UTC timestamp of the API call.
*   `query_params` (object, optional): A dictionary containing the parameters sent in the API request.
*   `response_data` (object, optional): The raw or summarized response data received from the API. Sensitive data should be excluded or masked.
*   `successful` (boolean): Indicates whether the API request was considered successful.
*   `error` (string, optional): Error message if the API call failed.
*   `duration_seconds` (float, optional): Duration of the API call.

## Legacy Collections

These collections (`researchers_input_v4`, `candidate_lab_urls_v4`, `extracted_personnel_data_v4`, `scientific_articles`, `scientific_authors`) represent the data model of the previous version of the system. Data from these collections is migrated to the new `leads`, `organizations`, and `research_articles` collections. They are kept for historical purposes and potential re-migration if needed. Refer to the old documentation or code for their specific structures if necessary, but focus on the new collections for current data analysis.

Understanding this updated data model is essential for effectively querying the database, analyzing the collected data, and utilizing the output of the various pipelines and services.
