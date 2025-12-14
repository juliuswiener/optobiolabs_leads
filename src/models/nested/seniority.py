"""Seniority classification for leads."""

from enum import Enum


class Seniority(str, Enum):
    """Seniority level for research leads."""

    DECISION_MAKER = "decision_maker"
    SENIOR_INFLUENCER = "senior_influencer"
    JUNIOR_INFLUENCER = "junior_influencer"
    UNKNOWN = "unknown"
