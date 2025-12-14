"""
Logging setup utilities for OptoLeads.

Provides consistent logging configuration across the application.
"""

import logging
import sys
import json
from typing import Optional, Any
from contextvars import ContextVar

# Context variable for correlation IDs (for tracking requests across logs)
_correlation_id: ContextVar[Optional[str]] = ContextVar('correlation_id', default=None)


def setup_logging(level: str = "INFO", format_string: Optional[str] = None, console_level: str = "WARNING", use_rich: bool = True, rich_console=None) -> None:
    """
    Configure logging for the application.

    Args:
        level: Logging level for file logging (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        format_string: Optional custom format string
        console_level: Logging level for console output (default: WARNING to show warnings and errors)
        use_rich: Use Rich formatting for beautiful console output (default: True)
        rich_console: Optional Rich Console instance to use (for compatibility with Live displays)
    """
    if format_string is None:
        format_string = "%(levelname)s:%(name)s:%(message)s"

    # Configure root logger at the specified level
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper()))

    # Remove any existing handlers
    root_logger.handlers.clear()

    # Console handler with optional Rich formatting
    if use_rich:
        try:
            from rich.logging import RichHandler
            from rich.console import Console

            # Use provided console or create new one
            if rich_console is None:
                console = Console(stderr=True, force_terminal=True)
            else:
                console = rich_console

            console_handler = RichHandler(
                console=console,
                show_time=False,
                show_path=False,
                rich_tracebacks=True,
                tracebacks_show_locals=False,
                markup=True,
                log_time_format="[%X]",
            )
            console_handler.setLevel(getattr(logging, console_level.upper()))
            # Use simple format for Rich - it adds its own styling
            console_handler.setFormatter(logging.Formatter("%(message)s"))
        except ImportError:
            # Fallback to standard handler if Rich not available
            console_handler = logging.StreamHandler(sys.stderr)
            console_handler.setLevel(getattr(logging, console_level.upper()))
            console_handler.setFormatter(logging.Formatter(format_string))
    else:
        # Standard console handler - only show CRITICAL by default
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(getattr(logging, console_level.upper()))
        console_handler.setFormatter(logging.Formatter(format_string))

    root_logger.addHandler(console_handler)


def log_with_context(logger: logging.Logger, level, message: str, **context: Any) -> None:
    """
    Log a message with additional context.

    Args:
        logger: Logger instance
        level: Log level (can be string like "debug" or int like logging.INFO)
        message: Log message
        **context: Additional context to include in the log
    """
    if context:
        context_str = " | ".join(f"{k}={v}" for k, v in context.items())
        full_message = f"{message} | {context_str}"
    else:
        full_message = message

    # Handle both string and int log levels
    if isinstance(level, int):
        # Convert logging level int to method name
        level_name = logging.getLevelName(level).lower()
    else:
        level_name = str(level).lower()

    log_method = getattr(logger, level_name)
    log_method(full_message)


def get_logger(name: str, level: str = "INFO") -> logging.Logger:
    """
    Get a logger with the specified name and level.

    Args:
        name: Logger name (usually __name__)
        level: Logging level

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))
    return logger


def set_correlation_id(correlation_id: Optional[str]) -> None:
    """
    Set the correlation ID for the current context.

    Args:
        correlation_id: Correlation ID to set
    """
    _correlation_id.set(correlation_id)


def get_correlation_id() -> Optional[str]:
    """
    Get the correlation ID for the current context.

    Returns:
        Current correlation ID or None
    """
    return _correlation_id.get()


def format_json_for_logging(data: Any, max_length: Optional[int] = None) -> str:
    """
    Format JSON data for pretty logging output.

    Args:
        data: Data to format (dict, list, or JSON string)
        max_length: Optional max length (if provided, truncates and adds ...)

    Returns:
        Pretty-printed JSON string
    """
    try:
        # If it's already a string, try to parse it
        if isinstance(data, str):
            data = json.loads(data)

        # Pretty print with indentation
        formatted = json.dumps(data, indent=2, ensure_ascii=False)

        # Truncate if needed
        if max_length and len(formatted) > max_length:
            return formatted[:max_length] + "\n  ... (truncated)"

        return formatted
    except Exception:
        # If formatting fails, return string representation
        result = str(data)
        if max_length and len(result) > max_length:
            return result[:max_length] + "..."
        return result
