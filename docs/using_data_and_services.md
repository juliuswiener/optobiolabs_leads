# Using the Data and Services

This guide provides data scientists with information on how to access and utilize the data collected and processed by the Scientific Publication Scrapers and Research Pipeline project.

The primary output of the system is stored in a MongoDB database. You can interact with this data using a MongoDB client or by writing Python scripts.

## Accessing Data in MongoDB

You can connect to the MongoDB database using the `pymongo` library in your Python scripts or Jupyter notebooks. Ensure you have `pymongo` installed (`pip install pymongo`) and your MongoDB instance is running.

Refer to the [Configuration Guide](configuration_guide.md) for your `MONGO_URI` and `MONGO_DATABASE_NAME`.

Here's a basic example of connecting to the database and accessing a collection:

```python
from pymongo import MongoClient
from src.shared import config
import logging

# Configure basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    # Connect to MongoDB using configured URI
    client = MongoClient(config.MONGO_URI)

    # Access the database
    db = client[config.MONGO_DATABASE_NAME]
    logger.info(f"Connected to database: {config.MONGO_DATABASE_NAME}")

    # Access a collection (e.g., the leads collection)
    leads_collection = db[config.MONGO_LEADS_COLLECTION]
    logger.info(f"Accessed collection: {config.MONGO_LEADS_COLLECTION}")

    # Example: Count documents in the leads collection
    count = leads_collection.count_documents({})
    logger.info(f"Total documents in '{config.MONGO_LEADS_COLLECTION}': {count}")

    # Remember to close the connection when done (optional in short scripts, good practice in applications)
    # client.close()
    # logger.info("MongoDB connection closed.")

except Exception as e:
    logger.error(f"Error connecting to MongoDB or accessing data: {e}")

```

Replace `config.MONGO_LEADS_COLLECTION` with the appropriate collection name you want to access (e.g., `config.MONGO_ORGANIZATIONS_COLLECTION`, `config.MONGO_RESEARCH_ARTICLES_COLLECTION`).

## Querying the Data

You can use the `find()` method of a collection object to query documents. The `find()` method accepts a query document (a Python dictionary) to filter results.

Refer to the [MongoDB documentation on querying](https://docs.mongodb.com/manual/tutorial/query-documents/) for detailed information on query syntax.

Here are some examples of common queries relevant to the project's data:

**Finding Leads with a High Fit Score:**

```python
# Find leads with a fit_score of 80 or higher
high_fit_leads = leads_collection.find({"fit_score": {"$gte": 80}})

print(f"\nLeads with Fit Score >= 80:")
for lead in high_fit_leads:
    print(f"- {lead.get('name', 'Unknown')} (Score: {lead.get('fit_score', 'N/A')})")

```

**Finding Organizations in a Specific Country:**

```python
# Find organizations located in the United States (based on ROR data)
us_organizations = db[config.MONGO_ORGANIZATIONS_COLLECTION].find({"ror_country": "United States"})

print(f"\nOrganizations in the United States:")
for org in us_organizations:
    print(f"- {org.get('name', 'Unknown')} (ROR: {org.get('ror_canonical_name', 'N/A')})")

```

**Finding Research Articles on a Specific Topic:**

```python
# Find research articles evaluated for a specific topic
topic_articles = db[config.MONGO_RESEARCH_ARTICLES_COLLECTION].find({"evaluation.topic": "automated liquid handling"})

print(f"\nResearch Articles on 'automated liquid handling':")
for article in topic_articles:
    print(f"- {article.get('title', 'Unknown')} (Relevance: {article.get('evaluation', {}).get('relevance_score', 'N/A')})")

```

**Accessing Nested Data (e.g., ProxyCurl Data, Connections):**

Data from services like ProxyCurl, organization links, and connections are stored as nested objects or arrays within the main documents.

```python
# Find leads with ProxyCurl data and print their LinkedIn headline
leads_with_proxycurl = leads_collection.find({"proxycurl_data": {"$exists": True, "$ne": None}})

print(f"\nLeads with ProxyCurl Data:")
for lead in leads_with_proxycurl:
    proxycurl_info = lead.get('proxycurl_data', {})
    print(f"- {lead.get('name', 'Unknown')}: {proxycurl_info.get('headline', 'No Headline')}")

# Find leads with connections and list them
leads_with_connections = leads_collection.find({"connections": {"$exists": True, "$ne": []}})

print(f"\nLeads with Connections:")
for lead in leads_with_connections:
    print(f"- {lead.get('name', 'Unknown')}:")
    connections = lead.get('connections', [])
    for conn in connections:
        # You would typically fetch the connected person's name using conn['connected_person_id']
        print(f"  - Connected Person ID: {conn.get('connected_person_id')}, Type: {conn.get('connection_type')}, Source: {conn.get('source_type')}")

```

Refer to the [Data Model](data_model.md) for the detailed structure of documents in each collection.

## Using Service Functions in Scripts (Advanced)

For more advanced use cases, you might want to directly import and use specific functions or classes from the project's service modules in your own analysis scripts. This allows you to leverage the project's logic (e.g., for scoring, organization linking) on data you might process separately.

**Note:** This requires a deeper understanding of the codebase and is intended for users comfortable with Python development. Ensure you handle dependencies and configuration loading correctly in your custom scripts.

Here's a conceptual example (the exact function names and parameters may vary - refer to the source code):

```python
# Example: Using the completeness scorer in a custom script
# This requires correctly initializing logging and configuration in your script

# from src.services.scoring.completeness_scorer import calculate_completeness_score
# from src.shared import config # To access SCORING_CONFIG

# Assuming you have a data dictionary for a person
# person_data = { ... }

# Load weights from the shared configuration
# completeness_weights = config.SCORING_CONFIG.get("data_completeness_weights", {})

# Calculate the score
# score = calculate_completeness_score(person_data, completeness_weights)
# print(f"Completeness Score: {score}")

# Example: Using the Organization Linking Service (requires MongoDB connection setup)
# from src.services.organization_linking import OrganizationLinkingService

# service = OrganizationLinkingService()

# Example: Find or create an organization
# org_name = "Example University"
# org_id = service.find_or_create_organization(org_name)
# print(f"Organization ID for '{org_name}': {org_id}")

```

When using service functions directly, be mindful of their dependencies (e.g., requiring a MongoDB connection, relying on environment variables) and ensure your script environment is set up correctly.

This guide provides a starting point for accessing and using the project's data. By combining MongoDB querying with Python scripting, you can perform various analyses and leverage the rich dataset generated by the pipeline.
