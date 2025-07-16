import json
import logging
import os  # For creating log directory
import sys
import time
import uuid
from contextvars import ContextVar
from typing import Any, Dict, Optional

# Context variable for correlation IDs
correlation_id: ContextVar[Optional[str]] = ContextVar("correlation_id", default=None)


class StructuredFormatter(logging.Formatter):
    """Structured logging formatter with correlation IDs and timing"""

    def format(self, record):
        # Get or generate correlation ID
        corr_id = correlation_id.get()
        if not corr_id:
            corr_id = str(uuid.uuid4())[:8]
            correlation_id.set(corr_id)

        # Base structured log entry
        log_entry = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "module": record.filename,
            "line": record.lineno,
            "correlation_id": corr_id,
            "message": record.getMessage(),
        }

        # Add extra fields if present
        if hasattr(record, "task_id"):
            log_entry["task_id"] = record.task_id
        if hasattr(record, "duration"):
            log_entry["duration_ms"] = record.duration
        if hasattr(record, "operation"):
            log_entry["operation"] = record.operation
        if hasattr(record, "count"):
            log_entry["count"] = record.count
        if hasattr(record, "error_context"):
            log_entry["error_context"] = record.error_context

        # Add exception info if present
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry, default=str, ensure_ascii=False)


class HumanReadableFormatter(logging.Formatter):
    """Human-readable formatter with correlation IDs"""

    def format(self, record):
        # Get or generate correlation ID
        corr_id = correlation_id.get()
        if not corr_id:
            corr_id = str(uuid.uuid4())[:8]
            correlation_id.set(corr_id)

        # Format base message
        base_msg = super().format(record)

        # Add correlation ID and extra context
        extra_info = []
        extra_info.append(f"corr_id={corr_id}")

        if hasattr(record, "task_id"):
            extra_info.append(f"task_id={record.task_id}")
        if hasattr(record, "duration"):
            extra_info.append(f"duration={record.duration}ms")
        if hasattr(record, "operation"):
            extra_info.append(f"op={record.operation}")
        if hasattr(record, "count"):
            extra_info.append(f"count={record.count}")

        if extra_info:
            return f"{base_msg} [{' '.join(extra_info)}]"
        return base_msg


def setup_logging(
    level=logging.INFO, log_file: Optional[str] = None, structured: bool = False
):
    """
    Setup logging with enhanced formatting and correlation IDs

    Args:
        level: Logging level
        log_file: Optional log file path
        structured: Whether to use structured JSON logging
    """
    # Choose formatter based on structured flag
    if structured:
        formatter = StructuredFormatter(datefmt="%Y-%m-%d %H:%M:%S")
    else:
        formatter = HumanReadableFormatter(
            "%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    handlers = []

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    handlers.append(console_handler)

    # File handler if specified
    if log_file:
        try:
            log_dir = os.path.dirname(log_file)
            if log_dir and not os.path.exists(log_dir):
                os.makedirs(log_dir, exist_ok=True)
            file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
            file_handler.setFormatter(formatter)
            handlers.append(file_handler)
        except Exception as e:
            print(
                f"Warning: Could not open or create log file {log_file}: {e}",
                file=sys.stderr,
            )

    # Configure root logger
    logging.basicConfig(
        level=level,
        handlers=handlers,
        force=True,  # Override any existing configuration
    )

    # Configure third-party loggers to suppress debug noise
    logging.getLogger("requests").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("playwright").setLevel(logging.INFO)
    logging.getLogger("googleapiclient.discovery_cache").setLevel(logging.ERROR)
    logging.getLogger("tenacity.retry").setLevel(logging.INFO)

    # Suppress pymongo DEBUG logging (connection, command, topology messages)
    logging.getLogger("pymongo").setLevel(logging.WARNING)
    logging.getLogger("pymongo.command").setLevel(logging.WARNING)
    logging.getLogger("pymongo.connection").setLevel(logging.WARNING)
    logging.getLogger("pymongo.topology").setLevel(logging.WARNING)
    logging.getLogger("pymongo.serverSelection").setLevel(logging.WARNING)
    logging.getLogger("pymongo.server").setLevel(logging.WARNING)
    logging.getLogger("pymongo.network").setLevel(logging.WARNING)

    # Suppress httpcore DEBUG logging
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("httpcore.connection").setLevel(logging.WARNING)
    logging.getLogger("httpcore.http11").setLevel(logging.WARNING)
    logging.getLogger("httpcore.http2").setLevel(logging.WARNING)

    # Suppress additional third-party library noise
    logging.getLogger("httpx").setLevel(logging.WARNING)  # HTTP client messages
    logging.getLogger("google_genai").setLevel(
        logging.WARNING
    )  # Google AI API messages
    logging.getLogger("google_genai.models").setLevel(
        logging.WARNING
    )  # AFC and remote call messages
    logging.getLogger("google.generativeai").setLevel(
        logging.WARNING
    )  # Alternative Google AI logger
    logging.getLogger("google.ai.generativelanguage").setLevel(
        logging.WARNING
    )  # Google AI service messages


def set_correlation_id(corr_id: str):
    """Set correlation ID for current context"""
    correlation_id.set(corr_id)


def get_correlation_id() -> Optional[str]:
    """Get current correlation ID"""
    return correlation_id.get()


def log_with_context(logger: logging.Logger, level: int, message: str, **context):
    """Log message with additional context"""
    # Create a custom log record with extra attributes
    extra = {}
    if "task_id" in context:
        extra["task_id"] = context["task_id"]
    if "duration" in context:
        extra["duration"] = context["duration"]
    if "operation" in context:
        extra["operation"] = context["operation"]
    if "count" in context:
        extra["count"] = context["count"]
    if "error_context" in context:
        extra["error_context"] = context["error_context"]

    logger.log(level, message, extra=extra)


def log_timing(func):
    """Decorator to log function execution time"""

    def wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = func(*args, **kwargs)
            duration = int((time.time() - start_time) * 1000)
            logger = logging.getLogger(func.__module__)
            log_with_context(
                logger,
                logging.INFO,
                f"Function {func.__name__} completed successfully",
                operation=func.__name__,
                duration=duration,
            )
            return result
        except Exception as e:
            duration = int((time.time() - start_time) * 1000)
            logger = logging.getLogger(func.__module__)
            log_with_context(
                logger,
                logging.ERROR,
                f"Function {func.__name__} failed: {str(e)}",
                operation=func.__name__,
                duration=duration,
                error_context=str(e),
            )
            raise

    return wrapper
