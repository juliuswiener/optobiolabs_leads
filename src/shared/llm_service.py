"""
LLM service for OptoLeads.

Provides unified interface for calling LLM providers (OpenRouter, Google Gemini, Ollama)
with structured output support using Pydantic models.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional, Type, TypeVar

import requests
from pydantic import BaseModel, ValidationError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from shared.config import config
from shared.logging_setup import format_json_for_logging

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Track last error for verbose reporting
_last_error_reason: Optional[str] = None
_last_error_details: Optional[str] = None

# Track last LLM call usage and cost
_last_usage: Optional[Dict[str, Any]] = None
_last_cost: Optional[Dict[str, float]] = None


def get_last_error() -> tuple[Optional[str], Optional[str]]:
    """Get the last error reason and details from generate_json.

    Returns:
        Tuple of (reason, details) strings, or (None, None) if no error
    """
    return _last_error_reason, _last_error_details


def _set_error(reason: str, details: str = ""):
    """Set the last error reason and details."""
    global _last_error_reason, _last_error_details
    _last_error_reason = reason
    _last_error_details = details


def get_last_usage() -> tuple[Optional[Dict[str, Any]], Optional[Dict[str, float]]]:
    """Get the last LLM call usage and cost information.

    Returns:
        Tuple of (usage_dict, cost_dict) or (None, None) if no data
    """
    return _last_usage, _last_cost


def _set_usage_and_cost(usage: Optional[Dict[str, Any]] = None, cost: Optional[Dict[str, float]] = None):
    """Set the last usage and cost data."""
    global _last_usage, _last_cost
    _last_usage = usage
    _last_cost = cost


def _pydantic_to_json_schema(model: Type[BaseModel]) -> Dict[str, Any]:
    """Convert a Pydantic model to OpenAI-compatible JSON schema.

    Args:
        model: Pydantic model class

    Returns:
        JSON schema dict compatible with OpenRouter/OpenAI structured output
    """
    try:
        # Pydantic v2 has model_json_schema()
        if hasattr(model, "model_json_schema"):
            schema = model.model_json_schema()
        # Pydantic v1 has schema()
        elif hasattr(model, "schema"):
            schema = model.schema()
        else:
            logger.warning(f"Could not extract JSON schema from {model.__name__}")
            return {}

        # OpenRouter/LM Studio expects the schema under a specific structure
        # LM Studio requires "strict" as a string "true" or "false"
        return {
            "type": "json_schema",
            "json_schema": {
                "name": model.__name__,
                "strict": "true",  # LM Studio expects string, not boolean
                "schema": schema
            }
        }
    except Exception as e:
        logger.warning(f"Error converting Pydantic model to JSON schema: {e}")
        return {"type": "json_object"}  # Fallback to basic JSON mode


class LLMServiceError(Exception):
    """Base exception for LLM service errors."""

    pass


class LLMService:
    """LLM service with support for multiple providers."""

    def __init__(self, config_obj: Optional[Dict[str, Any]] = None):
        """Initialize LLM service."""
        self.config = config_obj or {}
        logger.info("LLM service initialized")

    def generate(self, prompt: str, **kwargs) -> str:
        """Generate text from prompt."""
        logger.warning("LLM service generate() not fully implemented")
        return ""

    def embed(self, text: str) -> list:
        """Generate embeddings."""
        logger.warning("LLM embedding not fully implemented")
        return []

    def evaluate_article_relevance(
        self,
        title: str,
        abstract: str,
        topic: str,
        task_name: str = "article_evaluation",
        additional_context: Optional[Dict[str, Any]] = None,
    ) -> Optional[Any]:
        """Evaluate article relevance to a topic.

        Args:
            title: Article title
            abstract: Article abstract
            topic: Research topic
            task_name: Task name for tracking
            additional_context: Optional additional fields (tldr, openalex_topics, etc.)

        Returns:
            ArticleRelevanceEvaluation or None
        """
        from prompts.article_evaluation import ArticleRelevanceEvaluation, build_prompt

        # Extract additional context fields
        context = additional_context or {}
        tldr = context.get("tldr", "")
        article_type = context.get("article_type", "")

        # Format list fields as comma-separated strings
        openalex_topics = ""
        if context.get("openalex_topics"):
            topics_list = context["openalex_topics"]
            if isinstance(topics_list, list):
                openalex_topics = ", ".join(topics_list)
            else:
                openalex_topics = str(topics_list)

        openalex_primary_topic = context.get("openalex_primary_topic", "")

        openalex_concepts = ""
        if context.get("openalex_concepts"):
            concepts_list = context["openalex_concepts"]
            if isinstance(concepts_list, list):
                openalex_concepts = ", ".join(concepts_list)
            else:
                openalex_concepts = str(concepts_list)

        mesh_headings = ""
        if context.get("mesh_headings"):
            mesh_list = context["mesh_headings"]
            if isinstance(mesh_list, list):
                mesh_headings = ", ".join(mesh_list)
            else:
                mesh_headings = str(mesh_list)

        # Build prompt
        prompt = build_prompt(
            topic=topic,
            title=title,
            abstract=abstract,
            tldr=tldr,
            openalex_topics=openalex_topics,
            openalex_primary_topic=openalex_primary_topic,
            openalex_concepts=openalex_concepts,
            mesh_headings=mesh_headings,
            article_type=article_type,
        )

        # Call LLM
        result = generate_json(
            prompt=prompt,
            response_model=ArticleRelevanceEvaluation,
            task_name=task_name,
        )

        return result

    def identify_lab_websites_batch(
        self,
        candidates: List[Dict[str, str]],
        researcher_name: str,
        researcher_affiliation: str = "",
    ) -> Optional[Any]:
        """Identify lab websites from a batch of URL candidates.

        Args:
            candidates: List of candidate URLs with title and snippet
            researcher_name: Name of the researcher
            researcher_affiliation: Researcher's affiliation

        Returns:
            BatchEvaluationResult with evaluations, or None
        """
        from prompts.discovery import BatchEvaluationResult, build_lab_identification_prompt

        # Build the prompt
        prompt = build_lab_identification_prompt(
            candidates, researcher_name, researcher_affiliation
        )

        # Call the LLM with structured output
        # We need to request a JSON array of evaluations
        result = generate_json(
            prompt=prompt,
            response_model=BatchEvaluationResult,
            task_name="lab_discovery",
            researcher_name=researcher_name,
        )

        return result

    def extract_personnel_from_webpage(
        self,
        markdown_content: str,
        navigation_content: str = "",
        primary_researcher_name: str = "",
        task_name: str = "personnel_extraction",
    ) -> Optional[Any]:
        """Extract personnel information from webpage markdown.

        Args:
            markdown_content: Markdown content of the webpage
            navigation_content: Navigation menu content with links
            primary_researcher_name: Name of the primary researcher (optional)
            task_name: Task name for tracking

        Returns:
            PersonnelExtractionResult with personnel list and navigation links, or None
        """
        from core.entities.personnel import PersonnelExtractionResult

        # Build the prompt for personnel extraction
        prompt = f"""Extract all personnel information from the following lab website content.

Primary Researcher: {primary_researcher_name if primary_researcher_name else "Unknown"}

## Instructions for Personnel Extraction:
- Extract all people mentioned with names, roles, and contact information
- Mark the primary researcher (PI) with is_primary_researcher=true
- Include email addresses, phone numbers, departments, and research fields when available
- Extract social media links (LinkedIn, Twitter, etc.)
- Note if someone is retired or emeritus
- If no personnel are found, return an empty personnel list

## Instructions for Navigation Links:
- **FOCUS EXCLUSIVELY ON RESEARCH PERSONNEL** - we are ONLY interested in research staff, faculty, scientists, and lab members
- Review the navigation menu carefully
- **INCLUDE** links with keywords like: "team", "people", "faculty", "researchers", "lab members", "scientists", "staff" (only in research context)
- **EXCLUDE** these types of links entirely:
  - Students, prospective students, education programs ("studium", "students", "education", "studierende", "studieninteressierte")
  - Administrative staff, HR, job postings ("jobs", "careers", "hr", "arbeiten", "jobinteressierte")
  - Media, press, news contacts ("media", "press", "news", "medien")
  - Business partners, cooperation ("kooperation", "partners", "kooperationspartner")
  - General university services, admissions
  - Publications, projects (unless explicitly about personnel)
  - Events, conferences, seminars
- For each relevant link, provide:
  - url: The full URL
  - text: The link text
  - link_type: The category (e.g., "research_team", "faculty", "lab_members")
  - reasoning: Brief explanation focused ONLY on why this contains RESEARCH personnel info
- Be very selective: only include links that clearly lead to research personnel/staff pages

"""

        # Add navigation section if available
        if navigation_content:
            prompt += f"""## Navigation Menu:
{navigation_content}

"""

        # Add main content
        prompt += f"""## Main Page Content:
{markdown_content[:8000]}

Return the extracted personnel and relevant navigation links as JSON matching the PersonnelExtractionResult schema."""

        # Call the LLM with structured output
        result = generate_json(
            prompt=prompt,
            response_model=PersonnelExtractionResult,
            task_name=task_name,
            researcher_name=primary_researcher_name,
        )

        return result


def _get_model_for_task(task_name: str, model_override: Optional[str] = None) -> str:
    """Get the appropriate model for a given task with automatic rotation.

    Args:
        task_name: Name of the task (e.g., "lab_discovery", "article_evaluation")
        model_override: Optional specific model to force use

    Returns:
        Model name to use
    """
    try:
        from shared.llm_model_manager import get_model_manager

        manager = get_model_manager()
        return manager.get_model_for_task(task_name, model_override)
    except Exception as e:
        logger.warning(f"Error getting model for task {task_name}: {e}")
        # Fallback to config
        try:
            process_models = config.app.llm.process_models
            if hasattr(process_models, "get"):
                model = process_models.get(task_name)
                if model:
                    return model
            return config.app.llm.openrouter_model_name
        except Exception:
            return "qwen/qwen3-30b-a3b"


@retry(
    retry=retry_if_exception_type((requests.RequestException, LLMServiceError)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True,
)
def _call_openrouter_api(
    prompt: str,
    model: str,
    response_format: Optional[Dict[str, Any]] = None,
    task_name: str = "llm_task",
) -> Dict[str, Any]:
    """Call OpenRouter API with retry logic.

    Args:
        prompt: The prompt to send
        model: Model name to use
        response_format: Optional JSON schema for structured output
        task_name: Name of the task for logging

    Returns:
        API response as dict

    Raises:
        LLMServiceError: If API call fails
    """
    # Get API credentials
    api_key = config.env.openrouter_api_key
    if not api_key:
        raise LLMServiceError("OPENROUTER_API_KEY not set in environment")

    api_base = config.app.llm.openrouter_api_base or "https://openrouter.ai/api/v1"

    # Construct the request
    url = f"{api_base}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/optobiolabs/optoleads",
        "X-Title": "OptoLeads Research Pipeline",
    }

    # Build request payload
    payload: Dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,  # Low temperature for consistency
        "max_tokens": 4000,
        "usage": {"include": True},  # Enable usage tracking for cost calculation
    }

    # Add response format if provided (for structured JSON output)
    if response_format:
        payload["response_format"] = response_format

    logger.debug(
        f"[{task_name}] Calling OpenRouter API with model: {model} (prompt length: {len(prompt)})"
    )

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()

        data = response.json()

        # Log usage if available
        if "usage" in data:
            usage = data["usage"]
            logger.debug(
                f"[{task_name}] Token usage: {usage.get('total_tokens', 'N/A')} "
                f"(prompt: {usage.get('prompt_tokens', 'N/A')}, "
                f"completion: {usage.get('completion_tokens', 'N/A')})"
            )

        return data

    except requests.HTTPError as e:
        error_msg = f"OpenRouter API HTTP error: {e}"
        is_rate_limit = False
        is_retryable_server_error = False

        if e.response is not None:
            status_code = e.response.status_code

            # Check for rate limit (HTTP 429)
            if status_code == 429:
                is_rate_limit = True
                error_msg = f"Rate limit hit for model {model} (HTTP 429)"
                logger.info(f"[{task_name}] [yellow]⚠️  {error_msg}[/yellow]")

                # Notify model manager about rate limit
                try:
                    from shared.llm_model_manager import get_model_manager
                    manager = get_model_manager()
                    manager.mark_rate_limit(task_name, model)
                except Exception as mgr_err:
                    logger.debug(f"Failed to notify model manager: {mgr_err}")

            # Check for client errors that might indicate rate limiting (400-428)
            elif 400 <= status_code < 429:
                # Some APIs return 400 or other 4xx codes for rate limits
                try:
                    error_detail = e.response.json()
                    error_text = str(error_detail).lower()
                    # Check if error message contains rate limit indicators
                    if any(indicator in error_text for indicator in ["rate limit", "quota", "too many requests"]):
                        is_rate_limit = True
                        error_msg = f"Rate limit detected in {status_code} response for model {model}"
                        logger.info(f"[{task_name}] {error_msg}")

                        try:
                            from shared.llm_model_manager import get_model_manager
                            manager = get_model_manager()
                            manager.mark_rate_limit(task_name, model)
                        except Exception as mgr_err:
                            logger.debug(f"Failed to notify model manager: {mgr_err}")
                except Exception:
                    pass

            # Check for transient server errors (500, 502, 503) - should retry with same model
            elif status_code in [500, 502, 503]:
                is_retryable_server_error = True
                error_msg = f"Transient server error (HTTP {status_code}) for model {model}"
                logger.info(f"[{task_name}] {error_msg}")

            # Get detailed error message
            try:
                error_detail = e.response.json()
                error_msg = f"OpenRouter API error (HTTP {status_code}): {error_detail}"
            except Exception:
                error_msg = f"OpenRouter API error (HTTP {status_code}): {e.response.text}"

        logger.info(f"[{task_name}] [red]❌ {error_msg}[/red]")

        # If rate limited, let caller handle retry with different model
        if is_rate_limit:
            raise LLMServiceError(f"RATE_LIMIT:{error_msg}") from e

        # If transient server error, signal caller to retry with same model
        if is_retryable_server_error:
            raise LLMServiceError(f"SERVER_ERROR:{error_msg}") from e

        raise LLMServiceError(error_msg) from e

    except requests.RequestException as e:
        error_msg = f"OpenRouter API request failed: {e}"
        logger.info(f"[{task_name}] {error_msg}")
        raise LLMServiceError(error_msg) from e


def _call_lm_studio_api(
    prompt: str,
    model: str,
    response_format: Optional[Dict[str, Any]] = None,
    task_name: str = "llm_task",
) -> Dict[str, Any]:
    """Call LM Studio API (OpenAI-compatible endpoint).

    Args:
        prompt: The prompt to send
        model: Model name (will be extracted from "lm-studio:model_name" format)
        response_format: Optional JSON schema for structured output
        task_name: Name of the task for logging

    Returns:
        API response as dict

    Raises:
        LLMServiceError: If API call fails
    """
    # Extract actual model name from "lm-studio:model_name" format
    actual_model = model.split(":", 1)[1] if ":" in model else model

    # Get LM Studio config
    lm_studio_host = config.app.llm.lm_studio_host or "http://localhost:1234"

    # Use OpenAI-compatible endpoint
    url = f"{lm_studio_host}/v1/chat/completions"

    # Build request payload (OpenAI-compatible format)
    payload: Dict[str, Any] = {
        "model": actual_model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": 4000,
        "stream": False,
    }

    # Add response format if provided (for structured output)
    if response_format:
        payload["response_format"] = response_format

    try:
        logger.debug(f"[{task_name}] Calling LM Studio at {url} with model {actual_model}")
        if response_format:
            logger.debug(f"[{task_name}] Using structured output with schema: {response_format.get('json_schema', {}).get('name', 'unknown')}")

        response = requests.post(
            url,
            json=payload,
            timeout=120,  # 2 minute timeout for local models
        )

        response.raise_for_status()
        data = response.json()

        # Log token usage if available
        if "usage" in data:
            usage = data["usage"]
            logger.info(
                f"[{task_name}] Token usage: {usage.get('total_tokens', 'N/A')} "
                f"(prompt: {usage.get('prompt_tokens', 'N/A')}, "
                f"completion: {usage.get('completion_tokens', 'N/A')})"
            )

        # Log LM Studio stats if available
        if "stats" in data:
            stats = data["stats"]
            tokens_per_sec = stats.get('tokens_per_second')
            ttft = stats.get('time_to_first_token')

            tokens_str = f"{tokens_per_sec:.2f}" if tokens_per_sec is not None else "N/A"
            ttft_str = f"{ttft:.3f}" if ttft is not None else "N/A"

            logger.info(
                f"[{task_name}] LM Studio stats: "
                f"tokens/s={tokens_str}, TTFT={ttft_str}s"
            )

        return data

    except requests.HTTPError as e:
        error_msg = f"LM Studio API HTTP error: {e}"

        if e.response is not None:
            status_code = e.response.status_code

            # LM Studio might return errors for various reasons
            # Since it's local, we don't expect rate limits, but handle errors gracefully
            try:
                error_detail = e.response.json()
                error_msg = f"LM Studio API error (HTTP {status_code}): {error_detail}"
            except Exception:
                error_msg = f"LM Studio API error (HTTP {status_code}): {e.response.text}"

        logger.error(f"[{task_name}] {error_msg}")

        # For local models, mark as server error (will rotate to next model)
        if e.response and e.response.status_code >= 500:
            raise LLMServiceError(f"SERVER_ERROR:{error_msg}") from e

        raise LLMServiceError(error_msg) from e

    except requests.RequestException as e:
        error_msg = f"LM Studio API request failed (is LM Studio running?): {e}"
        logger.error(f"[{task_name}] {error_msg}")
        # Connection errors mean LM Studio is not available - rotate to next model
        raise LLMServiceError(f"SERVER_ERROR:{error_msg}") from e


def _extract_json_from_response(content: str) -> str:
    """Extract JSON from LLM response, handling markdown code blocks and extra text.

    Args:
        content: Raw response content

    Returns:
        Cleaned JSON string
    """
    content = content.strip()

    # Remove markdown code blocks if present
    if "```" in content:
        # Find first newline after opening ```
        start_idx = content.find("```")
        first_newline = content.find("\n", start_idx)
        if first_newline != -1:
            content = content[first_newline + 1 :]

        # Remove closing ```
        if content.endswith("```"):
            content = content[:-3]

    # Remove any json/JSON language identifier
    if content.startswith("json\n") or content.startswith("JSON\n"):
        content = content[5:]

    content = content.strip()

    # Try to find JSON object or array
    # Look for the start of JSON (either { or [)
    json_start = -1
    for i, char in enumerate(content):
        if char in "{[":
            json_start = i
            break

    if json_start > 0:
        # Remove everything before the JSON
        content = content[json_start:]

    # Find the end of JSON (matching closing bracket)
    if content and content[0] in "{[":
        bracket_stack = []
        json_end = -1
        in_string = False
        escape_next = False

        for i, char in enumerate(content):
            if escape_next:
                escape_next = False
                continue

            if char == "\\":
                escape_next = True
                continue

            if char == '"' and not in_string:
                in_string = True
            elif char == '"' and in_string:
                in_string = False
            elif not in_string:
                if char in "{[":
                    bracket_stack.append(char)
                elif char in "}]":
                    if bracket_stack:
                        bracket_stack.pop()
                        if not bracket_stack:
                            json_end = i
                            break

        if json_end > 0:
            content = content[: json_end + 1]

    return content.strip()


def generate_json(
    prompt: str,
    response_model: Type[T],
    task_name: str = "llm_task",
    **kwargs,
) -> Optional[T]:
    """Generate structured JSON response from LLM with automatic retry on rate limits.

    Args:
        prompt: The prompt to send to the LLM
        response_model: Pydantic model class for the expected response structure
        task_name: Name of the task for logging/tracking
        **kwargs: Additional arguments (e.g., researcher_name for logging)

    Returns:
        Instance of response_model if successful, None otherwise
    """
    researcher_name = kwargs.get("researcher_name", "")
    log_prefix = f"[{task_name}]"
    if researcher_name:
        log_prefix = f"[{task_name}:{researcher_name}]"

    # Get provider
    provider = config.app.llm.llm_provider or "openrouter"

    if provider != "openrouter":
        logger.error(f"{log_prefix} Unsupported LLM provider: {provider}")
        _set_error("Unsupported LLM provider", f"Provider '{provider}' is not supported")
        return None

    # Get model manager for tracking
    from shared.llm_model_manager import get_model_manager
    manager = get_model_manager()

    # Retry loop for model rotation on rate limits
    max_model_attempts = 5  # Try up to 5 different models

    for attempt in range(max_model_attempts):
        # Get the next available model for this task
        model = _get_model_for_task(task_name)

        # Get model tier for verbose logging
        model_tier = "unknown"
        try:
            pool = manager.task_pools.get(task_name)
            if pool:
                model_config = pool.get_model_by_name(model)
                if model_config:
                    model_tier = model_config.tier.value
        except Exception:
            pass

        # Log model selection at INFO level (user-friendly output handles display)
        logger.info(f"{log_prefix} [bold blue]🤖 Using model:[/bold blue] [cyan]{model}[/cyan] [dim](tier: {model_tier}, attempt {attempt + 1}/{max_model_attempts})[/dim]")

        try:
            # Convert the Pydantic model to JSON schema
            response_format = _pydantic_to_json_schema(response_model)

            logger.debug(f"{log_prefix} Using response format: {response_format.get('type', 'json_object')}")

            # Determine which API to call based on model name
            if model.startswith("lm-studio:"):
                response_data = _call_lm_studio_api(
                    prompt=prompt,
                    model=model,
                    response_format=response_format,
                    task_name=task_name,
                )
            else:
                response_data = _call_openrouter_api(
                    prompt=prompt,
                    model=model,
                    response_format=response_format,
                    task_name=task_name,
                )

            # Extract the generated text
            if "choices" not in response_data or len(response_data["choices"]) == 0:
                logger.error(f"{log_prefix} No choices in API response")
                _set_error("No API response", "API returned no choices in response")
                manager.mark_failure(task_name, model)
                return None

            content = response_data["choices"][0].get("message", {}).get("content", "")

            if not content:
                logger.error(f"{log_prefix} Empty content in API response")
                _set_error("Empty response", "API returned empty content")
                manager.mark_failure(task_name, model)
                return None

            # Pretty print raw response
            formatted_content = format_json_for_logging(content, max_length=2000)
            logger.info(f"{log_prefix} [bold cyan]Raw LLM response:[/bold cyan]\n{formatted_content}")

            # Clean and parse JSON
            json_str = _extract_json_from_response(content)
            formatted_json = format_json_for_logging(json_str, max_length=2000)
            logger.info(f"{log_prefix} [bold green]Extracted JSON:[/bold green]\n{formatted_json}")

            try:
                # For BatchEvaluationResult, the response is a JSON array at the root
                # We need to wrap it in {"results": [...]}
                parsed_json = json.loads(json_str)

                # Check if we got an array (expected for lab discovery)
                if isinstance(parsed_json, list):
                    # Wrap in results object
                    parsed_json = {"results": parsed_json}
                elif isinstance(parsed_json, dict):
                    # Check if it has a "results" key already
                    if "results" in parsed_json:
                        # Already in the correct format
                        pass
                    # Check for alternative key names (evaluations, items, data, websites, candidates, etc.)
                    elif "evaluations" in parsed_json:
                        parsed_json = {"results": parsed_json["evaluations"]}
                    elif "items" in parsed_json:
                        parsed_json = {"results": parsed_json["items"]}
                    elif "data" in parsed_json:
                        parsed_json = {"results": parsed_json["data"]}
                    elif "websites" in parsed_json:
                        parsed_json = {"results": parsed_json["websites"]}
                    elif "candidates" in parsed_json:
                        parsed_json = {"results": parsed_json["candidates"]}
                    # Handle case where LLM returns personnel list (for PersonnelExtractionResult)
                    elif "personnel" in parsed_json:
                        # This is valid for PersonnelExtractionResult, keep as-is
                        pass
                    # Handle case where LLM returns ResearcherFeatureExtraction (for fit scoring)
                    # Check if response contains any of the ResearcherFeatureExtraction fields
                    elif any(key in parsed_json for key in ["publications", "affiliations", "roles", "online_presence", "identity", "observed_fields", "risk_flags"]):
                        # This is valid for ResearcherFeatureExtraction, keep as-is
                        pass
                    # Handle case where LLM returns analysis wrapper
                    elif "analysis" in parsed_json:
                        # Check if analysis contains results
                        analysis = parsed_json["analysis"]
                        if isinstance(analysis, list):
                            parsed_json = {"results": analysis}
                        elif isinstance(analysis, dict) and "results" in analysis:
                            parsed_json = {"results": analysis["results"]}
                        else:
                            logger.error(f"{log_prefix} Unknown analysis structure: {type(analysis)}")
                            manager.mark_failure(task_name, model)
                            return None
                    else:
                        # Check if empty dict
                        if not parsed_json:
                            logger.error(f"{log_prefix} LLM returned empty JSON object {{}}")
                            _set_error("Empty response", "LLM returned an empty JSON object {}")
                            manager.mark_failure(task_name, model)
                            return None
                        # Assume this is a single result object, wrap it in an array
                        # Check if it looks like a valid evaluation object
                        if "url" in parsed_json and "website_type" in parsed_json:
                            parsed_json = {"results": [parsed_json]}
                        else:
                            keys_list = list(parsed_json.keys())[:5]
                            logger.error(f"{log_prefix} Unknown dict structure: {keys_list}")
                            logger.debug(f"{log_prefix} Full structure: {json.dumps(parsed_json, indent=2)[:500]}")
                            _set_error("Unknown response structure", f"Unexpected keys in response: {keys_list}")
                            manager.mark_failure(task_name, model)
                            return None
                else:
                    logger.error(f"{log_prefix} Unexpected JSON type: {type(parsed_json)}")
                    manager.mark_failure(task_name, model)
                    return None

                # Validate with Pydantic model
                result = response_model.model_validate(parsed_json)
                logger.info(f"{log_prefix} Successfully parsed LLM response")

                # Extract and calculate usage/cost
                usage_data = response_data.get("usage", {})
                if usage_data:
                    try:
                        from utils.model_pricing import get_pricing_service
                        pricing_service = get_pricing_service()

                        prompt_tokens = usage_data.get("prompt_tokens", 0)
                        completion_tokens = usage_data.get("completion_tokens", 0)
                        cached_tokens = usage_data.get("prompt_tokens_details", {}).get("cached_tokens", 0)

                        cost_breakdown = pricing_service.calculate_cost(
                            model_name=model,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                            cached_tokens=cached_tokens,
                        )

                        # Store usage and cost for retrieval
                        _set_usage_and_cost(usage=usage_data, cost=cost_breakdown)

                        logger.info(
                            f"{log_prefix} [bold magenta]💰 Token usage:[/bold magenta] "
                            f"[dim]prompt={prompt_tokens}, completion={completion_tokens}, cached={cached_tokens}[/dim] | "
                            f"[green]cost=${cost_breakdown['total_cost']:.6f}[/green]"
                        )
                    except Exception as cost_err:
                        logger.debug(f"{log_prefix} Failed to calculate cost: {cost_err}")
                        _set_usage_and_cost(usage=usage_data, cost=None)

                # Mark success
                manager.mark_success(task_name, model)
                return result

            except json.JSONDecodeError as e:
                logger.info(
                    f"{log_prefix} Failed to parse JSON from LLM response: {e}"
                )
                logger.debug(f"{log_prefix} Raw content: {content[:500]}...")
                _set_error("JSON parse error", f"Could not parse JSON: {str(e)[:100]}")
                manager.mark_failure(task_name, model)
                return None

            except ValidationError as e:
                logger.info(f"{log_prefix} Failed to validate response with Pydantic: {e}")
                logger.debug(f"{log_prefix} Parsed JSON: {json.dumps(parsed_json, indent=2)[:500]}...")
                # Extract first error for more helpful message
                first_error = str(e.errors()[0]) if e.errors() else str(e)
                _set_error("Schema validation error", f"Response doesn't match expected schema: {first_error[:150]}")
                manager.mark_failure(task_name, model)
                return None

        except LLMServiceError as e:
            error_msg = str(e)

            # Check if this is a rate limit error
            if "RATE_LIMIT:" in error_msg:
                # Rate limit already marked in _call_openrouter_api

                # In free-only mode, wait for cooldown instead of rotating
                if manager.free_only_mode:
                    logger.info(f"{log_prefix} ⚠️  Rate limit hit for {model_tier} model '{model}' (free-only mode: waiting for cooldown)...")
                    pool = manager.task_pools.get(task_name)
                    if pool:
                        # Wait for a free/local model to become available
                        waited_model = pool.wait_for_available_model_free_only()
                        if waited_model:
                            # Reset attempt counter since we waited
                            attempt = -1  # Will be incremented to 0 in next iteration
                            continue
                    logger.error(f"{log_prefix} No free models available even after waiting")
                    _set_error("Rate limit exhaustion", "All models are rate limited in free-only mode")
                    return None
                else:
                    logger.info(f"{log_prefix} ⚠️  Rate limit hit for {model_tier} model '{model}', rotating to next model...")
                    # Continue to next iteration to try a different model
                    continue

            # Check if this is a transient server error (500, 502, 503)
            elif "SERVER_ERROR:" in error_msg:
                logger.info(f"{log_prefix} ⚠️  Server error for model '{model}', trying next model...")
                # Don't mark as failure for server errors - try next model
                # Server errors are not the model's fault
                continue

            else:
                # Other LLM service error
                logger.error(f"{log_prefix} LLM service error: {e}")
                _set_error("LLM service error", str(e)[:200])
                manager.mark_failure(task_name, model)
                return None

        except Exception as e:
            logger.error(f"{log_prefix} Unexpected error in generate_json: {e}", exc_info=True)
            _set_error("Unexpected error", f"{type(e).__name__}: {str(e)[:150]}")
            manager.mark_failure(task_name, model)
            return None

    # If we exhausted all model attempts
    logger.error(f"{log_prefix} Exhausted all {max_model_attempts} model attempts, giving up")
    _set_error("Model exhaustion", f"All {max_model_attempts} model attempts failed")
    return None


# Global instance
llm_service = LLMService()
