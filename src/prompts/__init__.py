"""
Prompts package for OptoLeads.

Contains LLM prompts for various operations.
"""

from .article_evaluation import *
from .fit_scoring import *

__all__ = [
    'FIT_SCORING_PROMPT',
    'get_fit_scoring_prompt',
]
