"""
Prefect tasks for LLM operations.

Provides cached, retryable LLM calls with automatic cost tracking and rate limiting.
"""

from typing import Optional, Dict, Any
from datetime import timedelta
from utils.llm_client import LLMClient, LLMProvider
from utils.llm_cost_tracker import get_cost_tracker
from utils.llm_controller import get_llm_controller
from shared.config import config
import logging

logger = logging.getLogger(__name__)

# Get default LLM provider from config
DEFAULT_LLM_PROVIDER = config.llm.llm_provider


def call_llm_task(
    prompt: str,
    provider: Optional[LLMProvider] = None,
    model: Optional[str] = None,
    system: Optional[str] = None,
    temperature: float = 0.7,
    context: Optional[str] = None,
    **kwargs
) -> str:
    """
    Call LLM with rate limiting, budget checks, and cost tracking.

    Args:
        prompt: User prompt
        provider: LLM provider (gemini, openrouter, lm_studio) - defaults to config.llm.llm_provider
        model: Model name (optional, uses default if None)
        system: System message (optional)
        temperature: Sampling temperature (0-1)
        context: Context label for cost tracking (e.g., "article_evaluation")
        **kwargs: Additional provider-specific parameters

    Returns:
        Generated text response

    Raises:
        CostBudgetExceededError: If cost budget is exceeded (when hard limit enabled)

    Example:
        ... def my_flow():
        ...     response = call_llm_task(
        ...         "What is optogenetics?",
        ...         context="article_evaluation"
        ...     )
        ...     return response
    """
    # Use configured provider if not specified
    if provider is None:
        provider = DEFAULT_LLM_PROVIDER

    controller = get_llm_controller()

    # Check budget before making call
    # Estimate: average ~$0.001 per call (will be refined with actual cost)
    controller.check_budget(estimated_cost=0.001)

    # Acquire rate limit slot
    with controller.acquire_slot(provider):
        # Create LLM client
        client = LLMClient(provider=provider, model=model)

        # Get response with metadata
        result = client.call_with_metadata(
            prompt=prompt,
            system=system,
            temperature=temperature,
            **kwargs
        )

        # Track cost in legacy tracker
        tracker = get_cost_tracker()
        cost_info = tracker.track_call(
            provider=result["provider"],
            model=result["model"],
            input_text=result["input_text"],
            output_text=result["output_text"],
            context=context,
            metadata={
                "temperature": temperature,
                "timestamp": result["timestamp"].isoformat(),
            }
        )

        # Track cost in controller for budget management
        # Extract actual cost from cost_info if available
        actual_cost = cost_info.get("total_cost", 0.001) if isinstance(cost_info, dict) else 0.001
        controller.track_cost(
            provider=result["provider"],
            model=result["model"],
            cost=actual_cost,
            context=context
        )

        logger.debug(f"LLM call completed: provider={provider}, cost=${actual_cost:.4f}")

    return result["text"]


def call_llm_with_metadata_task(
    prompt: str,
    provider: Optional[LLMProvider] = None,
    model: Optional[str] = None,
    system: Optional[str] = None,
    temperature: float = 0.7,
    context: Optional[str] = None,
    track_cost: bool = True,
    **kwargs
) -> Dict[str, Any]:
    """
    Call LLM and return response with full metadata, rate limited.

    Args:
        prompt: User prompt
        provider: LLM provider - defaults to config.llm.llm_provider
        model: Model name (optional)
        system: System message (optional)
        temperature: Sampling temperature
        context: Context label for cost tracking
        track_cost: Whether to track cost to MongoDB
        **kwargs: Additional parameters

    Returns:
        Dict with 'text', 'provider', 'model', 'timestamp', etc.

    Raises:
        CostBudgetExceededError: If cost budget is exceeded

    Example:
        ... def my_flow():
        ...     result = call_llm_with_metadata_task(
        ...         "Explain optogenetics",
        ...         context="article_evaluation"
        ...     )
        ...     print(f"Used model: {result['model']}")
        ...     return result['text']
    """
    # Use configured provider if not specified
    if provider is None:
        provider = DEFAULT_LLM_PROVIDER

    controller = get_llm_controller()
    controller.check_budget(estimated_cost=0.001)

    with controller.acquire_slot(provider):
        # Create LLM client
        client = LLMClient(provider=provider, model=model)

        # Get response with metadata
        result = client.call_with_metadata(
            prompt=prompt,
            system=system,
            temperature=temperature,
            **kwargs
        )

        # Track cost if requested
        if track_cost:
            tracker = get_cost_tracker()
            cost_info = tracker.track_call(
                provider=result["provider"],
                model=result["model"],
                input_text=result["input_text"],
                output_text=result["output_text"],
                context=context,
                metadata={
                    "temperature": temperature,
                    "timestamp": result["timestamp"].isoformat(),
                }
            )

            # Track in controller
            actual_cost = cost_info.get("total_cost", 0.001) if isinstance(cost_info, dict) else 0.001
            controller.track_cost(
                provider=result["provider"],
                model=result["model"],
                cost=actual_cost,
                context=context
            )

    return result


def batch_call_llm_task(
    prompts: list[str],
    provider: Optional[LLMProvider] = None,
    model: Optional[str] = None,
    system: Optional[str] = None,
    temperature: float = 0.7,
    context: Optional[str] = None,
    **kwargs
) -> list[str]:
    """
    Call LLM for multiple prompts in batch.

    Args:
        prompts: List of prompts
        provider: LLM provider - defaults to config.llm.llm_provider
        model: Model name (optional)
        system: System message (optional)
        temperature: Sampling temperature
        context: Context label for cost tracking
        **kwargs: Additional parameters

    Returns:
        List of generated responses

    Example:
        ... def evaluate_articles():
        ...     prompts = [f"Evaluate: {article}" for article in articles]
        ...     responses = batch_call_llm_task(
        ...         prompts,
        ...         context="article_evaluation"
        ...     )
        ...     return responses
    """
    # Use configured provider if not specified
    if provider is None:
        provider = DEFAULT_LLM_PROVIDER

    client = LLMClient(provider=provider, model=model)
    tracker = get_cost_tracker() if context else None

    responses = []
    for prompt in prompts:
        result = client.call_with_metadata(
            prompt=prompt,
            system=system,
            temperature=temperature,
            **kwargs
        )

        responses.append(result["text"])

        # Track cost
        if tracker:
            tracker.track_call(
                provider=result["provider"],
                model=result["model"],
                input_text=result["input_text"],
                output_text=result["output_text"],
                context=context,
            )

    return responses


def generate_json_task(
    prompt: str,
    response_model: type,
    task_name: str = "llm_task",
) -> Optional[Any]:
    """
    Generate structured JSON response using Pydantic model validation.

    This task wraps the legacy llm_service.generate_json function for use
    in Prefect flows while maintaining backward compatibility.

    Args:
        prompt: The prompt to send to the LLM
        response_model: Pydantic model class for response validation
        task_name: Name of the task for logging/tracking

    Returns:
        Instance of response_model if successful, None otherwise

    Example:
        >>> from prompts.person_summary import PersonSummary
        ... def summarize_person():
        ...     result = generate_json_task(
        ...         prompt="Generate summary for...",
        ...         response_model=PersonSummary,
        ...         task_name="person_summary"
        ...     )
        ...     return result.summary if result else None
    """
    from shared.llm_service import generate_json

    # Call the legacy generate_json function
    # Note: We use 'prompt' instead of 'prompt_text' to match the new signature
    result = generate_json(
        prompt=prompt,
        response_model=response_model,
        task_name=task_name,
    )

    return result
