"""
Markdown preprocessing utilities for personnel extraction.

Provides a light, heuristic trimmer to drop common boilerplate sections
and emphasize people-related content to reduce LLM token noise.
"""

from __future__ import annotations

import re
from typing import Iterable


_EXCLUDE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bprivacy\b", re.I),
    re.compile(r"\bterms\b", re.I),
    re.compile(r"\bcookie(s)?\b", re.I),
    re.compile(r"\baccessibility\b", re.I),
    re.compile(r"\bsite\s*map\b|\bsitemap\b", re.I),
    re.compile(r"\bnewsletter|subscribe\b", re.I),
    re.compile(r"\bpress|media\b", re.I),
    re.compile(r"\bnews\b", re.I),
    re.compile(r"\bevents?\b", re.I),
    re.compile(r"\bdonate\b", re.I),
    re.compile(r"\b(job|career)s?\b", re.I),
    re.compile(r"\bcontact\s+us\b", re.I),
    re.compile(r"^\s*©|\ball rights reserved\b", re.I),
]

_INCLUDE_SECTION_HINTS: list[re.Pattern[str]] = [
    re.compile(r"\bpeople\b", re.I),
    re.compile(r"\bteam\b", re.I),
    re.compile(r"\bmember(s)?\b", re.I),
    re.compile(r"\b(personnel|researchers?)\b", re.I),
    re.compile(r"\bfaculty|staff\b", re.I),
    re.compile(r"\b(PI|principal\s+investigator)\b", re.I),
    re.compile(r"\b(postdoc|postdoctoral)\b", re.I),
    re.compile(r"\b(ph\.?d\.?|graduate|undergraduate|student)s?\b", re.I),
    re.compile(r"\balumni\b", re.I),
]

_EXCLUDE_HEADINGS: list[re.Pattern[str]] = [
    re.compile(r"\bpublications\b", re.I),
    re.compile(r"\bcourse(s)?|teaching\b", re.I),
    re.compile(r"\boutreach|service\b", re.I),
    re.compile(r"\bresearch\b", re.I),  # generic research pages, not people lists
]


def _looks_like_heading(block: str) -> bool:
    line = block.strip().splitlines()[0] if block.strip() else ""
    if not line:
        return False
    # Markdown heading or short title-like line
    return line.startswith("#") or (len(line) < 80 and line.lower() == line.strip())


def _split_paragraphs(text: str) -> list[str]:
    # Normalize newlines, split on blank lines
    text = re.sub(r"\r\n?", "\n", text)
    paras = re.split(r"\n\s*\n", text)
    # Strip internal whitespace lines
    return [
        "\n".join([ln.strip() for ln in p.splitlines() if ln.strip()])
        for p in paras
        if p and p.strip()
    ]


def _any(patterns: Iterable[re.Pattern[str]], text: str) -> bool:
    return any(p.search(text) for p in patterns)


def trim_personnel_markdown(markdown: str, max_chars: int = 20000) -> str:
    """Trim obvious boilerplate and keep people-related sections.

    Heuristics:
    - Drop paragraphs dominated by nav/footers/legal/news/job/contact boilerplate.
    - Prefer paragraphs inside or near people-related headings.
    - Stop selecting when a clear non-people heading is encountered.
    - Keep overall size under max_chars.
    """
    if not markdown or not markdown.strip():
        return markdown

    paras = _split_paragraphs(markdown)
    selected: list[str] = []

    in_people_block = False
    for p in paras:
        low = p.lower()
        if _any(_EXCLUDE_PATTERNS, low):
            continue

        if _looks_like_heading(p) and _any(_EXCLUDE_HEADINGS, low):
            in_people_block = False
            continue

        # Enter people block if hints found
        if _any(_INCLUDE_SECTION_HINTS, low):
            in_people_block = True

        # Keep paragraph if inside people block or has strong person cues
        if in_people_block or re.search(
            r"\b(dr\.?|prof(\.|essor)|postdoc|ph\.?d\.?|student|lab|department|institute|university|email|@)\b",
            low,
        ):
            selected.append(p)

        # Respect size cap
        if sum(len(s) for s in selected) > max_chars:
            break

    # Fallback: if nothing selected, return compacted original up to limit
    if not selected:
        compact = re.sub(r"\s+", " ", markdown).strip()
        return compact[:max_chars]

    return "\n\n".join(selected)[:max_chars]
