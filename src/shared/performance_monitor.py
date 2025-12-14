"""
Performance monitoring utilities for OptoLeads.

Provides timing decorators and performance tracking.
"""

import time
import logging
from functools import wraps
from typing import Callable, Any


logger = logging.getLogger(__name__)


def timer(func: Callable) -> Callable:
    """
    Decorator to time function execution.

    Args:
        func: Function to time

    Returns:
        Wrapped function that logs execution time
    """
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        start_time = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start_time
        logger.debug(f"{func.__name__} took {elapsed:.2f}s")
        return result
    return wrapper


def measure_time(label: str = "Operation"):
    """
    Context manager for timing code blocks.

    Usage:
        with measure_time("Database query"):
            # code to time
            pass
    """
    class TimeContext:
        def __enter__(self):
            self.start = time.time()
            return self

        def __exit__(self, *args):
            elapsed = time.time() - self.start
            logger.debug(f"{label} took {elapsed:.2f}s")

    return TimeContext()
