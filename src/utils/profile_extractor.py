"""
Stub profile extractor to avoid import errors.

`extract_profiles_from_researcher_websites` is referenced by the CLI but the
full implementation may not yet be present. This stub returns a shaped result
and logs a notice so that the CLI continues to work gracefully.
"""

from typing import Dict
import logging


logger = logging.getLogger(__name__)


def extract_profiles_from_researcher_websites(
    batch_size: int = 20,
    max_researchers: int = 0,
    status_filter: str = "pending",
    parallel: bool = True,
    max_workers: int = 0,
    page_timeout: int = 30,
) -> Dict[str, int]:
    logger.info(
        "Profile extractor stub: no-op. Replace with real implementation when ready."
    )
    return {
        "pages_processed": 0,
        "profiles_extracted": 0,
        "failed": 0,
        "duration_ms": 0,
    }
