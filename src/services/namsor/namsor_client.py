import asyncio
import logging
from typing import Any, Dict, Optional, Tuple

import requests

from shared.config import config

logger = logging.getLogger(__name__)


class NamSorClient:
    """
    Minimal async client for NamSor v2 API.

    It supports parsing names and inferring gender. Falls back gracefully if API key
    is missing or network errors occur.
    """

    def __init__(self, api_key: Optional[str] = None, timeout: float = 15.0):
        self.api_key = (
            api_key
            or config.env.__dict__.get("namsor_api_key")
            or (
                # also allow uppercase env var via os.environ used in config_manager
                None
            )
        )
        # Some setups keep it in env with uppercase key only
        if not self.api_key:
            import os

            self.api_key = os.getenv("NAMSOR_API_KEY")
        self.timeout = timeout

    async def close(self):
        return

    def _headers(self) -> Dict[str, str]:
        return {"X-API-KEY": self.api_key} if self.api_key else {}

    # ---------------------- Batch Endpoints ----------------------

    async def split_batch(self, items: Dict[str, str]) -> Dict[str, Dict[str, Any]]:
        """
        Batch split full names.
        items: {id: full_name}
        Returns: {id: {firstName, lastName, script}}
        """
        if not self.api_key or not items:
            return {}

        def _call():
            url = "https://v2.namsor.com/NamSorAPIv2/api2/json/splitBatch"
            payload = {
                "properNouns": [
                    {"id": str(k), "name": v} for k, v in items.items() if v
                ]
            }
            resp = requests.post(
                url, headers=self._headers(), json=payload, timeout=self.timeout
            )
            if resp.status_code != 200:
                return {}
            data = resp.json() or {}
            # Response may contain a list; normalize to id->result
            results = {}
            # Common pattern: results under 'personalNames' or 'properNouns' or at top-level list
            candidates = (
                data.get("properNouns") or data.get("results") or data.get("splitNames")
            )
            if isinstance(candidates, list):
                for it in candidates:
                    _id = str(it.get("id")) if isinstance(it, dict) else None
                    if not _id:
                        continue
                    results[_id] = {
                        "firstName": it.get("firstName") or it.get("givenName"),
                        "lastName": it.get("lastName") or it.get("surname"),
                        "script": it.get("script"),
                    }
                return results
            # Some APIs just echo back in 'output'
            if (
                isinstance(data, dict)
                and "output" in data
                and isinstance(data["output"], list)
            ):
                for it in data["output"]:
                    _id = str(it.get("id")) if isinstance(it, dict) else None
                    if not _id:
                        continue
                    results[_id] = {
                        "firstName": it.get("firstName") or it.get("givenName"),
                        "lastName": it.get("lastName") or it.get("surname"),
                        "script": it.get("script"),
                    }
                return results
            return {}

        try:
            return await asyncio.to_thread(_call)
        except Exception as e:
            logger.debug(f"NamSor splitBatch failed: {e}")
            return {}

    async def gender_batch(
        self, items: Dict[str, Tuple[str, str]]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Batch gender for first/last names.
        items: {id: (first, last)}
        Returns: {id: {likely_gender, score, probability}}
        """
        if not self.api_key or not items:
            return {}

        def _call():
            url = "https://v2.namsor.com/NamSorAPIv2/api2/json/genderBatch"
            payload = {
                "personalNames": [
                    {
                        "id": str(k),
                        "firstName": v[0],
                        "lastName": v[1],
                    }
                    for k, v in items.items()
                    if v and v[0] and v[1]
                ]
            }
            resp = requests.post(
                url, headers=self._headers(), json=payload, timeout=self.timeout
            )
            if resp.status_code != 200:
                return {}
            data = resp.json() or {}
            results = {}
            arr = data.get("personalNames") or data.get("results") or data.get("output")
            if isinstance(arr, list):
                for it in arr:
                    _id = str(it.get("id")) if isinstance(it, dict) else None
                    if not _id:
                        continue
                    results[_id] = {
                        "likely_gender": (
                            it.get("likelyGender") or it.get("gender") or ""
                        ).lower(),
                        "score": it.get("genderScale") or it.get("score"),
                        "probability": it.get("probabilityCalibrated"),
                    }
            return results

        try:
            return await asyncio.to_thread(_call)
        except Exception as e:
            logger.debug(f"NamSor genderBatch failed: {e}")
            return {}

    async def gender_full_batch(
        self, items: Dict[str, str]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Batch gender for full names.
        items: {id: full_name}
        Returns: {id: {likely_gender, score, probability}}
        """
        if not self.api_key or not items:
            return {}

        def _call():
            url = "https://v2.namsor.com/NamSorAPIv2/api2/json/genderFullBatch"
            payload = {
                "properNouns": [
                    {"id": str(k), "name": v} for k, v in items.items() if v
                ]
            }
            resp = requests.post(
                url, headers=self._headers(), json=payload, timeout=self.timeout
            )
            if resp.status_code != 200:
                return {}
            data = resp.json() or {}
            results = {}
            arr = data.get("properNouns") or data.get("results") or data.get("output")
            if isinstance(arr, list):
                for it in arr:
                    _id = str(it.get("id")) if isinstance(it, dict) else None
                    if not _id:
                        continue
                    results[_id] = {
                        "likely_gender": (
                            it.get("likelyGender") or it.get("gender") or ""
                        ).lower(),
                        "score": it.get("genderScale") or it.get("score"),
                        "probability": it.get("probabilityCalibrated"),
                    }
            return results

        try:
            return await asyncio.to_thread(_call)
        except Exception as e:
            logger.debug(f"NamSor genderFullBatch failed: {e}")
            return {}

    async def name_type_batch(self, items: Dict[str, str]) -> Dict[str, Dict[str, Any]]:
        """
        Batch classify proper nouns as person/organization/location.
        items: {id: name}
        Returns: {id: {nameType, score}}
        """
        if not self.api_key or not items:
            return {}

        def _call():
            url = "https://v2.namsor.com/NamSorAPIv2/api2/json/nameTypeBatch"
            payload = {
                "properNouns": [
                    {"id": str(k), "name": v} for k, v in items.items() if v
                ]
            }
            resp = requests.post(
                url, headers=self._headers(), json=payload, timeout=self.timeout
            )
            if resp.status_code != 200:
                return {}
            data = resp.json() or {}
            results = {}
            arr = data.get("properNouns") or data.get("results") or data.get("output")
            if isinstance(arr, list):
                for it in arr:
                    _id = str(it.get("id")) if isinstance(it, dict) else None
                    if not _id:
                        continue
                    results[_id] = {
                        "nameType": (
                            it.get("nameType") or it.get("likelyType") or ""
                        ).lower(),
                        "score": it.get("score"),
                    }
            return results

        try:
            return await asyncio.to_thread(_call)
        except Exception as e:
            logger.debug(f"NamSor nameTypeBatch failed: {e}")
            return {}

    async def split_name(
        self, full_name: str
    ) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """
        Use NamSor Split Name API to split a full name into first/last.
        Returns (first, last, script) if available.
        """
        if not self.api_key:
            return None, None, None

        def _call_split():
            url = f"https://v2.namsor.com/NamSorAPIv2/api2/json/split/{full_name}"
            resp = requests.get(url, headers=self._headers(), timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json() or {}
                first = data.get("firstName")
                last = data.get("lastName")
                script = data.get("script")
                return first, last, script
            return None, None, None

        try:
            first, last, script = await asyncio.to_thread(_call_split)
            if first or last:
                return first, last, script
        except Exception as e:
            logger.debug(f"NamSor split failed for '{full_name}': {e}")

        try:
            # Fallback: path style
            safe = full_name.strip().replace("/", "-")
            url = f"https://v2.namsor.com/NamSorAPIv2/api2/json/parseName/{safe}"

            def _call_parse_name():
                resp = requests.get(url, headers=self._headers(), timeout=self.timeout)
                if resp.status_code == 200:
                    data = resp.json() or {}
                    first = data.get("firstName") or data.get("givenName")
                    last = data.get("lastName") or data.get("surname")
                    return first, last, data.get("script")
                return None, None, None

            first, last, script = await asyncio.to_thread(_call_parse_name)
            if first or last:
                return first, last, script
        except Exception as e:
            logger.debug(f"NamSor parseName(path) failed for '{full_name}': {e}")

        return None, None, None

    async def infer_gender(
        self, first_name: str, last_name: str
    ) -> Optional[Dict[str, Any]]:
        """
        Infer gender from first+last name.
        Returns dict: { likely_gender, score, probability } or None.
        """
        if not self.api_key:
            return None
        try:

            def _call_gender():
                url = f"https://v2.namsor.com/NamSorAPIv2/api2/json/genderFull/{first_name}/{last_name}"
                resp = requests.get(url, headers=self._headers(), timeout=self.timeout)
                if resp.status_code == 200:
                    data = resp.json() or {}
                    out = {
                        "likely_gender": (
                            data.get("likelyGender") or data.get("gender") or ""
                        ).lower(),
                        "score": data.get("genderScale") or data.get("score"),
                        "probability": data.get("probabilityCalibrated"),
                    }
                    if out["likely_gender"] in ("male", "female", "unknown"):
                        return out
                return None

            g = await asyncio.to_thread(_call_gender)
            if g:
                return g
        except Exception as e:
            logger.debug(
                f"NamSor genderFull failed for '{first_name} {last_name}': {e}"
            )
        return None

    async def enrich(self, full_name: str) -> Dict[str, Any]:
        """
        Combined helper: parse full name and infer gender.
        Returns dict with first/last/script and gender fields.
        """
        first, last, script = await self.split_name(full_name)
        gender_info = None
        if first and last:
            gender_info = await self.infer_gender(first, last)
        elif full_name:
            # Fallback to full-name gender
            def _call_gender_full():
                url = f"https://v2.namsor.com/NamSorAPIv2/api2/json/genderFull/{full_name}"
                resp = requests.get(url, headers=self._headers(), timeout=self.timeout)
                if resp.status_code == 200:
                    data = resp.json() or {}
                    return {
                        "likely_gender": (
                            data.get("likelyGender") or data.get("gender") or ""
                        ).lower(),
                        "score": data.get("genderScale") or data.get("score"),
                        "probability": data.get("probabilityCalibrated"),
                    }
                return None

            try:
                gender_info = await asyncio.to_thread(_call_gender_full)
            except Exception as e:
                logger.debug(
                    f"NamSor genderFull(fallback) failed for '{full_name}': {e}"
                )

        return {
            "first_name": first,
            "last_name": last,
            "script": script,
            "gender": (gender_info or {}).get("likely_gender") if gender_info else None,
            "gender_score": (gender_info or {}).get("score") if gender_info else None,
            "gender_probability": (gender_info or {}).get("probability")
            if gender_info
            else None,
        }
