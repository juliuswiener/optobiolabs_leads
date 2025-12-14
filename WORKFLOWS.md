# OptoLeads Workflows - Source-Verified Documentation

**Last Verified**: December 11, 2025
**Last Schema Update**: December 11, 2025 (Phase 3 & 4 completed)
**Last Feature Addition**: December 11, 2025 (Researcher Relationship Graph System)
**Verification Method**: Direct source code analysis of all workflow implementations

---

## Schema Alignment Updates (December 2025)

### ✅ Completed Changes

**Field Renames** (completed across all 17 files):
- `contributed_articles` → **`publications`** (Pydantic model field name)
- `pipeline_status` → **`status`** (Clearer naming)
- `last_updated` → **`updated_at`** (Consistent with created_at naming)

**New Derived Fields** (auto-calculated):
- **Publication Metrics**: `publication_count`, `first_author_count`, `last_author_count`, `last_publication_date`, `is_active`
- **Seniority Classification**: `seniority` (enum: decision_maker/senior_influencer/junior_influencer/unknown), `is_pi`, `seniority_signals`
- **Data Quality**: `data_quality_score` (0-100, sales-weighted)
- **Source Tracking**: `email_source`, `phone_source` (provenance: paper_metadata/extraction/etc.)

**Field Promotion** (from extracted_profile):
- `job_title` ← extracted_profile.role
- `department` ← extracted_profile.department
- `lab_name` ← extracted_profile.research_group
- `research_areas` ← extracted_profile.research_fields
- `social.{twitter,github,researchgate}` ← extracted_profile.social_media

**Implementation**:
- Calculation logic: `src/utils/lead_calculations.py`
- Database operations: `src/operations/database.py` (update_lead_with_extraction, update_lead_with_publications)
- Comprehensive tests: `test_lead_calculations.py` (all passing ✅)

---

## Critical System Architecture Issues

### ⚠️ DUAL COLLECTION PROBLEM

**Two separate collections store author/lead data:**

| Collection | Documents | Source | Used By |
|------------|-----------|--------|---------|
| `scientific_authors` | 40,539 | Paper scrapers write here | **LEGACY - Not used by workflows** |
| `leads` | 31,429 | Discovery/extraction/enrichment | **Current pipeline** |

**Impact**: The paper fetching workflow creates 40,539 authors in `scientific_authors`, but only 31,429 exist in `leads` collection. There is a ~9,000 document gap! The config says `"authors": "leads"` but scrapers may write to `scientific_authors`.

**Required Action**: Investigate the migration/sync process between these collections.

---

## Database Collections

From actual database inspection:

```
_migrations           3 documents       Migration tracking
api_data             28 documents       API call logs
articles          3,282 documents       New article storage
candidate_lab_urls    0 documents       Empty (uses candidate_urls instead)
candidate_urls      228 documents       Discovery candidates
domain_blocklist    730 documents       Blocked domains for discovery
events            1,181 documents       Event logs (old system)
leads            31,429 documents       ✅ PRIMARY COLLECTION
llm_usage           291 documents       LLM cost tracking
organizations       887 documents       ROR organization data
personnel           734 documents       Extracted personnel (separate from leads)
processed_urls   12,936 documents       Discovery audit trail
relationships         ? documents       ✅ NEW: Researcher relationship graph
scientific_articles 9,578 documents     Old article storage
scientific_authors 40,539 documents     ⚠️ ORPHANED COLLECTION
search_usage     14,816 documents       Search API cost tracking
```

---

## Complete Workflow Pipeline

---

## FETCH Workflow - Visual Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         UNIFIED FETCH WORKFLOW                              │
│     (Replaces old SearXNG/ArXiv/PubMed/EuropePMC approaches)               │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│ 1. SEARCH via Semantic Scholar API                                          │
│    ├─ Direct relevance search with comprehensive fields                   │
│    ├─ Input: query, max_results (up to 1000)                              │
│    ├─ Fields requested (all in one call):                                 │
│    │  ├─ paperId, corpusId, externalIds (DOI, PMID, ArXiv)               │
│    │  ├─ title, abstract, url                                             │
│    │  ├─ authors (authorId, name)                                         │
│    │  ├─ venue, year, publicationDate, publicationTypes                  │
│    │  ├─ citationCount, influentialCitationCount, referenceCount         │
│    │  ├─ isOpenAccess, openAccessPdf                                     │
│    │  └─ fieldsOfStudy, s2FieldsOfStudy, journal                         │
│    ├─ Rate limiting: 1 req/s (no key) or 100 req/s (with API key)        │
│    ├─ Batching: 100 results per request, auto-batches if max > 100       │
│    ├─ Optional filters: year range, open access only, fields of study    │
│    └─ Output: s2_papers[] with complete metadata (no enrichment needed)   │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ 2. DEDUPLICATION                                                            │
│    ├─ Check: Does paperId exist in articles collection?                   │
│    ├─ Filter out: Papers already in database                              │
│    └─ Output: new_papers[] (papers to process)                            │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
        ┌───────────────────────────────────────────────────┐
        │   FOR EACH NEW PAPER (parallel processing)        │
        └───────────────────────────────────────────────────┘
                                    │
        ┌───────────────────────────┴───────────────────────────┐
        │                                                       │
        ▼                                                       ▼
┌──────────────────────┐                            ┌──────────────────────┐
│ 3a. PubMed Enrich   │                            │ 3b. OpenAlex Enrich │
│  (if PMID exists)    │                            │  (if DOI exists)    │
├──────────────────────┤                            ├──────────────────────┤
│ ├─ Affiliations      │                            │ ├─ ROR IDs          │
│ ├─ Emails            │                            │ ├─ Funding info     │
│ ├─ Phone numbers     │                            │ ├─ Topics/fields    │
│ └─ Store in          │                            │ └─ Store in         │
│    paper["pubmed"]   │                            │    paper["openalex"]│
└──────────────────────┘                            └──────────────────────┘
        │                                                       │
        └───────────────────────────┬───────────────────────────┘
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ 4. PDF DOWNLOAD (2-tier source fallback)                                   │
│                                                                             │
│    ┌────────────────────────────────────────────────┐                     │
│    │ STEP 1: Try Open Access URL (if available)     │                     │
│    │  ├─ Check OpenAlex oa_url                      │                     │
│    │  ├─ Check Semantic Scholar openAccessPdf       │                     │
│    │  ├─ Direct HTTP download                       │                     │
│    │  ├─ Verify PDF magic bytes (%PDF)              │                     │
│    │  └─ Success? → Done                            │                     │
│    └────────────────────────────────────────────────┘                     │
│                      │ FAILED                                              │
│                      ▼                                                     │
│    ┌────────────────────────────────────────────────┐                     │
│    │ STEP 2: Fallback to LibGen                     │                     │
│    │  ├─ Search LibGen by title                     │                     │
│    │  ├─ Get direct download link                   │                     │
│    │  ├─ Download via HTTP                          │                     │
│    │  └─ Retry up to 3 times                        │                     │
│    └────────────────────────────────────────────────┘                     │
│                      │                                                     │
│                      ▼                                                     │
│    ┌──────────────────────────────────────────────────────┐              │
│    │   Success: paper["pdf_filepath"] = path              │              │
│    │   Failure: paper["pdf_download_failed"] = true       │              │
│    └──────────────────────────────────────────────────────┘              │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                      ┌─────────────┴─────────────┐
                      │   PDF Downloaded?         │
                      └─────────────┬─────────────┘
                                    │ YES
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ 5. EMAIL EXTRACTION & KEYWORD ANALYSIS from PDF                            │
│                                                                             │
│    A. Extract text from PDF (pdfplumber → PyPDF2 → pypdf fallback)        │
│                                                                             │
│    B. Extract emails from text                                             │
│       ├─ Match emails to authors using:                                   │
│       │  ├─ Name proximity in text                                        │
│       │  ├─ First/last author heuristics                                  │
│       │  └─ Corresponding author markers                                  │
│       └─ Confidence scoring: high (>0.8), medium (0.5-0.8), low (<0.5)   │
│                                                                             │
│    C. Search for optogenetics keywords (enabled by default)                │
│       ├─ TOOLS: ChR2, Channelrhodopsin, Halorhodopsin, Arch, etc.        │
│       ├─ METHODS: Optogenetic, photostimulation, laser, LED, wavelengths │
│       ├─ CONTEXT: Neuron, brain, circuit, synaptic                       │
│       ├─ EXCLUSIONS: DREADD, chemogenetic, photobiomodulation            │
│       └─ Logic: (TOOLS AND METHODS AND CONTEXT) NOT EXCLUSIONS           │
│                                                                             │
│    D. Output:                                                               │
│       ├─ paper["email_extraction"]:                                       │
│       │  ├─ matched_emails[] (high confidence)                            │
│       │  ├─ uncertain_matches[] (needs review)                            │
│       │  └─ unmatched_emails[] (couldn't assign)                          │
│       └─ paper["classifications"]:                                        │
│          └─ optogenetics_keywords{} (boolean result + matched terms)     │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ 6. AUTHOR ENRICHMENT (if enrich_authors=True)                              │
│                                                                             │
│    FOR EACH AUTHOR in paper:                                               │
│    ├─ Already enriched? Use cached data (deduplicated by authorId)        │
│    └─ New author? Enrich from all sources:                                 │
│                                                                             │
│       ┌─────────────────────────────────────────┐                         │
│       │ 6a. Semantic Scholar Enrichment         │                         │
│       ├─────────────────────────────────────────┤                         │
│       │ ├─ h-index, citation count, paper count │                         │
│       │ ├─ Homepage, affiliations               │                         │
│       │ ├─ External IDs (ORCID, DBLP)           │                         │
│       │ └─ Store in author["semantic_scholar"]  │                         │
│       └─────────────────────────────────────────┘                         │
│                         │                                                  │
│                         ▼                                                  │
│       ┌─────────────────────────────────────────┐                         │
│       │ 6b. OpenAlex Enrichment                 │                         │
│       │    (Positional matching - 95% similarity)│                        │
│       ├─────────────────────────────────────────┤                         │
│       │ ├─ Match by author position in paper    │                         │
│       │ ├─ Verify name similarity >= 0.95       │                         │
│       │ ├─ Fetch full author profile by ID      │                         │
│       │ ├─ Research topics, i10-index           │                         │
│       │ ├─ Institution (ROR ID, country)        │                         │
│       │ └─ Store in author["openalex"]          │                         │
│       └─────────────────────────────────────────┘                         │
│                         │                                                  │
│                         ▼                                                  │
│       ┌─────────────────────────────────────────┐                         │
│       │ 6c. PubMed Enrichment                   │                         │
│       │    (Positional matching - 95% similarity)│                        │
│       ├─────────────────────────────────────────┤                         │
│       │ ├─ Match by author position in paper    │                         │
│       │ ├─ Verify name similarity >= 0.95       │                         │
│       │ ├─ Extract emails, phone numbers        │                         │
│       │ ├─ Affiliations (text)                  │                         │
│       │ └─ Store in author["pubmed"]            │                         │
│       └─────────────────────────────────────────┘                         │
│                         │                                                  │
│                         ▼                                                  │
│       ┌─────────────────────────────────────────┐                         │
│       │ 6d. ORCID Enrichment                    │                         │
│       │    (Only if ORCID ID found)             │                         │
│       ├─────────────────────────────────────────┤                         │
│       │ ├─ Check all sources for ORCID ID       │                         │
│       │ ├─ Fetch full ORCID profile             │                         │
│       │ ├─ Works count, employments, education  │                         │
│       │ └─ Store in author["orcid_data"]        │                         │
│       └─────────────────────────────────────────┘                         │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ 7. RELATIONSHIP GRAPH BUILDING (if build_relationships=True)               │
│    ├─ Co-author relationships:                                            │
│    │  ├─ For each paper, create edges between all authors                 │
│    │  ├─ Strength: 0.4 (1 paper) → 1.0 (5+ papers)                       │
│    │  └─ Store in relationships collection                                │
│    │                                                                        │
│    └─ Institutional relationships:                                         │
│       ├─ same_institution (strength: 0.2)                                 │
│       ├─ same_department (strength: 0.5)                                  │
│       └─ Store with evidence (paper ID, affiliation data)                 │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ 8. CANONICALIZATION (if canonicalize=True)                                 │
│    ├─ Merge data from all sources into unified schema                     │
│    ├─ Detect conflicts (e.g., differing titles, author counts)            │
│    ├─ Create canonical_id for each paper                                  │
│    ├─ Keep source_data{} with original namespaces                         │
│    └─ Flag papers with conflicts for review                               │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ 9. STORE to MongoDB (if store_to_db=True)                                  │
│                                                                             │
│     ┌─────────────────────────────────┐   ┌──────────────────────────┐   │
│     │ articles collection             │   │ researchers collection   │   │
│     ├─────────────────────────────────┤   ├──────────────────────────┤   │
│     │ ├─ Upsert by canonical_id       │   │ ├─ Upsert by authorId    │   │
│     │ │  or paperId or searxng_url    │   │ ├─ Flatten S2/OA/PM data │   │
│     │ ├─ Store multi-source data:     │   │ │  to top level           │   │
│     │ │  ├─ semantic_scholar{}        │   │ ├─ Build affiliations[]  │   │
│     │ │  ├─ pubmed{}                  │   │ ├─ Normalize name with   │   │
│     │ │  ├─ openalex{}                │   │ │  NamSor                 │   │
│     │ │  └─ pdf_filepath              │   │ └─ Store person{} obj    │   │
│     │ ├─ Link to researchers          │   └──────────────────────────┘   │
│     │ ├─ Store email_extraction{}     │                                   │
│     │ └─ Store classifications{}      │                                   │
│     └─────────────────────────────────┘                                   │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ RETURN RESULTS                                                              │
│ ├─ papers_found                                                            │
│ ├─ papers_enriched_s2, papers_enriched_pubmed, papers_enriched_openalex   │
│ ├─ papers_downloaded, emails_extracted, emails_matched, email_conflicts   │
│ ├─ authors_enriched, relationships_created                                 │
│ ├─ papers_canonicalized, conflicts_detected                                │
│ ├─ papers_stored, authors_stored                                           │
│ └─ papers[] (enriched/canonical paper objects)                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

### Key Features & Fallback Mechanisms

**PDF Download 2-Tier Strategy**:
```
STEP 1: Open Access URL (if available in metadata)
  ├─ OpenAlex: paper["openalex"]["open_access"]["oa_url"]
  ├─ Semantic Scholar: paper["semantic_scholar"]["openAccessPdf"]["url"]
  ├─ Direct HTTP download with PDF validation
  └─ Success? → Done

STEP 2: LibGen Fallback (if open access fails)
  ├─ Search LibGen by title
  ├─ Resolve direct download link
  ├─ Download via HTTP (retry up to 3x)
  └─ Success: Store pdf_filepath | Failure: Store pdf_download_failed
```

**Author Enrichment Strategy**:
```
1. Semantic Scholar: Fetch by authorId (from paper metadata)
2. OpenAlex: Positional matching with 95% name similarity
3. PubMed: Positional matching with 95% name similarity
4. ORCID: Fetch if ORCID ID found in any source
```

**Deduplication Points**:
- Papers: Check `articles.paperId` before enrichment
- Authors: Cache by `authorId` during single run
- Relationships: Upsert with unique constraint on (lead_id_a, lead_id_b, type)

**Data Storage Namespaces**:
```json
{
  "paper": {
    "semantic_scholar": { /* S2 raw data */ },
    "pubmed": { /* PubMed raw data */ },
    "openalex": { /* OpenAlex raw data */ },
    "pdf_filepath": "/path/to/paper.pdf",
    "email_extraction": {
      "matched_emails": [...],
      "uncertain_matches": [...],
      "unmatched_emails": [...]
    },
    "classifications": {
      "optogenetics_keywords": {
        "is_optogenetics_related": true,
        "tools_found": ["ChR2", "channelrhodopsin"],
        "methods_found": ["optogenetic", "photostimulation"],
        "context_found": ["neuron", "brain"],
        "exclusions_found": [],
        "match_summary": "Optogenetics paper: Found 2 tool(s), 2 method(s), 2 context keyword(s)"
      }
    },
    "authors": [
      {
        "semantic_scholar": { /* enriched */ },
        "openalex": { /* enriched */ },
        "pubmed": { /* enriched */ },
        "orcid_data": { /* enriched */ },
        "email": "researcher@uni.edu",
        "email_confidence": 0.95
      }
    ]
  }
}
```

---

### Stage 0: Paper Collection (FETCH Workflow)

**Command**: `uv run optoleads fetch papers --query "your query" --max-results 50`
**Aliases**: `just fetch-all`, `just fetch-arxiv`, `just fetch-pubmed`, `just fetch-europepmc` (deprecated, all use unified workflow)

**Implementation**: Unified multi-source fetching workflow
- **Workflow**: `src/workflows/fetch_papers_flow.py:fetch_papers_flow()`
- **Operation**: `src/operations/academic_scraping.py:fetch_academic_papers()`
- **CLI**: `src/app/commands/fetch/papers.py`

**Data Flow**: See visual diagram above for complete 10-step process

**Collections Modified**:
- `articles` - Stores enriched paper documents (canonical format)
- `researchers` - Creates/updates researcher documents (enriched from all sources)
- `relationships` - Stores co-author and institutional relationships

**Key Features**:
1. **Unified Search**: Single query searches OpenAlex, PubMed, ArXiv via SearXNG
2. **Multi-Source Enrichment**: Papers enriched with Semantic Scholar, PubMed, OpenAlex, ORCID
3. **PDF Download**: 3-tier fallback (DOI → PMID → title)
4. **Email Extraction**: Automatic extraction and author matching from PDFs
5. **Relationship Graph**: Builds co-author and institutional connections
6. **Canonicalization**: Merges multi-source data into unified schema
7. **Deduplication**: Skips papers already in database

**Fields Created** (in `researchers` collection):

```python
{
    "_id": ObjectId,
    "name": "Author Name",  # From paper metadata
    "affiliation": "University Name",  # From paper metadata (93.2% populated)
    "publications": [  # RENAMED from contributed_articles - 93.8% populated
        {
            "article_mongo_id": "arxiv_2509.03096v1",
            "arxiv_id": "2509.03096v1",
            "pubmed_id": None,
            "title": "Paper Title",
            "type": "arxiv|pubmed|europepmc",
            "publication_date": "2025-09-03",
            # NEW: Author position tracking (when available)
            "author_position": "first|middle|last",  # For seniority derivation
        }
    ],
    "created_at": datetime,
    "clean": {  # Name normalization - 61.2% populated
        "name": {
            "original": "Last, First",
            "canonical": "First Last",
            "first": "First",
            "middle": [],
            "last": "Last",
            "initials": "L",
            "variants": ["First Last", "F. Last"]
        },
        "affiliation": {
            "original": "University",
            "normalized": "university",
            "institution_hint": "university"
        }
    },
    "fit_score": 78.33,  # Initial score from author position
    "fit_score_reasoning": "first/last author detected",

    # NEW: Derived fields (auto-calculated via update_lead_with_publications())
    "publication_count": 15,  # Total publications
    "first_author_count": 5,  # First author papers
    "last_author_count": 3,  # Last author papers (indicator of seniority)
    "last_publication_date": date(2024, 12, 1),  # Most recent publication
    "is_active": True,  # Published within last 3 years
    "seniority": "decision_maker|senior_influencer|junior_influencer|unknown",
    "seniority_signals": ["last_author on 3 papers"],  # Reasoning
    "is_pi": True,  # Derived from seniority
    "data_quality_score": 65,  # 0-100, sales-weighted completeness
}
```

**Source Code References**:
- `src/scrapers/arxiv_scraper.py:374-449` - Author processing
- `src/scrapers/pubmed_scraper.py:~400-500` - Author processing
- `src/scrapers/scraper_base.py:107-135` - Database collections setup

**Coverage**: 100% of leads have these fields

---

### Stage 1: Lab Website Discovery

**Command**: `just cli discover find-labs --limit 100 --workers 5 --provider searxng`

**Implementation**:
- **Command**: `src/app/commands/discover_commands.py:find_labs_command()`
- **Scraper**: `src/scrapers/google_researcher_scraper.py:GoogleResearcherScraper`
  - `find_researchers()` method (line 374)
  - Uses `src/shared/mongo_handler.py` to update leads
- **Search**: `src/tasks/search.py` - Handles SearXNG/Google/Tavily
- **LLM Validation**: Uses configured LLM to validate candidate URLs

**Process**:
1. Queries `leads` collection for unprocessed leads:
   ```python
   query = {
       "$and": [
           {"lab_url": {"$exists": False}},
           {
               "$or": [
                   {"status": {"$nin": processed_statuses}},  # RENAMED from pipeline_status
                   {"status": {"$exists": False}}
               ]
           }
       ]
   }
   ```
2. Sets `status = "discovery_in_progress"` to claim lead
3. Generates search queries from name variants (`search.seeds`)
4. Searches using configured provider (searxng/google/tavily)
5. LLM validates candidates and scores them
6. Updates lead with best match or failure status

**Fields Updated** (via `src/shared/mongo_handler.py:update_lead_with_lab_url()` and related):

```python
{
    "status": "discovery_lab_url_found",  # RENAMED from pipeline_status - 44.6% of leads
    # Possible values:
    # - "discovery_in_progress"
    # - "discovery_lab_url_found"
    # - "discovery_no_lab_url_confirmed"
    # - "discovery_no_search_results"
    # - "discovery_error"

    "search": {  # 31.8% populated
        "seeds": [
            {
                "q": '"First Last" professor OR "research group" OR lab',
                "name_variant": "First Last",
                "org_hint": "university"
            }
        ]
    },

    "candidate_urls": ["https://lab.edu/"],  # 12.4% populated
    "candidates_last_searched_at": datetime,  # ~12% populated

    "discovery_provider": "google|searxng|tavily",  # ~12% populated

    # If URL found:
    "lab_url": "https://lab.edu/people",  # 7.4% populated - MAIN BOTTLENECK
    "lab_url_title": "Lab People Page",  # ~7% populated
    "lab_url_snippet": "Research group led by...",  # ~7% populated

    "discovery": {  # Nested discovery details
        "score": 85,
        "matched_criteria": ["name_match", "affiliation_match"],
        "website_type": "university"
    },

    "updated_at": datetime  # RENAMED from last_updated - 48.1% populated
}
```

**Source Code References**:
- `src/scrapers/google_researcher_scraper.py:374-473` - Main discovery loop
- `src/scrapers/google_researcher_scraper.py:1025-1033` - URL persistence
- `src/shared/mongo_handler.py:332-398` - Database update functions

**Coverage**: Only 7.4% of leads have `lab_url` - **MAJOR BOTTLENECK**

---

## Researcher Relationship Graph System

**Last Updated**: December 11, 2025

The relationship graph tracks connections between researchers to enable warm introductions, lab-level outreach, network mapping, and deduplication signals.

### Data Model

**Edge Collection Approach**: Separate `relationships` collection for graph edges.

```python
{
    "_id": ObjectId,
    "lead_id_a": ObjectId,  # Smaller ObjectId (consistent ordering)
    "lead_id_b": ObjectId,  # Larger ObjectId
    "relationship_type": str,  # co_author, same_lab, same_department, etc.
    "strength": float,  # 0.0 - 1.0 (auto-calculated)
    "evidence": [
        {
            "source": str,  # paper, lab_url, extraction, affiliation
            "source_id": str,  # article_id, lab_url, etc.
            "details": str,  # Human-readable description
            "detected_at": datetime
        }
    ],
    "created_at": datetime,
    "updated_at": datetime
}
```

### Relationship Types

| Type | Strength | Detection Stage | Description |
|------|----------|----------------|-------------|
| `co_author` | 0.4-1.0 | Stage 0 (Paper Fetch) | Published together |
| `same_lab` | 0.9 | Stage 1 (Discovery) | Share lab website |
| `same_department` | 0.5 | Stage 2+ (Future) | Same dept at same institution |
| `same_institution` | 0.2 | Stage 2+ (Future) | Same university |
| `advisor_advisee` | 1.0 | Stage 2+ (Future) | Supervision relationship |

### Automatic Detection Points

**Stage 0: Paper Fetching** (co_author relationships)
- When: Each paper is fetched and stored
- What: Creates `co_author` edges between all authors on the same paper
- Strength: Based on number of co-authored papers (1 paper=0.4, 2=0.6, 3=0.8, 5+=1.0)
- Files Modified:
  - `src/scrapers/arxiv_scraper.py` - ArXiv papers
  - `src/scrapers/pubmed_scraper.py` - PubMed papers
  - `src/scrapers/europe_pmc_scraper.py` - Europe PMC papers
- Returns: `relationships_created` count in scraper results

**Stage 1: Lab Discovery** (same_lab relationships)
- When: A lab URL is assigned to a lead
- What: Creates `same_lab` edges between all leads sharing the same lab URL
- Strength: 0.9 (high - same lab is strong signal)
- Files Modified:
  - `src/shared/mongo_handler.py:update_lead_with_lab_url()` - Automatic detection
- Logic: Finds all other leads with same `lab_url`, creates relationships

### Implementation Files

**Core Infrastructure**:
- `src/models/relationship.py` - Pydantic models (Relationship, RelationshipEvidence)
- `src/infrastructure/database/repositories/relationship_repository.py` - Database operations
- `src/shared/relationship_handler.py` - Business logic
  - `upsert_relationship()` - Create/update relationships with evidence deduplication
  - `calculate_strength()` - Dynamic strength scoring
  - `get_lead_relationships()` - Query relationships for a lead
  - `get_coauthors()` / `get_lab_members()` - Specialized queries
  - `find_research_clusters()` - Graph algorithm (BFS) for connected groups
  - `calculate_network_influence()` - Network scoring
  - `create_coauthor_relationships()` - Batch creation for papers
  - `find_same_lab_relationships()` - Same-lab detection

**Database Indexes** (11 total in `src/db/indexes.py`):
- `lead_id_a_1` / `lead_id_b_1` - Find relationships for a lead
- `relationship_type_1` - Filter by type
- `strength_-1` - Find strong relationships
- `lead_id_a_1_relationship_type_1` / `lead_id_b_1_relationship_type_1` - Combined queries
- `lead_id_a_1_lead_id_b_1_relationship_type_1` - Unique constraint
- `evidence.source_1` / `evidence.source_id_1` - Evidence lookups
- `created_at_-1` / `updated_at_-1` - Timestamp sorting

### CLI Commands

All commands under `optoleads leads`:

```bash
# View all relationships for a lead
optoleads leads view-relationships <lead_id> [--type co_author|same_lab]

# View co-authors only
optoleads leads view-coauthors <lead_id>

# View lab members only
optoleads leads view-lab-members <lead_id>

# Find research clusters (connected groups)
optoleads leads view-clusters [--min-size 3] [--min-strength 0.7]

# Database statistics
optoleads leads relationship-stats
```

**Command Implementation**: `src/app/commands/leads/view_relationships.py`

### Sales Use Cases

1. **Warm Introductions**: "I spoke with Dr. X from your lab..."
   - Use `view-lab-members` to find colleagues
   - Use `view-coauthors` to find collaborators

2. **Lab-Level Outreach**: Contact PI first, then lab members
   - Use `view-lab-members` to identify hierarchy
   - Order by seniority (if `is_pi` or `seniority` fields populated)

3. **Network Mapping**: Identify research clusters
   - Use `view-clusters` to find interconnected groups
   - Target influential nodes first

4. **Network Influence Scoring**: Prioritize well-connected researchers
   - Automatic scoring via `calculate_network_influence()`
   - Based on relationship count, strength, and connected lead seniority

### Future Enhancements

**Not Yet Implemented**:
1. **Extraction-based relationships** (Stage 2)
   - Detect `advisor_advisee` from lab page structure
   - Identify additional `same_lab` relationships from personnel lists
   - Requires: Enhanced extraction prompt

2. **Institutional relationships** (Stage 2+)
   - `same_department` / `same_institution` from affiliation data
   - Batch job to detect (can create many edges)

3. **Relationship strength decay**
   - Time-based decay for old co-authorships
   - Boost for recent collaborations

---

### Stage 2: Profile Extraction

**Command**: `just cli extract personnel personnel --limit 50 --workers 8`

**Implementation**:
- **Command**: `src/app/commands/extract/personnel.py`
- **Flows**: `src/flows/extraction_flow.py`
  - `batch_extract_personnel_flow()` - Batch processing
  - `extract_and_save_to_lead_flow()` - Single lead with DB update
  - `extract_personnel_flow()` - Single URL without DB update
- **Tasks**: `src/tasks/extraction.py`
  - `fetch_html()` - Fetches webpage
  - `extract_text_from_html()` - Converts to markdown
  - `extract_personnel_with_llm()` - LLM extracts structured data
  - `extract_contact_info()` - Regex extracts emails/phones
- **Database**: `src/tasks/database.py:update_lead_with_extraction()`

**Process**:
1. Queries leads with `lab_url` but no extraction
2. Fetches HTML from lab URL
3. Converts HTML to markdown
4. LLM extracts structured personnel data
5. Updates lead with extracted information
6. **NEW**: Promotes fields from `extracted_profile` to top-level
7. **NEW**: Recalculates seniority and data_quality_score

**Fields Updated**:

```python
{
    "extracted_profile": {  # 10.9% populated - nested structured data
        "name": "Full Name",
        "is_primary_researcher": True,
        "role": "Professor|PhD Student|Postdoc",
        "email": None,  # Often in social_media instead
        "phones": None,
        "institution": "University Name",
        "department": "Department Name",
        "research_group": "Lab Name",
        "address": None,
        "room_number": None,
        "is_retired": False,
        "research_fields": [
            "field1",
            "field2"
        ],
        "social_media": [
            {
                "platform": "GitHub|Twitter|LinkedIn",
                "url": "https://..."
            }
        ]
    },

    # Promoted fields (auto-promoted from extracted_profile if top-level is empty):
    "email": "researcher@university.edu",  # 2.8% populated
    "email_source": "extraction",  # NEW: Track provenance
    "phone": "+1-234-567-8900",  # 0.6% populated
    "phone_source": "extraction",  # NEW: Track provenance
    "address": "Building, Room",  # 0.6% populated
    "job_title": "Associate Professor",  # Promoted from extracted_profile.role
    "department": "Computer Science",  # NEW: Promoted from extracted_profile.department
    "lab_name": "AI Research Lab",  # NEW: Promoted from extracted_profile.research_group
    "research_areas": ["area1", "area2"],  # Promoted from extracted_profile.research_fields
    "social": {  # Promoted from extracted_profile.social_media
        "twitter": "https://twitter.com/...",
        "github": "https://github.com/...",
        "researchgate": "https://researchgate.net/..."
    },

    "extracted_role": "PI",  # 0.0% populated (rarely used)
    "extracted_from_url": "https://lab.edu/people",  # 0.1% populated

    "last_extraction_date": 1757963640.8025212,  # 4.0% populated (unix timestamp)
    "markdown_extraction_result": "...",  # ~4% populated
    "vision_extraction_result": {...},  # ~1% populated (experimental)

    # NEW: Recalculated derived fields after extraction:
    "seniority": "decision_maker|senior_influencer|junior_influencer|unknown",
    "seniority_signals": ["job_title contains 'professor'"],
    "is_pi": True,  # Derived from seniority
    "data_quality_score": 75,  # Recalculated with new contact info
}
```

**Source Code References**:
- `src/workflows/extraction_flow.py:266-335` - extract_and_save_to_lead_flow
- `src/operations/extraction.py` - All extraction operations
- `src/operations/database.py:149-311` - update_lead_with_extraction (WITH field promotion & recalculation)
- `src/utils/lead_calculations.py:172-232` - promote_extracted_profile_fields()
- `src/utils/lead_calculations.py:235-283` - enrich_lead_with_calculations()

**Coverage**: Only 10.9% of leads have `extracted_profile` (limited by 7.4% lab URL coverage)

---

### Stage 3: LinkedIn Enrichment

**Command**: `just find-linkedin '{"social.linkedin":{"$exists":false}}' 200`
Or: `just cli leads find-linkedin --limit 200 --provider searxng`

**Implementation**:
- **Command**: `src/app/commands/leads/find_linkedin.py:find_linkedin_command()`
- **Flows**: `src/flows/enrichment_flow.py`
  - `enrich_missing_linkedin_flow()` - Find leads without LinkedIn
  - `batch_enrich_linkedin_flow()` - Batch process leads
  - `enrich_lead_with_linkedin_flow()` - Single lead
- **Tasks**: `src/tasks/discovery.py:discover_linkedin_profile()`
- **Search**: `src/tasks/search.py:search_linkedin_profile()`

**Process**:
1. Queries leads without `social.linkedin`
2. Builds search queries: `"Name" site:linkedin.com "affiliation"`
3. Searches using SearXNG/Google/Tavily
4. LLM validates candidates (name match, affiliation match, researcher role)
5. Stores best match with confidence score

**Fields Updated** (via `src/shared/mongo_handler.py:persist_linkedin_selection()`):

```python
{
    "social": {
        "linkedin": "https://linkedin.com/in/username"  # 0.4% populated - CRITICAL GAP
    },

    "linkedin_selection": {  # 0.3% populated - search metadata
        "candidates": [
            {
                "url": "https://linkedin.com/in/username",
                "title": "Name - Position | LinkedIn",
                "snippet": "Profile snippet...",
                "is_person_profile": True,
                "is_correct_person": True,
                "name_match": "full|partial|none",
                "affiliation_match": "full|partial|none",
                "is_researcher_role": True,
                "reasoning": "LLM explanation",
                "score_100": 100
            }
        ],
        "best_url": "https://linkedin.com/in/username",
        "search_provider": "searxng|google_cse|tavily",
        "best_score": 100,
        "min_accept_score": 65,
        "evaluated_at": datetime
    }
}
```

**Search Providers**:
- `searxng` - Local SearXNG instance (no API key needed)
- `google_cse` - Google Custom Search API (requires `GOOGLE_API_KEY`, `GOOGLE_CSE_ID`)
- `tavily` - Tavily API (requires `TAVILY_API_KEY`)

**Source Code References**:
- `src/flows/enrichment_flow.py:90-226` - batch_enrich_linkedin_flow
- `src/tasks/discovery.py:76-119` - discover_linkedin_profile task
- `src/shared/mongo_handler.py:461+` - persist_linkedin_selection

**Coverage**: Only 0.4% of leads have LinkedIn - **CRITICAL ISSUE**
**Blockers**: API costs, rate limits, privacy restrictions

---

### Stage 4: NAMSOR Enrichment (Name Demographics)

**Command**: `just cli maintenance enrich-namsor --limit 500`

**Implementation**:
- **Service**: `src/services/namsor/enrich_leads.py`
  - `enrich_leads_with_namsor_async()` - Async batch processing
- **Client**: `src/services/namsor/namsor_client.py:NamSorClient`
  - Calls NamSor API for name analysis
- **API Key**: Requires `NAMSOR_API_KEY` environment variable

**Process**:
1. Finds leads missing `clean.name.first` or `demographics.gender`
2. Normalizes names (flips "Last, First" format)
3. Calls NamSor API batch endpoints:
   - `/nameType` - Classifies as person vs organization
   - `/parseName` - Splits into first/last name
   - `/gender` - Infers gender from name
4. Updates lead with demographics data

**Fields Updated**:

```python
{
    "clean": {
        "name": {
            "first": "First",  # ~65% populated (includes pre-NAMSOR)
            "last": "Last",
            "middle": []
        }
    },

    "demographics": {  # NEW fields from NAMSOR
        "gender": "male|female|unknown",
        "gender_confidence": 0.95,
        "name_type": "real|person|organization",
        "country_origin": "US",
        "region_origin": "Americas"
    }
}
```

**Source Code References**:
- `src/services/namsor/enrich_leads.py:11-150` - Main enrichment function
- `src/services/namsor/namsor_client.py` - API client

**Coverage**: Limited deployment, primarily for name normalization

---

### Stage 5: Lead Scoring

**Command**: `just cli leads rescore-fit --limit 500`

**Implementation**:
- **Flows**: `src/flows/scoring_flow.py`
  - `score_unscored_leads_flow()` - Find and score unscored leads
  - `batch_score_leads_flow()` - Batch process leads
  - `score_lead_flow()` - Single lead scoring
  - `rescore_all_leads_flow()` - Rescore all leads (updates scores)
- **Tasks**: `src/flows/scoring_flow.py`
  - `calculate_fit_task()` - LLM-based fit evaluation
  - `calculate_completeness_task()` - Rule-based completeness
- **LLM Service**: `src/shared/llm_service.py:LLMService`

**Process**:

**Fit Score** (0-100):
1. LLM evaluates lead based on:
   - Research interests match to optogenetics
   - Recent publications in relevant fields
   - Institution prestige
   - Potential for collaboration
2. Returns score + reasoning + key factors
3. Falls back to keyword matching if LLM fails

**Completeness Score** (0-100):
```python
weights = {
    "name": 10.0,
    "email": 20.0,
    "affiliation": 15.0,
    "social.linkedin": 10.0,
    "social.twitter": 5.0,
    "social.github": 5.0,
    "publications": 20.0,
    "research_interests": 10.0,
    "lab_website": 5.0,
}
```

**Fields Updated**:

```python
{
    "fit_score": 78.5,  # 100% populated (all leads scored)
    "fit_score_details": {  # NEW from Prefect flows
        "reasoning": "LLM explanation",
        "key_factors": ["factor1", "factor2"],
        "target_topic": "optogenetics"
    },
    "fit_score_reasoning": "first/last author detected",  # ~90% populated (old field)

    "completeness_score": 65.0  # 0.0% populated - NOT DEPLOYED YET
}
```

**Source Code References**:
- `src/flows/scoring_flow.py:191-274` - score_lead_flow
- `src/flows/scoring_flow.py:90-188` - calculate_fit_task
- `src/flows/scoring_flow.py:38-87` - calculate_completeness_task

**Coverage**:
- Fit score: 100% (all leads)
- Completeness score: 0% (feature exists but not deployed)

---

## Field Population Summary

| Stage | Fields Populated | Coverage | Bottleneck |
|-------|------------------|----------|------------|
| **0. Paper Collection** | name, affiliation, contributed_articles, fit_score, clean | 100% | ✅ None |
| **1. Lab Discovery** | pipeline_status, search, candidate_urls, lab_url, discovery_provider | 7.4% (lab_url) | ⚠️ Low discovery success |
| **2. Profile Extraction** | extracted_profile, email, phone, job_title | 10.9% | ⚠️ Limited by Stage 1 |
| **3. LinkedIn** | social.linkedin, linkedin_selection | 0.4% | 🔴 Critical - needs scaling |
| **4. NAMSOR** | demographics.gender, clean.name.first/last | Limited | ⚠️ Optional feature |
| **5. Scoring** | fit_score (100%), completeness_score (0%) | Mixed | ⚠️ Completeness not deployed |

---

## Critical Issues & Recommendations

### 1. **Dual Collection Problem** 🔴
- **Issue**: `scientific_authors` (40,539) vs `leads` (31,429)
- **Action**: Audit and migrate ~9,000 missing documents

### 2. **Discovery Bottleneck** ⚠️
- **Issue**: Only 7.4% of leads have lab URLs
- **Impact**: Blocks all downstream workflows
- **Actions**:
  - Improve search query generation
  - Add more search providers
  - Better LLM validation prompts
  - Retry failed discoveries with different strategies

### 3. **LinkedIn Enrichment Critical Gap** 🔴
- **Issue**: Only 0.4% of leads have LinkedIn profiles
- **Impact**: Missing key professional information
- **Actions**:
  - Increase batch processing budget
  - Optimize search queries
  - Use cheaper search providers (SearXNG)
  - Consider alternative profile sources

### 4. **Completeness Score Not Deployed** ⚠️
- **Issue**: Feature implemented but score always 0%
- **Action**: Enable completeness scoring in production pipeline

### 5. **Schema Inconsistency** ⚠️
- **Issue**: 58 fields in database vs ~25 in Pydantic models
- **Impact**: Code doesn't match reality
- **Actions**:
  - Update Pydantic models to match actual fields
  - Remove deprecated fields
  - Migrate legacy field names

---

## Deprecated Fields

These fields exist in the database but are no longer used:

| Field | Replacement | Usage |
|-------|-------------|-------|
| `firstname`, `lastname`, `initials` | `clean.name` | <1% |
| `linkedin_profile` | `social.linkedin` | <1% |
| `phone_number` | `phone` | <1% |
| `primary_email` | `email` | <1% |
| `website` | `lab_url` | <1% |
| `discovery` (old format) | Structured discovery fields | <1% |
| `source_of_discovery` | `discovery_provider` | <1% |

---

## Testing Workflows

```bash
# Test paper fetching
just fetch-arxiv
just db-stats  # Verify articles and leads created

# Test discovery
just cli discover find-labs --limit 5 --provider searxng --verbose
mongo optoleads --eval 'db.leads.find({"pipeline_status":"discovery_lab_url_found"}).limit(1).pretty()'

# Test extraction
just cli extract personnel one --url "https://lab.stanford.edu/people"

# Test LinkedIn
just find-linkedin '{"name":"Karl Deisseroth"}' 1 --verbose

# Test scoring
just cli leads rescore-fit --limit 10
```

---

## Quick Reference

```bash
# Full pipeline
just fetch-all
just cli discover find-labs --limit 100
just cli extract personnel personnel --limit 50
just find-linkedin '{}' 200
just cli leads rescore-fit --limit 500

# Check status
just db-stats
mongo optoleads --eval 'db.leads.countDocuments({"lab_url":{$exists:true}})'
mongo optoleads --eval 'db.leads.countDocuments({"social.linkedin":{$exists:true}})'

# Export
just cli export csv --collection leads --output leads.csv
```

---

**End of Source-Verified Documentation**
