"""
Shared utilities and helpers for OptoLeads.

This package contains common functionality used across the application.
"""

# Import commonly used items for convenience
from .logging_setup import (
    setup_logging,
    log_with_context,
    get_logger,
    set_correlation_id,
    get_correlation_id,
)
from .performance_monitor import timer, measure_time
from .user_friendly_output import (
    ProgressTracker,
    print_success,
    print_error,
    print_warning,
    print_info,
)
from .llm_service import llm_service
from . import pydantic_models

__all__ = [
    # Logging
    'setup_logging',
    'log_with_context',
    'get_logger',
    'set_correlation_id',
    'get_correlation_id',
    # Performance
    'timer',
    'measure_time',
    # Output
    'ProgressTracker',
    'print_success',
    'print_error',
    'print_warning',
    'print_info',
    # LLM
    'llm_service',
    # Models
    'pydantic_models',
]
