"""
User-friendly output utilities for OptoLeads.

Provides progress tracking and formatted console output.
"""

import sys
from typing import Optional
from datetime import datetime


class ProgressTracker:
    """
    Simple progress tracker for console output.
    """

    def __init__(self, total: Optional[int] = None, description: str = "Progress"):
        """
        Initialize progress tracker.

        Args:
            total: Total number of items (None for indeterminate)
            description: Description of the task
        """
        self.total = total
        self.description = description
        self.current = 0
        self.start_time = datetime.now()

    def update(self, amount: int = 1, **kwargs) -> None:
        """
        Update progress.

        Args:
            amount: Amount to increment by
            **kwargs: Additional context (e.g., status, item_name)
        """
        self.current += amount
        self._print_progress(**kwargs)

    def _print_progress(self, **kwargs) -> None:
        """Print progress to console."""
        if self.total:
            percentage = (self.current / self.total) * 100
            msg = f"{self.description}: {self.current}/{self.total} ({percentage:.1f}%)"
        else:
            msg = f"{self.description}: {self.current}"

        if kwargs:
            context = " | ".join(f"{k}={v}" for k, v in kwargs.items())
            msg = f"{msg} | {context}"

        print(msg, file=sys.stderr)

    def close(self) -> None:
        """Mark progress as complete."""
        elapsed = (datetime.now() - self.start_time).total_seconds()
        print(f"{self.description}: Complete ({self.current} items, {elapsed:.1f}s)", file=sys.stderr)


def print_success(message: str) -> None:
    """Print success message."""
    print(f"✅ {message}")


def print_error(message: str) -> None:
    """Print error message."""
    print(f"❌ {message}", file=sys.stderr)


def print_warning(message: str) -> None:
    """Print warning message."""
    print(f"⚠️  {message}", file=sys.stderr)


def print_info(message: str) -> None:
    """Print info message."""
    print(f"ℹ️  {message}")
