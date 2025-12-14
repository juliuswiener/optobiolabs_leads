"""
OpenRouter usage reporting commands.

Aggregates LLM usage events stored in MongoDB and prints totals
for today, this week, and this month with optional per-model breakdown.
"""

from __future__ import annotations

import datetime as dt
from typing import Dict, Any

import typer

from shared.mongo_handler import get_llm_usage_collection


def _utc_now() -> dt.datetime:
    return dt.datetime.utcnow().replace(tzinfo=None)


def _period_bounds(kind: str) -> tuple[dt.datetime | None, dt.datetime | None]:
    now = _utc_now()
    if kind == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return start, now
    if kind == "week":
        # Last 7 days inclusive
        start = now - dt.timedelta(days=7)
        return start, now
    if kind == "month":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return start, now
    # all-time
    return None, now


def _aggregate(
    provider: str, start: dt.datetime | None, end: dt.datetime | None, per_model: bool
) -> Dict[str, Any]:
    coll = get_llm_usage_collection()
    query: Dict[str, Any] = {"provider": provider}
    if start is not None or end is not None:
        rng: Dict[str, Any] = {}
        if start is not None:
            rng["$gte"] = start
        if end is not None:
            rng["$lte"] = end
        query["timestamp"] = rng

    fields = [
        "cost",
        "prompt_tokens",
        "completion_tokens",
        "reasoning_tokens",
        "cached_tokens",
    ]
    totals = {k: 0.0 for k in fields}
    models: Dict[str, Dict[str, float]] = {}
    try:
        cur = coll.find(query)
        for doc in cur:
            model = doc.get("model") or "unknown"
            for k in fields:
                v = doc.get(k)
                if v is None:
                    continue
                if k.endswith("tokens"):
                    v = float(v)
                totals[k] = float(totals.get(k, 0.0)) + float(v)
                if per_model:
                    row = models.setdefault(model, {kk: 0.0 for kk in fields})
                    row[k] = float(row.get(k, 0.0)) + float(v)
    except Exception:
        pass
    return {"totals": totals, "per_model": models}


def _print_section(title: str) -> None:
    typer.echo(title)
    typer.echo("-" * len(title))


def _print_totals(totals: Dict[str, float]) -> None:
    typer.echo(
        "  cost=$%0.4f, prompt=%d, completion=%d, reasoning=%d, cached=%d"
        % (
            totals.get("cost", 0.0),
            int(totals.get("prompt_tokens", 0.0)),
            int(totals.get("completion_tokens", 0.0)),
            int(totals.get("reasoning_tokens", 0.0)),
            int(totals.get("cached_tokens", 0.0)),
        )
    )


def _print_models(models: Dict[str, Dict[str, float]]) -> None:
    if not models:
        return
    typer.echo("  per-model:")
    for model, row in sorted(models.items(), key=lambda kv: kv[0]):
        typer.echo(
            f"    {model}: cost=$%0.4f, prompt=%d, completion=%d, reasoning=%d, cached=%d"
            % (
                row.get("cost", 0.0),
                int(row.get("prompt_tokens", 0.0)),
                int(row.get("completion_tokens", 0.0)),
                int(row.get("reasoning_tokens", 0.0)),
                int(row.get("cached_tokens", 0.0)),
            )
        )


def openrouter_usage(
    provider: str = typer.Option(
        "openrouter", help="LLM provider to report (openrouter)"
    ),
    per_model: bool = typer.Option(True, help="Show per-model breakdown"),
) -> None:
    """Show OpenRouter spend and token usage for today, this week, and this month."""
    # Today
    start, end = _period_bounds("today")
    res = _aggregate(provider, start, end, per_model)
    _print_section("Today")
    _print_totals(res["totals"])  # type: ignore[index]
    if per_model:
        _print_models(res["per_model"])  # type: ignore[index]

    # Week
    start, end = _period_bounds("week")
    res = _aggregate(provider, start, end, per_model)
    _print_section("Last 7 days")
    _print_totals(res["totals"])  # type: ignore[index]
    if per_model:
        _print_models(res["per_model"])  # type: ignore[index]

    # Month
    start, end = _period_bounds("month")
    res = _aggregate(provider, start, end, per_model)
    _print_section("This month")
    _print_totals(res["totals"])  # type: ignore[index]
    if per_model:
        _print_models(res["per_model"])  # type: ignore[index]
