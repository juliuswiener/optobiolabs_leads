# Installation and Setup Guide

This guide provides detailed steps for setting up your environment to run the Scientific Publication Scrapers and Research Pipeline project. It is intended for data scientists with scripting knowledge.

## Prerequisites

Before you begin, ensure you have the following installed on your system:

1.  **Python 3.8+**: The project is developed and tested with Python 3.8 and newer versions.
    *   Verify your Python version:
        ```bash
        python --version
        # or
        python3 --version
        ```
2.  **pip**: Python's package installer. It usually comes bundled with Python.
    *   Verify your pip version:
        ```bash
        pip --version
        # or
        pip3 --version
        ```
3.  **MongoDB**: A running instance of MongoDB (version 4.0 or later). You can install it locally or use a cloud service like MongoDB Atlas.
    *   Refer to the [MongoDB Installation Guide](https://docs.mongodb.com/manual/installation/) for instructions specific to your operating system.
4.  **Git**: A version control system to clone the project repository.
    *   Verify Git installation:
        ```bash
        git --version
        ```
5.  **Jupyter Notebook (Optional)**: If you plan to use the provided Jupyter notebook (`run_scrapers.ipynb`) for interactive development or execution.
    *   Installation instructions are included in the steps below.
6.  **Playwright (Optional but Recommended)**: Required for robust web scraping, especially for JavaScript-heavy websites.
    *   Installation instructions are included in the steps below.

## Setup Steps

Follow these steps to set up the project environment:

### 1. Clone the Repository

Open your terminal or command prompt and clone the project repository using Git:

```bash
git clone <repository_url>
cd optobiolabs_leads
```

Replace `<repository_url>` with the actual URL of the project repository.

### 2. Create and Activate a Virtual Environment

It is highly recommended to use a virtual environment to isolate project dependencies and avoid conflicts with other Python projects on your system.

```bash
# Create virtual environment named .venv in the project root
python -m venv .venv
```

Now, activate the virtual environment:

*   **On macOS and Linux:**
    ```bash
    source .venv/bin/activate
    ```
*   **On Windows:**
    ```bash
    .venv\Scripts\activate
    ```

You should see `(.venv)` at the beginning of your terminal prompt, indicating that the virtual environment is active. All subsequent `pip` commands will install packages into this environment.

### 3. Install Dependencies

Install the required Python packages. The project uses separate requirements files for production and development dependencies.

#### Production Dependencies
```bash
pip install -r requirements.txt
```

This command will install all necessary libraries for running the application in production, including `pymongo`, `requests`, `biopython`, `arxiv`, `python-dateutil`, `tenacity`, `python-dotenv`, `pydantic`, `playwright`, and `proxycurl-py`.

#### Development Dependencies (Optional)
For development work, testing, code formatting, and Jupyter notebook support:

```bash
pip install -r requirements-dev.txt
```

This includes testing frameworks (`pytest`), code formatting tools (`black`, `flake8`), and Jupyter notebook support (`jupyter`, `ipykernel`).

#### Install Both (Recommended for Development)
```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### 4. Install Playwright Browsers (Optional but Recommended)

If you plan to use the web scraping functionality that relies on Playwright, you need to install the necessary browser binaries.

```bash
playwright install
```

This command will download and install the default browsers (Chromium, Firefox, and WebKit).

### 5. Configure Environment Variables

The project primarily uses environment variables for configuration. A template file `.env.example` is provided.

Copy the example file to create your `.env` file:

```bash
cp .env.example .env
```

Now, open the newly created `.env` file in a text editor and update the variables with your specific settings. **At a minimum, you must configure:**

*   `MONGO_URI`: Your MongoDB connection string.
*   `MONGO_DATABASE_NAME`: The name of the database to use.
*   `GOOGLE_API_KEY`: Your Google API key (required for AI services and Google Custom Search).
*   `GOOGLE_CSE_ID`: Your Google Custom Search Engine ID (required for the researcher discovery pipeline).

Depending on the components you plan to use, you may also need to configure:

*   `PROXYCURL_API_KEY`: Your ProxyCurl API key (required for LinkedIn data enrichment).
*   `PUBMED_EMAIL`: Your email address for the PubMed API (required for PubMed scraping).
*   `PUBMED_API_KEY` (Optional): Your PubMed API key for higher rate limits.
*   `EXA_API_KEY` (Optional): Your Exa API key for enhanced search capabilities.

Refer to the [Configuration Guide](configuration_guide.md) for a full list and explanation of all available environment variables.

### 6. Install Jupyter Kernel (Optional)

If you installed the development dependencies (which include Jupyter Notebook) and plan to use the `run_scrapers.ipynb` notebook, register your virtual environment as a Jupyter kernel:

```bash
# Only needed if you installed requirements-dev.txt
python -m ipykernel install --user --name=.venv --display-name="Python (.venv)"
```

Now you can open the notebook (`jupyter notebook run_scrapers.ipynb`) and select the `.venv` kernel to ensure it runs within your project's virtual environment with all dependencies available.

**Note:** Jupyter support is only available if you installed the development dependencies via `pip install -r requirements-dev.txt`.

### 7. Verify MongoDB Connection

You can quickly test the MongoDB connection using a Python interpreter within your activated virtual environment:

```bash
python
```

Then, in the Python interpreter:

```python
from pymongo import MongoClient
from src.shared import config
import logging

# Configure basic logging for the test
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    client = MongoClient(config.MONGO_URI)
    # The ismaster command is cheap and does not require auth.
    client.admin.command('ismaster')
    logger.info("MongoDB connection successful!")
    client.close()
except Exception as e:
    logger.error(f"MongoDB connection failed: {e}")

```

Ensure this script runs without errors and reports a successful connection. If it fails, double-check your `MONGO_URI` in the `.env` file and ensure your MongoDB instance is running and accessible.

## Code Formatting and Quality Standards

This project uses automated code formatting and linting tools to maintain consistent code quality. The following tools are configured and ready to use:

### Code Formatting with Black

The project uses [Black](https://black.readthedocs.io/) as the primary code formatter. Black automatically formats Python code to follow a consistent style.

**Configuration:** The formatting rules are defined in [`pyproject.toml`](../pyproject.toml) with the following key settings:
- Line length: 88 characters
- Target Python versions: 3.8, 3.9, 3.10, 3.11
- Compatible with other tools like isort

**Manual formatting:**
```bash
# Format all Python files in the project
black .

# Format specific files
black src/scrapers/arxiv_scraper.py

# Check what would be formatted without making changes
black --check .
```

### Code Linting with Flake8

[Flake8](https://flake8.pycqa.org/) is used for code linting to catch potential issues and ensure code quality.

**Configuration:** Linting rules are defined in [`.flake8`](../.flake8) with Black-compatible settings.

**Manual linting:**
```bash
# Check all Python files for linting issues
flake8

# Check specific files
flake8 src/scrapers/

# Get detailed output
flake8 --verbose
```

### Pre-commit Hooks (Recommended)

Pre-commit hooks automatically run code formatting and linting checks before each commit, ensuring code quality standards are maintained.

**Installation and Setup:**
```bash
# Install pre-commit hooks (only needed once)
pre-commit install

# Run hooks manually on all files
pre-commit run --all-files

# Run hooks on specific files
pre-commit run --files src/scrapers/arxiv_scraper.py
```

**What the hooks do:**
- **Black**: Automatically formats Python code
- **Flake8**: Checks for code quality issues and style violations
- **isort**: Sorts and organizes import statements
- **Built-in checks**: Removes trailing whitespace, ensures files end with newlines, validates JSON/YAML files
- **Security**: Scans for potential security vulnerabilities with Bandit

**Configuration:** Pre-commit hooks are configured in [`.pre-commit-config.yaml`](../.pre-commit-config.yaml).

### Development Workflow

When working on the project, follow this workflow:

1. **Install pre-commit hooks** (one-time setup):
   ```bash
   pre-commit install
   ```

2. **Write your code** as usual in your favorite editor

3. **Commit your changes** - the hooks will automatically run:
   ```bash
   git add .
   git commit -m "Your commit message"
   ```

4. **If hooks fail**, they will show you what needs to be fixed:
   - Black will automatically fix formatting issues
   - Flake8 will show linting errors that need manual fixing
   - Fix any issues and commit again

5. **Manual checks** (optional but recommended):
   ```bash
   # Run all formatting and linting manually
   black .
   flake8
   
   # Or run pre-commit hooks manually
   pre-commit run --all-files
   ```

### IDE Integration

Most modern IDEs and editors support Black and Flake8 integration:

**VS Code:**
- Install the "Python" extension
- Enable "Format on Save" in settings
- Set Black as the default formatter

**PyCharm:**
- Install the "BlackConnect" plugin
- Configure Black as the code formatter
- Enable Flake8 in the code inspection settings

**Vim/Neovim:**
- Use plugins like `vim-black` and `vim-flake8`

### Troubleshooting

**Pre-commit hooks not running:**
```bash
# Reinstall hooks
pre-commit uninstall
pre-commit install

# Check hook status
pre-commit --version
```

**Black formatting conflicts:**
```bash
# If you encounter merge conflicts after formatting
git add .
git commit -m "Apply Black formatting"
```

**Flake8 errors:**
- Most errors are automatically fixable by Black
- For remaining issues, refer to the error codes in the Flake8 documentation
- Some errors may require manual code changes

Your development environment should now be set up and ready to run the project components. Proceed to the [Running Components and Scripts](running_components.md) guide to learn how to execute the pipelines and services.
