"""
Social link normalization helpers.

Canonicalizes Twitter/LinkedIn short forms and ensures absolute URLs.
"""

from __future__ import annotations

import re
from typing import Dict, List


_TWITTER_HOSTS = ("twitter.com", "www.twitter.com", "x.com", "www.x.com")
_LINKEDIN_HOSTS = ("linkedin.com", "www.linkedin.com")


def _norm_handle(handle: str) -> str:
    h = handle.strip()
    if h.startswith("@"):  # @user -> user
        h = h[1:]
    return h.strip("/")


def _ensure_abs(url: str, default_scheme: str = "https") -> str:
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        return url
    # Protocol-relative or bare host/path
    if url.startswith("//"):
        return f"{default_scheme}:{url}"
    return f"{default_scheme}://{url.lstrip('/')}"


def canonicalize_social_links_list(items: List[Dict]) -> List[Dict]:
    """Normalize a list of social links in-place-like and return a new list.

    - Convert twitter/X handles to https://twitter.com/<handle>
    - Convert linkedin short forms to https://www.linkedin.com/in/<slug>
    - Ensure absolute URLs with https scheme
    - Deduplicate by (platform_lower, url_lower)
    """
    out: List[Dict] = []
    seen = set()
    for it in items or []:
        if not isinstance(it, dict):
            continue
        platform = str(it.get("platform") or "").strip()
        url = str(it.get("url") or "").strip()

        # Infer platform if not provided
        low = url.lower()
        if not platform:
            if any(h in low for h in _TWITTER_HOSTS) or low.startswith("@"):
                platform = "Twitter"
            elif any(h in low for h in _LINKEDIN_HOSTS) or low.startswith("/in/"):
                platform = "LinkedIn"

        # Twitter/X normalization
        if platform.lower() in ("twitter", "x"):
            if low.startswith("@"):
                url = f"https://twitter.com/{_norm_handle(url)}"
            elif any(h in low for h in _TWITTER_HOSTS):
                # ensure canonical host
                m = re.search(r"/(?:@)?([A-Za-z0-9_\.]+)/?$", url)
                slug = (
                    _norm_handle(m.group(1)) if m else _norm_handle(url.split("/")[-1])
                )
                url = f"https://twitter.com/{slug}"
            else:
                # bare handle
                url = f"https://twitter.com/{_norm_handle(url)}"

        # LinkedIn normalization
        if platform.lower() == "linkedin":
            if low.startswith("/in/"):
                url = f"https://www.linkedin.com{url}"
            elif any(h in low for h in _LINKEDIN_HOSTS) and "/in/" in low:
                m = re.search(r"/in/([A-Za-z0-9\-_%]+)/?", url, re.I)
                slug = m.group(1) if m else url.split("/in/")[-1]
                url = f"https://www.linkedin.com/in/{slug.strip('/')}"
            elif not low:
                # skip empty
                continue
            else:
                # treat as slug/handle
                slug = _norm_handle(url)
                url = f"https://www.linkedin.com/in/{slug}"

        # Ensure absolute URL for anything else
        url = _ensure_abs(url)

        key = (platform.lower(), url.lower())
        if key in seen:
            continue
        seen.add(key)
        out.append({"platform": platform or "", "url": url})
    return out
