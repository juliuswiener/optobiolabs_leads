"""
OpenRouter debug test command.

Sends a minimal structured-output request to OpenRouter and prints a
sanitized HTTP transcript (request + response) via the logger.
"""

from __future__ import annotations

import typer
from pydantic import BaseModel

from shared.config import config
from shared.llm_service import generate_json
from shared.logging_setup import setup_logging


class DebugResponse(BaseModel):
    text: str


def openrouter_test_call(
    prompt: str = typer.Option(..., "--prompt", "-p", help="Prompt text to send"),
    provider: str = typer.Option(
        "openrouter",
        "--provider",
        help="Provider override: openrouter|openrouter-free|ollama|gemini",
    ),
    include_prompt: bool = typer.Option(
        False, "--include-prompt", help="Include full prompt/messages in debug logs"
    ),
    max_chars: int = typer.Option(
        2000, "--max-chars", help="Max characters to show in debug logs"
    ),
) -> None:
    """Perform a single OpenRouter call and print HTTP transcript in logs."""
    llm = config.app.llm
    # Save current settings
    old_provider = getattr(llm, "llm_provider", None)
    old_dbg = getattr(llm, "openrouter_debug_http", False)
    old_inc = getattr(llm, "openrouter_debug_include_prompt", False)
    old_lim = int(getattr(llm, "openrouter_debug_max_body_chars", 1200))

    try:
        # Ensure logs are visible at DEBUG level and human-readable
        setup_logging(level=10, structured=False)
        # Apply debug overrides for this call
        llm.llm_provider = provider
        llm.openrouter_debug_http = True
        llm.openrouter_debug_include_prompt = bool(include_prompt)
        llm.openrouter_debug_max_body_chars = int(max_chars)

        # Ask the model to echo a short message in the JSON field
        # The schema will be enforced by our structured-output request.
        result = generate_json(prompt, DebugResponse, task_name="openrouter_debug")
        if result is None:
            typer.echo("No result parsed. Check logs for HTTP transcript and errors.")
        else:
            typer.echo(f"Parsed JSON: {result.json()}")
    finally:
        # Restore settings
        llm.llm_provider = old_provider
        llm.openrouter_debug_http = old_dbg
        llm.openrouter_debug_include_prompt = old_inc
        llm.openrouter_debug_max_body_chars = old_lim
