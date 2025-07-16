# Troubleshooting Guide

This guide provides solutions to common issues you might encounter while setting up, configuring, or running the Scientific Publication Scrapers and Research Pipeline project.

## General Troubleshooting Steps

Before diving into specific issues, try these general steps:

1.  **Check Logs:** The project uses a centralized logging system. Check the console output and any configured log files (see [Configuration Guide](configuration_guide.md)) for error messages and warnings. Log messages often provide clues about what went wrong.
2.  **Verify Configuration:** Double-check your `.env` file and `scoring_config.json` for any typos, missing values, or incorrect credentials. Ensure that required API keys and database connection details are correctly set.
3.  **Activate Virtual Environment:** Confirm that your Python virtual environment is activated before running scripts. You should see `(.venv)` (or the name of your environment) at the beginning of your terminal prompt.
4.  **Check Prerequisites:** Ensure all prerequisites listed in the [Installation and Setup Guide](installation_setup.md) are installed and correctly configured on your system.
5.  **Restart Services:** If you're encountering issues with MongoDB or external APIs, try restarting the respective services.

## Common Issues and Solutions

### MongoDB Connection Failed

**Issue:** The script fails to connect to the MongoDB database.

**Possible Causes:**

*   Incorrect `MONGO_URI` in your `.env` file.
*   MongoDB instance is not running.
*   Firewall issues blocking the connection.
*   Incorrect database or collection names.

**Solutions:**

1.  **Verify `MONGO_URI`:** Check the `MONGO_URI` in your `.env` file. Ensure it includes the correct hostname, port, and any necessary authentication details.
2.  **Check MongoDB Status:** Ensure your MongoDB server is running. Use your system's service manager or MongoDB tools to check its status.
3.  **Test Connection:** Use the Python script provided in the [Installation and Setup Guide](installation_setup.md) to test the MongoDB connection independently.
4.  **Check Firewall:** Ensure your firewall is not blocking the connection to the MongoDB port (default is 27017).
5.  **Verify Database/Collection Names:** Confirm that the database and collection names in your `.env` file match your MongoDB setup.

### API Key Errors (Google, ProxyCurl, PubMed, Exa)

**Issue:** Scripts fail with authentication errors or messages about invalid API keys.

**Possible Causes:**

*   Missing or incorrect API key in your `.env` file.
*   API key has expired or been revoked.
*   Insufficient credits on the API service.
*   Incorrect API endpoint or parameters used by the script (less likely for standard usage).

**Solutions:**

1.  **Verify API Key:** Double-check the relevant API key (`GOOGLE_API_KEY`, `PROXYCURL_API_KEY`, `PUBMED_API_KEY`, `EXA_API_KEY`) in your `.env` file. Ensure there are no extra spaces or incorrect characters.
2.  **Check API Provider Dashboard:** Log in to the respective API provider's dashboard (Google Cloud Console, ProxyCurl dashboard, etc.) to verify your API key is active, not expired, and that you have sufficient credits.
3.  **Check API Documentation:** Refer to the specific API provider's documentation for details on error codes and troubleshooting authentication issues.

### Rate Limit Exceeded

**Issue:** Scripts fail with errors indicating that rate limits have been exceeded for an API (e.g., Google, Gemini, ProxyCurl, ROR).

**Possible Causes:**

*   Making too many requests in a short period.
*   Configuration settings for API call delays are too low.

**Solutions:**

1.  **Increase API Call Delay:** Adjust the relevant environment variables in your `.env` file to increase the delay between API calls (e.g., `GEMINI_API_CALL_DELAY_SECONDS`).
2.  **Check API Provider Limits:** Consult the API provider's documentation for their specific rate limits and adjust your configuration or processing speed accordingly.
3.  **Implement Exponential Backoff:** The project uses the `tenacity` library for retries with exponential backoff. Ensure this is correctly implemented for the API calls causing issues. The default retry settings are in `src/shared/config.py`.

### Web Scraping Issues (Playwright)

**Issue:** The researcher extraction pipeline fails to scrape content from websites, or extracted data is incomplete/incorrect.

**Possible Causes:**

*   Playwright browsers are not installed.
*   Website structure has changed.
*   Website uses complex JavaScript that Playwright struggles with.
*   Network issues or timeouts.
*   Website is blocking scraping attempts.

**Solutions:**

1.  **Install Playwright Browsers:** Run `playwright install` in your activated virtual environment.
2.  **Check Playwright Error Logs:** If configured, check the directory specified by `PLAYWRIGHT_ERROR_LOG_DIR` for screenshots or logs that might indicate what went wrong during scraping.
3.  **Inspect Website Manually:** Visit the problematic website in a browser to see if it loads correctly and if the content you expect to be scraped is visible.
4.  **Adjust Timeouts:** Increase `REQUESTS_TIMEOUT_SECONDS` or `PLAYWRIGHT_TIMEOUT_MILLISECONDS` in your `.env` file if network latency is an issue.
5.  **Review `web_utils.py`:** If you are comfortable with code, examine the `src/utils/web_utils.py` file to understand how scraping is performed and potentially debug or adjust the logic for specific websites.
6.  **Update HTML Tag Stripping:** If content is missing, review the `HTML_TAGS_TO_STRIP_ENTIRELY` environment variable in `.env`. Ensure you are not stripping tags that contain relevant content.

### Data Migration Issues

**Issue:** The `data_migration` component fails or reports integrity issues.

**Possible Causes:**

*   Errors during backup or collection creation.
*   Issues with the migration logic itself.
*   Data inconsistencies in the source collections.

**Solutions:**

1.  **Check Logs:** Review the logs for specific error messages during the migration process.
2.  **Verify Backup:** Ensure the backup of your legacy collections was created successfully before attempting migration.
3.  **Inspect Source Data:** Check the data in your legacy collections (`researchers_input_v4`, `candidate_lab_urls_v4`, `extracted_personnel_data_v4`, `scientific_articles`, `scientific_authors`) for any obvious inconsistencies or corruption.
4.  **Review Migration Script:** If you are comfortable with code, examine the migration functions in `src/shared/mongo_handler.py` to understand the migration logic and identify potential issues.
5.  **Run Validation Separately:** If the migration completes but validation fails, you can try running the validation function (`validate_migration_integrity`) independently to get more detailed error information.

### Script or Component Fails Unexpectedly

**Issue:** A specific script or component (`python -m src.app.main run-pipeline` with a component argument, `scripts/ror_enrichment.py`, `scripts/ror_monitoring.py`) crashes or exits with an error.

**Possible Causes:**

*   Unhandled exceptions in the code.
*   Dependencies are not correctly installed or are conflicting.
*   Configuration issues specific to that component.
*   External service (API, database) issues.

**Solutions:**

1.  **Check Logs:** This is the most important step. Look for Python tracebacks or specific error messages in the logs.
2.  **Run in Verbose/Debug Mode:** Use the `--verbose` flag (available for the CLI) or set `LOG_LEVEL=DEBUG` in your `.env` to get more detailed output.
3.  **Isolate the Issue:** If running `python -m src.app.main run-pipeline --component all`, try running the specific component that failed individually to isolate the problem.
4.  **Check Dependencies:** Ensure all dependencies are correctly installed in your virtual environment (`pip list` can show installed packages).
5.  **Review Component-Specific Configuration:** Check the relevant environment variables or `scoring_config.json` settings for the failing component.
6.  **Consult Source Code:** If you are comfortable with code, examine the source file for the failing component (e.g., `src/pipelines/researcher_data_extraction/process_01_discovery.py` for researcher discovery) to understand the logic and potential points of failure.

By systematically checking logs, verifying configuration, and understanding the potential causes of issues, you can effectively troubleshoot problems encountered while using the project.
