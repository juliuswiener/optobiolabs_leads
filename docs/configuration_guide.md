# Configuration Guide

This document explains how to configure the Scientific Publication Scrapers and Research Pipeline project. The project primarily uses environment variables for configuration, with support for a legacy JSON configuration file and a dedicated JSON file for scoring settings.

## Configuration Priority

The system loads configuration settings in the following order of priority:

1.  **Environment Variables**: Settings defined in the `.env` file or directly in the environment take the highest precedence.
2.  **Legacy JSON Configuration**: Settings defined in `scrapers_config.json` are used if the corresponding environment variable is not set.
3.  **Default Values**: Built-in default values are used if a setting is not found in either environment variables or the legacy JSON file.

The `scoring_config.json` file is loaded separately and is specifically used by the scoring services.

## Environment Variable Configuration (Recommended)

The recommended way to configure the project is by using environment variables, typically managed through a `.env` file in the project root directory.

A template file, [`.env.example`](.env.example), is provided. Copy this file to `.env` and update it with your specific settings:

```bash
cp .env.example .env
# Edit .env
```

Below is a reference for the key environment variables:

### General Settings

*   `LOG_LEVEL`: Logging level (e.g., `INFO`, `DEBUG`, `WARNING`, `ERROR`). Default: `INFO`.
*   `PLAYWRIGHT_ERROR_LOG_DIR`: Directory to save Playwright error screenshots. Default: `playwright_error_logs`.

### MongoDB Configuration

*   `MONGO_URI`: MongoDB connection string. Default: `mongodb://localhost:27017/`.
*   `MONGO_DATABASE_NAME`: The name of the MongoDB database to use. Default: `researcher_db_v4`.

### MongoDB Collection Names

It is recommended to explicitly set these, especially in production environments.

*   `MONGO_LEADS_COLLECTION`: Collection for storing researcher leads. Default: `leads`.
*   `MONGO_ORGANIZATIONS_COLLECTION`: Collection for storing organization data. Default: `organizations`.
*   `MONGO_RESEARCH_ARTICLES_COLLECTION`: Collection for storing scientific article data. Default: `research_articles`.
*   `MONGO_API_DATA_COLLECTION`: Collection for logging API calls. Default: `api_data`.

*   **Legacy Collection Names (used by older scrapers, data is migrated to new collections):**
    *   `MONGO_RESEARCHERS_COLLECTION`: Legacy input researchers collection. Default: `researchers_input_v4`.
    *   `MONGO_CANDIDATES_COLLECTION`: Legacy candidate lab URLs collection. Default: `candidate_lab_urls_v4`.
    *   `MONGO_EXTRACTIONS_COLLECTION`: Legacy extracted personnel data collection. Default: `extracted_personnel_data_v4`.

### API Keys

*   `GOOGLE_API_KEY`: Your Google API key. **Required** for AI services (Gemini) and Google Custom Search.
*   `GOOGLE_CSE_ID`: Your Google Custom Search Engine ID. **Required** for the researcher discovery pipeline.
*   `PROXYCURL_API_KEY`: Your ProxyCurl API key. Required for ProxyCurl enrichment.
*   `EXA_API_KEY`: Your Exa API key. Optional, for enhanced search capabilities if implemented.
*   `PUBMED_EMAIL`: Your email address. Required by the NCBI Entrez API for PubMed scraping.
*   `PUBMED_API_KEY`: Your PubMed API key. Optional, provides higher rate limits for PubMed scraping.

### AI Model Configuration (Gemini)

*   `GEMINI_MODEL_NAME`: The name of the Gemini model to use (e.g., `gemini-1.5-flash-latest`). Default: `gemini-1.5-flash-latest`.
*   `GEMINI_API_CALL_DELAY_SECONDS`: Delay between calls to the Gemini API to respect rate limits. Default: `2.5`.

### Web Scraping Configuration

*   `REQUESTS_TIMEOUT_SECONDS`: Timeout for `requests` library HTTP calls. Default: `15`.
*   `PLAYWRIGHT_TIMEOUT_MILLISECONDS`: Timeout for Playwright browser operations. Default: `30000` (30 seconds).
*   `USER_AGENT`: User agent string used for web scraping. Default: `ResearcherPipelineBot/1.0 (+http://yourdomain.com/botinfo)`.
*   `HTML_TAGS_TO_STRIP_ENTIRELY`: A comma-separated list of HTML tags whose content should be completely removed before markdown conversion during scraping. Default: `script,style,img,svg,picture,video,audio,canvas,link,meta,noscript,iframe,form,input,button,select,textarea,header,footer,nav,aside,dialog,figure,figcaption`.

### Retry Configuration

Settings for the `tenacity` library, used for retrying failed API calls and web requests.

*   `RETRY_MAX_ATTEMPTS`: Maximum number of retry attempts. Default: `3`.
*   `RETRY_WAIT_INITIAL_SECONDS`: Initial delay before the first retry. Default: `2`.
*   `RETRY_WAIT_MAX_SECONDS`: Maximum delay between retries (exponential backoff). Default: `10`.

### Service-Specific Settings

*   `PROFILE_DISCOVERY_ENABLED`: Enable/disable the profile link discovery feature. Default: `true`.
*   `PROFILE_DISCOVERY_MIN_CONFIDENCE`: Minimum AI confidence score for discovered profile links. Default: `0.7`.
*   `PROFILE_DISCOVERY_MAX_LINKS_PER_PAGE`: Maximum number of profile links to extract per page. Default: `10`.
*   `CONNECTION_DETECTION_ENABLED`: Enable/disable the connection detection service. Default: `true`.
*   `MIN_CONNECTION_CONFIDENCE`: Minimum confidence score for detected connections to be stored. Default: `0.7`.
*   `MAX_CONNECTIONS_PER_PERSON`: Maximum number of connections to store per person. Default: `100`.
*   `ORGANIZATION_LINKING_ENABLED`: Enable/disable the organization linking service. Default: `true`.
*   `MIN_ORGANIZATION_MATCH_CONFIDENCE`: Minimum AI confidence score for matching organizations during deduplication. Default: `0.8`.
*   `MAX_ORGANIZATIONS_PER_PERSON`: Maximum number of organizations to link to a single person. Default: `10`.
*   `RELATIONSHIP_DETECTION_ENABLED`: Enable/disable AI-based relationship detection. Default: `true`.
*   `ORGANIZATION_EXTRACTION_ENABLED`: Enable/disable AI-based organization extraction from text. Default: `true`.
*   `PROXYCURL_ENABLE_PERSON_ENRICHMENT`: Enable/disable ProxyCurl person profile enrichment. Default: `true`.
*   `PROXYCURL_ENABLE_COMPANY_ENRICHMENT`: Enable/disable ProxyCurl company profile enrichment. Default: `true`.

## Scoring Configuration (`scoring_config.json`)

The `scoring_config.json` file defines the weights and questions used by the data completeness and fit scoring services. This file is loaded by the `src/shared/config.py` module.

The structure of `scoring_config.json` is as follows:

```json
{
  "data_completeness_weights": {
    "field1": weight1,
    "field2": weight2,
    ...
  },
  "fit_score_questions": [
    {
      "question": "...",
      "weight": "...",
      "answer_type": "boolean" | "numerical",
      "expected_output_format": { ... },
      "prompt_template": "..." // Optional
    },
    ...
  ]
}
```

### `data_completeness_weights`

An object where keys are the names of data fields in the person/lead document (e.g., `email`, `job_title`, `linkedin_profile`) and values are numerical weights. The completeness score is calculated based on the presence of non-empty data in these fields, weighted by the values provided.

Example:

```json
"data_completeness_weights": {
  "email": 40,
  "job_title": 25,
  "linkedin_profile": 15,
  "phone": 5,
  "address": 5,
  "publications": 5,
  "research_areas": 5
}
```

### `fit_score_questions`

An array of objects, where each object defines a question for the AI model to evaluate the person's data against.

*   `question` (string): The question text posed to the AI.
*   `weight` (integer): The weight assigned to the answer of this question when calculating the overall fit score.
*   `answer_type` (string): Specifies the expected type of answer from the AI (`"boolean"` or `"numerical"`).
*   `expected_output_format` (object): A JSON object describing the expected structure and data types of the AI's response for this question. This is used for parsing and validation.
*   `prompt_template` (string, optional): A template string for constructing the full prompt sent to the AI. If not provided, a default template is used.

Example:

```json
"fit_score_questions": [
  {
    "question": "Based on the provided data, is this person likely a researcher? Respond with a boolean and a brief reason.",
    "weight": 30,
    "answer_type": "boolean",
    "expected_output_format": {
      "is_researcher": "boolean",
      "reason": "string"
    }
  },
  {
    "question": "Does this person's work or profile indicate a focus on optogenetics or related fields? Respond with a boolean and relevant keywords found.",
    "weight": 50,
    "answer_type": "boolean",
    "expected_output_format": {
      "focuses_on_optogenetics": "boolean",
      "keywords_found": ["string"]
    }
  }
]
```

Ensure `scoring_config.json` is present in the project root and correctly formatted.

## Legacy JSON Configuration (`scrapers_config.json`)

The project maintains support for the older `scrapers_config.json` file for backward compatibility, primarily for the legacy PubMed and Arxiv scrapers. Settings in this file are overridden by environment variables if they are set.

The structure of `scrapers_config.json` includes global MongoDB settings and scraper-specific settings:

```json
{
    "mongo_uri": "...",
    "db_name": "...",
    "api_data_collection": "...",
    "articles_collection_name": "...",
    "authors_collection_name": "...",

    "arxiv_settings": {
        "query": "...",
        "max_articles": ...,
        "sort_by": "...",
        "sort_order": "..."
    },

    "pubmed_settings": {
        "query": "...",
        "max_results": ...,
        "max_age_months": ...,
        "email": "...",
        "api_key": "..."
    },

    "author_publications_settings": {
        "max_articles_per_author_source": ...
    }
}
```

While still supported, it is recommended to migrate relevant settings to environment variables in the `.env` file for a unified configuration approach.

By understanding these configuration options and their priority, you can effectively set up and customize the project for your specific needs.
