# Project Implementation Guide

## Completed Components
- **Initial Analysis of `scripts` directory** - All 13 scripts have been analyzed to understand their purpose, functionality, and dependencies. - 2025-07-09
- **README.md Documentation Update** - Successfully created comprehensive documentation for all scripts in the `scripts/` directory with logical categorization and detailed usage instructions. - 2025-07-09
- **Script Categorization in README.md** - Scripts organized into four logical categories: Data Migration & Schema Management, Database Diagnostics & Repair, Data Enrichment & Processing, and Analysis & Monitoring. - 2025-07-09
- **Usage Instructions for Each Script** - Added comprehensive usage examples with command-line syntax and common parameters for all 13 scripts. - 2025-07-09
- **"When to use" Section for Scripts** - Documented practical scenarios and use cases for each script to guide users on appropriate usage. - 2025-07-09
- **Script Dependencies Documentation** - Detailed prerequisites, environment requirements, and dependent services for each script. - 2025-07-09
- **Website Data Enrichment for Leads** - Comprehensive analysis completed with specific recommendations for using ProxyCurl enrichment service via unified CLI command `python -m src.app.main run-pipeline --component proxycurl_enrichment` - 2025-07-09
- **Data Requirements Clarification for Website Enrichment** - Technical analysis completed confirming that ProxyCurl enrichment works independently and does NOT require processed affiliations first. ProxyCurl enrichment can work directly with existing LinkedIn URLs in leads/organizations collections. The services are independent: affiliation processing creates organization records and links, while ProxyCurl enrichment adds profile data. Minimum data requirement: `linkedin_url` field must exist and not be empty. - 2025-07-09
- **Correct Website Enrichment Analysis** - Comprehensive analysis completed identifying the existing website scraping functionality that was missed in previous analysis. The system has extensive website scraping capabilities through the researcher data extraction pipelines with CLI commands: `python -m src.app.main run-pipeline --component researcher_discovery` and `python -m src.app.main run-pipeline --component researcher_extraction`. Full functionality documented with accurate usage instructions. - 2025-07-09
- **Website Discovery & Scraping Process Clarification** - Comprehensive technical analysis completed identifying specific data fields used in both discovery and scraping processes. Analysis confirms these are two sequential processes where Process 02 (extraction) depends on Process 01 (discovery). Detailed field mappings, data flow analysis, and process dependencies documented with specific database field names and code references. - 2025-07-09
- **Organization Linking Integration for Website Enrichment** - Comprehensive investigation completed revealing the sophisticated organization linking system integrated into the website scraping process. The system uses [`OrganizationLinkingService`](src/services/organization_linking.py) with ROR (Research Organization Registry) integration, AI-powered organization matching, and automatic deduplication. Website extraction process creates organization records from extracted personnel data, links them to a centralized organizations collection, and establishes lead-organization relationships through organization_links fields. Full analysis documented with data model specifications and integration points. - 2025-07-09

## In Progress
- None

## Pending Implementation
- None

## Design Decisions & Changes
- **Script Categorization** - Scripts were grouped into four logical categories: Data Migration & Schema Management, Database Diagnostics & Repair, Data Enrichment & Processing, and Analysis & Monitoring. This provides a clearer structure for the documentation. - 2025-07-09
- **Implementation Guide Format** - The Implementation Guide follows the structure requested, providing a clear overview of the project status and next steps. - 2025-07-09
- **Documentation Integration** - The new Scripts Directory Documentation section was strategically placed between "System Architecture" and "Configuration" sections in the README.md for logical flow. - 2025-07-09
- **Comprehensive Documentation Format** - Each script includes four key sections: Purpose, Usage (with code examples), When to Use (practical scenarios), and Dependencies. - 2025-07-09
- **ProxyCurl Enrichment Data Flow Clarification** - Analysis of `src/services/proxycurl_enrichment.py` and `src/shared/mongo_handler.py` confirmed that ProxyCurl enrichment operates independently of affiliation processing. The enrichment service queries leads/organizations with existing `linkedin_url` fields and does not require processed affiliations or organization links. Both services can run independently: affiliation processing creates organization records and establishes lead-organization relationships, while ProxyCurl enrichment adds LinkedIn profile data to existing leads/organizations. - 2025-07-09
- **Website Scraping Analysis Correction** - Previous analysis incorrectly concluded that the system lacked website scraping functionality. Thorough examination revealed extensive existing website scraping capabilities through the researcher data extraction pipelines. The system includes Google CSE search, website discovery, HTML/Playwright scraping, LLM-powered personnel extraction, and comprehensive CLI integration. All functionality is production-ready and fully implemented. - 2025-07-09

## Website Enrichment Analysis Results - CORRECTED

### Current System Capabilities

The system has **extensive website scraping functionality** through the researcher data extraction pipelines that was missed in previous analysis.

#### Existing Website Scraping Components

1. **Researcher Discovery Pipeline** ([`src/pipelines/researcher_data_extraction/process_01_discovery.py`](src/pipelines/researcher_data_extraction/process_01_discovery.py)):
   - [`search_google_cse()`](src/pipelines/researcher_data_extraction/process_01_discovery.py:45) - Google Custom Search Engine integration
   - [`main()`](src/pipelines/researcher_data_extraction/process_01_discovery.py:72) - Discovery process with batch processing and filtering
   - **CLI Command**: `python -m src.app.main run-pipeline --component researcher_discovery`
   - **Advanced Parameters**: `--param force-all=true`, `--param batch-size=50`, `--param researcher-ids=ID1,ID2`

2. **Researcher Extraction Pipeline** ([`src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py)):
   - Full website scraping with HTTP requests and Playwright fallback
   - LLM-powered personnel extraction from scraped content
   - Email extraction from websites using [`extract_emails_from_html()`](src/utils/web_utils.py:172)
   - Academic profile link discovery using [`extract_academic_profile_links()`](src/utils/web_utils.py:206)
   - **CLI Command**: `python -m src.app.main run-pipeline --component researcher_extraction`

3. **Core Web Scraping Utilities** ([`src/utils/web_utils.py`](src/utils/web_utils.py)):
   - [`fetch_page_content_requests()`](src/utils/web_utils.py:46) - HTTP requests with retry logic and rate limiting
   - [`fetch_page_content_playwright()`](src/utils/web_utils.py:67) - JavaScript-enabled scraping with Playwright for dynamic content
   - [`clean_html_and_convert_to_markdown()`](src/utils/web_utils.py:142) - HTML cleaning and Markdown conversion
   - [`extract_emails_from_html()`](src/utils/web_utils.py:172) - Email extraction from HTML content
   - [`extract_academic_profile_links()`](src/utils/web_utils.py:206) - Academic profile link extraction and ranking

### Complete Website Scraping Data Flow

```
Researcher Names → Google CSE Search → Website Discovery → Website Scraping → Personnel Extraction → Data Storage
```

#### Process 01: Website Discovery
- Searches Google CSE for researcher lab websites
- Uses LLM verification to confirm websites are legitimate research labs
- Stores candidate URLs for extraction
- Status tracking through MongoDB pipeline statuses

#### Process 02: Website Extraction & Storage
- Fetches HTML content using requests/Playwright
- Extracts emails and academic profile links
- Converts HTML to markdown for LLM processing
- Uses LLM to extract personnel data from website content
- Calculates completeness and fit scores
- Integrates with ROR (Research Organization Registry) for organization linking

### CLI Commands for Website Enrichment

#### Basic Usage
```bash
# Discover researcher lab websites
python -m src.app.main run-pipeline --component researcher_discovery

# Extract personnel data from discovered websites
python -m src.app.main run-pipeline --component researcher_extraction

# Run both processes in sequence
python -m src.app.main run-pipeline --component all
```

#### Advanced Usage
```bash
# Force process all researchers regardless of status
python -m src.app.main run-pipeline --component researcher_discovery --param force-all=true

# Process specific researchers by ID
python -m src.app.main run-pipeline --component researcher_discovery --param researcher-ids=507f1f77bcf86cd799439011,507f1f77bcf86cd799439012

# Process with custom batch size
python -m src.app.main run-pipeline --component researcher_discovery --param batch-size=100

# Process with custom status filter
python -m src.app.main run-pipeline --component researcher_discovery --param status-filter=pending_discovery
```

### Data Extraction Capabilities

**From Lab Websites, the system extracts:**
- Personnel names, roles, and contact information
- Email addresses (using [`extract_emails_from_html()`](src/utils/web_utils.py:172))
- Academic profile links (using [`extract_academic_profile_links()`](src/utils/web_utils.py:206))
- Research areas and interests
- Laboratory descriptions and focus areas
- Organizational affiliations with ROR integration

### Integration with Existing Systems

**Complements ProxyCurl Enrichment:**
- Website scraping: Extracts personnel data from lab websites
- ProxyCurl enrichment: Enriches LinkedIn profile data
- Both services are independent and can run in parallel

**Usage Pattern:**
```bash
# Website scraping (existing functionality)
python -m src.app.main run-pipeline --component researcher_discovery
python -m src.app.main run-pipeline --component researcher_extraction

# LinkedIn enrichment (existing)
python -m src.app.main run-pipeline --component proxycurl_enrichment
```

### Current Status: Fully Implemented and Production-Ready

The system has **complete website scraping functionality** that is:
1. ✅ **Fully implemented** with CLI commands
2. ✅ **Production-ready** with error handling and retry logic
3. ✅ **Integrated** with LLM services for intelligent extraction
4. ✅ **Scalable** with batch processing and status tracking
5. ✅ **Configurable** with extensive parameter support

## Website Discovery & Scraping Process Technical Specifications

### Data Fields Analysis

#### 1. Website Discovery Process (`process_01_discovery.py`)

**Input Fields (from `researchers_input` collection):**
- [`_id`](src/pipelines/researcher_data_extraction/process_01_discovery.py:182) - Researcher ObjectId (required)
- [`name`](src/pipelines/researcher_data_extraction/process_01_discovery.py:183) - Researcher name (required, validates presence)
- [`affiliation`](src/pipelines/researcher_data_extraction/process_01_discovery.py:184) - Researcher affiliation (optional, defaults to "")
- [`pipeline_status`](src/pipelines/researcher_data_extraction/process_01_discovery.py:141) - Current processing status (used for filtering)

**Output Fields (written to `candidate_urls` collection):**
- [`original_researcher_doc_id`](src/pipelines/researcher_data_extraction/process_01_discovery.py:226) - Reference to source researcher
- [`original_researcher_name`](src/pipelines/researcher_data_extraction/process_01_discovery.py:227) - Researcher name for reference
- [`original_researcher_affiliation`](src/pipelines/researcher_data_extraction/process_01_discovery.py:228) - Researcher affiliation for reference
- [`url`](src/pipelines/researcher_data_extraction/process_01_discovery.py:229) - Discovered lab website URL
- [`page_title`](src/pipelines/researcher_data_extraction/process_01_discovery.py:230) - HTML page title from search results
- [`search_snippet`](src/pipelines/researcher_data_extraction/process_01_discovery.py:231) - Google search snippet
- [`status`](src/pipelines/researcher_data_extraction/process_01_discovery.py:232) - Processing status (set to `pending_extraction`)
- [`discovery_method`](src/pipelines/researcher_data_extraction/process_01_discovery.py:233) - Method used ("google_cse_gemini_v4")
- [`discovered_at`](src/pipelines/researcher_data_extraction/process_01_discovery.py:234) - Timestamp of discovery

**Status Updates (written to `researchers_input` collection):**
- [`pipeline_status`](src/pipelines/researcher_data_extraction/process_01_discovery.py:264) - Updated to reflect discovery results
- [`last_processed_at`](src/shared/mongo_handler.py:242) - Timestamp of last processing

#### 2. Website Scraping Process (`process_02_extraction_and_storage.py`)

**Input Fields (from `candidate_urls` collection):**
- [`_id`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:48) - Candidate URL ObjectId (required)
- [`url`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:49) - URL to scrape (required)
- [`original_researcher_name`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:50) - Original researcher name for context
- [`status`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:41) - Must be `pending_extraction`

**Output Fields (written to `extracted_personnel` collection):**
- [`name`](src/shared/pydantic_models.py:19) - Person's full name
- [`role`](src/shared/pydantic_models.py:20) - Job title/role
- [`email`](src/shared/pydantic_models.py:24) - Personal email address
- [`research_fields`](src/shared/pydantic_models.py:28) - List of research areas
- [`data_completeness_score`](src/shared/pydantic_models.py:34) - Completeness score (0.0-1.0)
- [`fit_score`](src/shared/pydantic_models.py:38) - Fit score (0.0-1.0)
- [`fit_score_reasoning`](src/shared/pydantic_models.py:42) - LLM reasoning for fit score
- [`source_lab_url`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:344) - Source website URL
- [`source_candidate_id`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:345) - Reference to candidate URL
- [`extracted_at`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:346) - Extraction timestamp

**Status Updates (written to `candidate_urls` collection):**
- [`status`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:397) - Updated processing status
- [`status_details`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:398) - Additional status information
- [`last_processed_at`](src/shared/mongo_handler.py:318) - Timestamp of last processing

### Process Relationship Analysis

**Sequential Dependencies:**
- ✅ **Process 02 depends on Process 01** - [`get_candidate_urls_to_extract()`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:41) queries for URLs with `pending_extraction` status
- ❌ **Cannot run independently** - Process 02 requires candidate URLs created by Process 01
- 🔄 **Data flow**: `researchers_input` → `candidate_urls` → `extracted_personnel`

**Exact Data Flow:**
```
researchers_input[_id, name, affiliation, pipeline_status]
    ↓ (Process 01: Discovery)
candidate_urls[_id, url, original_researcher_doc_id, status="pending_extraction"]
    ↓ (Process 02: Extraction)
extracted_personnel[name, role, email, research_fields, source_candidate_id]
```

### Minimum Data Requirements

**Process 01 (Discovery):**
- **Required**: [`name`](src/pipelines/researcher_data_extraction/process_01_discovery.py:190) field (validates presence)
- **Optional**: [`affiliation`](src/pipelines/researcher_data_extraction/process_01_discovery.py:184) field (defaults to empty string)
- **Collection**: [`researchers_input`](src/shared/mongo_handler.py:109) (or fallback to `researchers`)

**Process 02 (Extraction):**
- **Required**: [`url`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:56) field (validates presence)
- **Required**: [`status`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:305) must be `pending_extraction`
- **Collection**: [`candidate_urls`](src/shared/mongo_handler.py:304)

### Database Collections Used

**Primary Collections:**
- **Input**: [`researchers_input`](src/shared/mongo_handler.py:109) - Source researcher data
- **Intermediate**: [`candidate_urls`](src/shared/mongo_handler.py:304) - Discovered website URLs
- **Output**: [`extracted_personnel`](src/shared/mongo_handler.py:361) - Extracted personnel data

**Collection Access Functions:**
- [`get_researchers_to_process()`](src/shared/mongo_handler.py:86) - Query researchers for processing
- [`get_candidate_urls_to_extract()`](src/shared/mongo_handler.py:301) - Query candidate URLs for extraction
- [`store_candidate_urls()`](src/shared/mongo_handler.py:261) - Store discovered URLs
- [`store_extracted_personnel_data()`](src/shared/mongo_handler.py:334) - Store extracted personnel

## Organization Linking Integration Analysis

### Current Organization Linking System

The website enrichment process uses a sophisticated organization linking system through the [`OrganizationLinkingService`](src/services/organization_linking.py) that integrates with ROR (Research Organization Registry) for authoritative organization data.

#### 1. Organization Collection Structure

**Organizations Collection Fields:**
- [`name`](src/shared/pydantic_models.py:424) - Primary organization name
- [`canonical_name`](src/shared/pydantic_models.py:425) - AI-suggested canonical name
- [`name_variations`](src/shared/pydantic_models.py:428) - List of known name variations
- [`organization_type`](src/shared/pydantic_models.py:431) - Type: 'university', 'company', 'research_institute', 'government'
- [`ror_id`](src/shared/pydantic_models.py:464) - ROR ID if linked to ROR database
- [`ror_canonical_name`](src/shared/pydantic_models.py:465) - Canonical name from ROR
- [`ror_country`](src/shared/pydantic_models.py:468) - Country from ROR
- [`ror_types`](src/shared/pydantic_models.py:469) - Organization types from ROR
- [`member_count`](src/shared/pydantic_models.py:447) - Number of associated leads
- [`merged_from_ids`](src/shared/pydantic_models.py:483) - IDs of organizations merged into this one

#### 2. Lead-Organization Relationships

**OrganizationLink Model ([`src/shared/pydantic_models.py:101`](src/shared/pydantic_models.py:101)):**
- [`organization_id`](src/shared/pydantic_models.py:104) - ObjectId of the linked organization
- [`role`](src/shared/pydantic_models.py:105) - Person's role at this organization
- [`department`](src/shared/pydantic_models.py:106) - Department or division within organization
- [`affiliation_source`](src/shared/pydantic_models.py:109) - Source where affiliation was found
- [`current`](src/shared/pydantic_models.py:112) - Whether this is a current affiliation
- [`confidence_score`](src/shared/pydantic_models.py:117) - Confidence in organization link (0.0-1.0)

**Lead Model Integration:**
- [`organization_links`](src/shared/pydantic_models.py:406) - List of OrganizationLink objects
- [`last_organization_update`](src/shared/pydantic_models.py:414) - Last time organizations were updated

#### 3. Organization Linking Service Integration

**Website Extraction Process Integration ([`process_02_extraction_and_storage.py:225`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:225)):**

```python
# ROR-Enhanced Organization Processing Integration
organization_service = OrganizationLinkingService()

for person in extraction_result.personnel:
    # Construct full affiliation text from available person data
    affiliation_text = f"Person: {person.name}, Role: {person.role or 'Unknown'}, Research: {', '.join(person.research_fields or [])}, Source: {url_to_extract}"
    
    # Process affiliation with ROR-enhanced organization linking
    org_id = organization_service.process_new_affiliation_with_ror(
        person_id=person_id,
        affiliation_text=affiliation_text,
    )
```

#### 4. Organization Linking Service Methods

**Core Methods:**
- [`extract_organizations_from_affiliations()`](src/services/organization_linking.py:90) - Uses LLM to extract structured organization data from affiliation strings
- [`find_or_create_organization()`](src/services/organization_linking.py:166) - Finds existing organization or creates new one with AI-powered deduplication
- [`link_person_to_organization()`](src/services/organization_linking.py:321) - Creates link between person and organization
- [`process_new_affiliation_with_ror()`](src/services/organization_linking.py:1179) - Full pipeline: extract → find/create → enrich → deduplicate → link

**ROR Integration Methods:**
- [`_get_ror_data_with_cache()`](src/services/organization_linking.py:581) - Retrieves ROR data with caching
- [`enrich_organization_with_ror()`](src/services/organization_linking.py:984) - Enriches organization with ROR data
- [`deduplicate_organizations_with_ror()`](src/services/organization_linking.py:1056) - ROR-based deduplication

#### 5. Data Flow for Website Enrichment with Organization Linking

**Complete Data Flow:**
```
Website Extraction Personnel
    ↓
Affiliation Text Construction (role + research fields + source URL)
    ↓
OrganizationLinkingService.process_new_affiliation_with_ror()
    ↓
AI Organization Extraction → ROR Lookup → Organization Creation/Matching → Person Linking
    ↓
Organizations Collection (with ROR enrichment) + Lead Organization Links
```

**Detailed Process Steps:**
1. **Affiliation Text Construction**: Combines person data (name, role, research fields) with source URL
2. **AI Organization Extraction**: Uses LLM to extract organization details from affiliation text
3. **Organization Matching**: AI-powered matching against existing organizations in database
4. **ROR Enrichment**: Automatic lookup and enrichment with ROR canonical data
5. **Deduplication**: Merge organizations with same ROR ID
6. **Person Linking**: Create OrganizationLink relationship in lead document

#### 6. Integration Points with Website Scraping

**Current Integration ([`process_02_extraction_and_storage.py:225`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:225)):**
- ✅ **Automatic Organization Processing**: Every extracted person gets organization processing
- ✅ **ROR Integration**: Automatic ROR lookup and enrichment
- ✅ **Deduplication**: Automatic organization merging based on ROR ID
- ✅ **Statistics Tracking**: Detailed metrics on organization processing results
- ✅ **Error Handling**: Continues processing even if organization linking fails

**Organization Processing Statistics:**
- [`processed`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:230) - Number of people processed
- [`organizations_linked`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:231) - Number of successful organization links
- [`ror_enriched`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:232) - Number of organizations enriched with ROR data
- [`errors`](src/pipelines/researcher_data_extraction/process_02_extraction_and_storage.py:233) - Number of errors encountered

#### 7. Database Access Functions

**MongoDB Handler Functions:**
- [`get_organizations_by_filter()`](src/shared/mongo_handler.py:465) - Query organizations collection
- [`store_organization()`](src/shared/mongo_handler.py:497) - Store new organization
- [`add_organization_link_to_lead()`](src/shared/mongo_handler.py:1088) - Add organization link to lead
- [`find_leads_by_organization()`](src/shared/mongo_handler.py:1110) - Find leads by organization
- [`find_organization_by_name_variations()`](src/shared/mongo_handler.py:1137) - Find organization by name variations

### Current Status: Fully Integrated and Operational

The organization linking system is:
1. ✅ **Fully Integrated** - Automatically processes every extracted person
2. ✅ **ROR Enhanced** - Uses authoritative ROR data for organization matching
3. ✅ **AI Powered** - Intelligent organization extraction and matching
4. ✅ **Deduplication Ready** - Automatic organization merging and deduplication
5. ✅ **Production Ready** - Comprehensive error handling and logging
6. ✅ **Performance Optimized** - Caching and batch processing capabilities

**Result**: The website enrichment process does NOT use direct organization fields but instead:
- Creates organization records in the centralized [`organizations`](src/shared/mongo_handler.py:71) collection
- Uses organization IDs to reference organizations
- Retrieves organization details from the organization collection via organization_links
- Maintains normalized data with ROR integration and deduplication

## Known Issues
- **Minimal Script Documentation** - [RESOLVED] The current `README.md` lacks detailed information about the scripts, making it difficult for users to understand their purpose and usage. - [Impact: High] - [Resolution: Complete comprehensive documentation has been added to the README.md file.]
