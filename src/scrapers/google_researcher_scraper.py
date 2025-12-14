"""
Scraper for finding researcher lab websites using Google Custom Search and LLM validation.
"""

import logging
import threading
import time
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError as GoogleHttpError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.console import Group

# Optional fuzzy matching dependency; provide a fallback for import-time safety
try:
    from fuzzywuzzy import fuzz  # type: ignore
except Exception:  # pragma: no cover - fallback using difflib
    from difflib import SequenceMatcher

    class _Fuzz:
        @staticmethod
        def partial_ratio(a: str, b: str) -> int:
            return int(SequenceMatcher(None, a, b).ratio() * 100)

    fuzz = _Fuzz()  # type: ignore

from shared import llm_service, mongo_handler
from shared.config import config
from scrapers.scraper_base import ScraperBase

# Optional Tavily dependency; make import safe at import-time
try:
    from tavily import TavilyClient  # type: ignore
except Exception:  # pragma: no cover - provide stub
    TavilyClient = None  # type: ignore

logger = logging.getLogger(__name__)

# Rate limit backoff configuration for lab website discovery
RATE_LIMIT_INITIAL_WAIT = 30  # seconds
RATE_LIMIT_MAX_WAIT = 300  # 5 minutes
RATE_LIMIT_MAX_RETRIES = 5


class DiscoveryStats:
    """Thread-safe statistics tracker for discovery process."""

    def __init__(self):
        self.lock = threading.Lock()
        self.researchers_skipped = 0
        self.domains_blocked = 0
        self.errors_occurred = 0
        self.lab_urls_found = 0
        self.no_urls_found = 0
        self.already_processed_cached = 0
        self.search_queries_made = 0
        self.llm_calls_made = 0
        self.current_researcher = ""
        self.researchers_completed = 0
        self.total_researchers = 0
        self.total_cost = 0.0
        self.total_tokens = 0

    def increment(self, field: str, amount: int = 1):
        with self.lock:
            setattr(self, field, getattr(self, field) + amount)

    def set_current(self, name: str):
        with self.lock:
            self.current_researcher = name

    def get_stats(self) -> Dict[str, Any]:
        with self.lock:
            return {
                "researchers_skipped": self.researchers_skipped,
                "domains_blocked": self.domains_blocked,
                "errors_occurred": self.errors_occurred,
                "lab_urls_found": self.lab_urls_found,
                "no_urls_found": self.no_urls_found,
                "already_processed_cached": self.already_processed_cached,
                "search_queries_made": self.search_queries_made,
                "llm_calls_made": self.llm_calls_made,
                "current_researcher": self.current_researcher,
                "researchers_completed": self.researchers_completed,
                "total_researchers": self.total_researchers,
                "total_cost": self.total_cost,
                "total_tokens": self.total_tokens,
            }


def create_stats_display(stats: Dict[str, Any], progress_bar) -> Group:
    """Create a rich display with statistics and progress."""
    # Statistics table
    stats_table = Table(show_header=False, box=None, padding=(0, 2))
    stats_table.add_column("Metric", style="cyan", width=30)
    stats_table.add_column("Value", style="bold", justify="right")

    stats_table.add_row("Lab URLs Found", f"[green]{stats['lab_urls_found']}[/green]")
    stats_table.add_row("No URLs Found", f"[yellow]{stats['no_urls_found']}[/yellow]")
    stats_table.add_row(
        "Already Processed (Cached)", f"[blue]{stats['already_processed_cached']}[/blue]"
    )
    stats_table.add_row("Researchers Skipped", f"[dim]{stats['researchers_skipped']}[/dim]")
    stats_table.add_row("Domains Blocked", f"[red]{stats['domains_blocked']}[/red]")
    stats_table.add_row("Errors Occurred", f"[red bold]{stats['errors_occurred']}[/red bold]")
    stats_table.add_row("Search Queries Made", f"[dim]{stats['search_queries_made']}[/dim]")
    stats_table.add_row("LLM Calls Made", f"[magenta]{stats['llm_calls_made']}[/magenta]")

    # Current researcher panel
    current = stats.get("current_researcher", "Initializing...")
    current_panel = Panel(
        f"[bold cyan]{current}[/bold cyan]",
        title="Currently Processing",
        border_style="cyan",
        padding=(0, 2),
    )

    # Combine into a group
    return Group(current_panel, stats_table, progress_bar)


# --- Domain Blocklist ---
# Domains that are almost never a primary lab website.
DOMAIN_BLOCKLIST = [
    # Publications & Preprints
    "pmc.ncbi.nlm.nih.gov",
    "sciencedirect.com",
    "onlinelibrary.wiley.com",
    "pubs.acs.org",
    "journals.plos.org",
    "frontiersin.org",
    "biorxiv.org",
    "medrxiv.org",
    "arxiv.org",
    "ui.adsabs.harvard.edu",
    # Profile Aggregators
    "scholar.google.com",
    "researchgate.net",
    "orcid.org",
    # Social Media & General Purpose
    "facebook.com",
    "twitter.com",
    "linkedin.com",
    "wikipedia.org",
    "amazon.com",
    "github.com",
]

# Helper functions moved from the deleted pipeline script


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type(GoogleHttpError),
    reraise=True,
)
def search_google_cse(query: str, num_results: int = 5) -> List[Dict[str, str]]:
    """Performs a Google Custom Search Engine query with timeout."""
    import socket
    import http.client

    if not config.env.google_api_key or not config.env.google_cse_id:
        logger.error("Google API Key or CSE ID not configured.")
        return []

    # Set socket timeout to prevent hanging (15 seconds)
    original_timeout = socket.getdefaulttimeout()
    try:
        socket.setdefaulttimeout(15)

        service = build(
            "customsearch",
            "v1",
            developerKey=config.env.google_api_key,
            cache_discovery=False,
        )
        res = (
            service.cse()
            .list(q=query, cx=config.env.google_cse_id, num=num_results)
            .execute()
        )
        results_list = [
            {
                "link": item.get("link"),
                "title": item.get("title"),
                "snippet": item.get("snippet"),
            }
            for item in res.get("items", [])
            if item.get("link")
        ]
        logger.debug(
            f"Google CSE returned {len(results_list)} results for query '{query}'."
        )
        return results_list
    except (socket.timeout, http.client.HTTPException) as e:
        logger.error(f"Google CSE timeout/error for query '{query}': {e}")
        return []
    except Exception as e:
        logger.error(f"Google CSE error for query '{query}': {e}")
        return []
    finally:
        socket.setdefaulttimeout(original_timeout)


def search_tavily(
    query: str, num_results: int = 5, exclude_domains: List[str] = None
) -> List[Dict[str, Any]]:
    """Performs a Tavily search query, following best practices."""
    if TavilyClient is None or not getattr(config.env, "tavily_api_key", None):
        logger.error("Tavily API Key not configured.")
        return []

    client = TavilyClient(api_key=config.env.tavily_api_key)
    try:
        response = client.search(
            query=query,
            search_depth="advanced",
            max_results=num_results,
            exclude_domains=exclude_domains or [],
        )
        results_list = [
            {
                "link": item.get("url"),
                "title": item.get("title"),
                "snippet": item.get("content"),
                "score": item.get("score", 0),  # Include the native score
            }
            for item in response.get("results", [])
            if item.get("url")
        ]
        logger.debug(
            f"Tavily returned {len(results_list)} results for query '{query}'."
        )
        return results_list
    except Exception as e:
        logger.error(f"Tavily search failed for query '{query}': {e}")
        return []


def _format_name_for_search(name: str) -> str:
    """Converts a 'Last, First M.' name into 'First M. Last' for better search results."""
    if "," in name:
        parts = name.split(",", 1)
        return f"{parts[1].strip()} {parts[0].strip()}"
    return name


def _get_search_queries(name: str, affiliation: Optional[str]) -> List[Dict[str, str]]:
    """Generates a tiered list of the new, more effective search queries."""

    search_name = _format_name_for_search(name)

    # Get the city of the university for the Tier 2 query
    city = ""
    if affiliation:
        # A real implementation would query the 'organizations' collection here.
        # For now, we'll simulate this by taking the second-to-last part of the affiliation.
        parts = [p.strip() for p in affiliation.split(",")]
        if len(parts) > 1:
            city = parts[-2]

    # The new search tiers
    if affiliation:
        return [
            {
                "tier": 1,
                "query": f'"{search_name}" "{affiliation}" ("lab" OR "team" OR "contact" OR "profile" OR "group" OR "personnel" OR "staff")',
            },
            {
                "tier": 2,
                "query": f'"{search_name}" "{city}" ("research" OR "researcher" OR "optogenetics" OR "lab")',
            },
        ]
    else:
        # Fallback queries
        return [
            {
                "tier": 1,
                "query": f'"{search_name}" ("lab" OR "team" OR "contact" OR "profile" OR "group" OR "personnel" OR "staff")',
            },
            {
                "tier": 2,
                "query": f'"{search_name}" ("research" OR "researcher" OR "optogenetics" OR "lab")',
            },
        ]


def filter_and_score_results(
    results: List[Dict], name: str, stats_tracker: Optional[DiscoveryStats] = None, verbose_logger=None
) -> List[Dict]:
    """
    Filters search results and scores them based on name similarity and search tier.
    Returns a list of candidate dictionaries, each with a new 'final_score' key.
    """
    last_name = name.split(",")[-1].strip()

    scored_candidates = []
    for result in results:
        url = result.get("link")
        if not url:
            continue

        # Rule 1: Reject based on domain blocklist
        try:
            domain = url.split("/")[2]
            blocked_reason = None
            for blocked in DOMAIN_BLOCKLIST:
                if blocked in domain:
                    blocked_reason = blocked
                    break
            if blocked_reason:
                if stats_tracker:
                    stats_tracker.increment("domains_blocked")
                if verbose_logger:
                    verbose_logger(f"[red]✗ BLOCKED:[/red] {url[:70]}... (domain: {blocked_reason})")
                continue
        except IndexError:
            pass  # Not a valid URL format, will likely fail later anyway

        # Rule 2: Reject direct file links
        if any(url.endswith(ext) for ext in [".pdf", ".zip", ".docx"]):
            if verbose_logger:
                verbose_logger(f"[red]✗ BLOCKED:[/red] {url[:70]}... (direct file link)")
            continue

        # Rule 3: Score based on name presence using fuzzy matching
        text_to_check = f"{result.get('title', '')} {result.get('snippet', '')}".lower()
        similarity_score = fuzz.partial_ratio(last_name.lower(), text_to_check)

        # Normalize similarity score from 0-100 to 0-50
        normalized_similarity = similarity_score * 0.5

        # Final score is the base tier score + normalized similarity
        result["similarity_score"] = similarity_score  # Keep for logging/debugging
        result["final_score"] = result.get("base_score", 0) + normalized_similarity

        scored_candidates.append(result)

    return scored_candidates


class GoogleResearcherScraper(ScraperBase):
    """
    Uses a tiered Google search strategy and LLM validation to find researcher lab websites.
    """

    def __init__(self, runtime_params: Dict[str, Any] = None):
        super().__init__(scraper_name="GoogleResearcherScraper")
        self.runtime_params = runtime_params or {}
        self.max_workers = self.runtime_params.get("max_workers", 5)
        self.llm_max_concurrent = self.runtime_params.get("llm_max_concurrent", 2)
        self.reprocess = self.runtime_params.get("reprocess", False)
        self.console = self.runtime_params.get("console")
        self.search_provider = self.runtime_params.get("search_provider", "searxng")
        self.verbose = self.runtime_params.get("verbose", False)

    def _log_verbose(self, message: str, style: str = ""):
        """Log verbose messages if verbose mode is enabled."""
        if self.verbose and self.console:
            self.console.print(f"  [dim]{message}[/dim]" if not style else f"  {message}", style=style)

    def find_researchers(self) -> Dict[str, Any]:
        """
        Main method to find lab websites for a batch of researchers.
        """
        query = {}
        if not self.reprocess:
            processed_statuses = [
                "discovery_in_progress",  # FIX: Exclude leads currently being processed
                "discovery_lab_url_found",
                "discovery_no_lab_url_confirmed",
                "discovery_failed_no_name",
                "extraction_complete",
                "comparison_complete",
                "extraction_failed",
            ]
            # This query finds documents that are ready for processing by excluding
            # those that have a final status OR already have a lab_url.
            query = {
                "$and": [
                    {"lab_url": {"$exists": False}},
                    {
                        "$or": [
                            {"status": {"$nin": processed_statuses}},
                            {"status": {"$exists": False}},
                        ]
                    },
                ]
            }

        # Get limit (0 or None means "all")
        limit = self.runtime_params.get("max_results", 100)
        limit = None if limit == 0 else limit

        researchers_batch = mongo_handler.get_leads_by_filter(
            filter_query=query, limit=limit
        )

        if not researchers_batch:
            if self.console:
                self.console.print("[yellow]No new researchers to process.[/yellow]")
            return {}

        # Initialize statistics tracker
        stats_tracker = DiscoveryStats()
        stats_tracker.total_researchers = len(researchers_batch)

        llm_permit = threading.Semaphore(self.llm_max_concurrent)

        # Create progress bar
        progress = Progress(
            SpinnerColumn(),
            "[progress.description]{task.description}",
            BarColumn(),
            "[progress.percentage]{task.percentage:>3.0f}%",
            TextColumn("[bold green]{task.completed}/{task.total}"),
            console=self.console,
        )
        task = progress.add_task(
            "[cyan]Processing...", total=len(researchers_batch)
        )

        # Use Live display for updating statistics
        print(f"\n[DEBUG] Starting Live display for {len(researchers_batch)} researchers...", flush=True)
        with Live(
            create_stats_display(stats_tracker.get_stats(), progress),
            console=self.console,
            refresh_per_second=4,
        ) as live:
            print(f"[DEBUG] Creating ThreadPoolExecutor with {self.max_workers} workers...", flush=True)
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                print(f"[DEBUG] Submitting {len(researchers_batch)} tasks...", flush=True)
                futures = {
                    executor.submit(
                        self._process_researcher, doc, llm_permit, stats_tracker
                    ): doc
                    for doc in researchers_batch
                }
                print(f"[DEBUG] Submitted {len(futures)} futures, waiting for completion...", flush=True)
                for future in as_completed(futures):
                    try:
                        future.result()
                        stats_tracker.increment("researchers_completed")
                        progress.update(task, advance=1)
                        # Update live display
                        live.update(create_stats_display(stats_tracker.get_stats(), progress))
                    except Exception as e:
                        logger.error(f"Error processing researcher: {e}")
                        stats_tracker.increment("errors_occurred")
                        stats_tracker.increment("researchers_completed")
                        progress.update(task, advance=1)
                        live.update(create_stats_display(stats_tracker.get_stats(), progress))

        final_stats = stats_tracker.get_stats()
        return {
            "candidates_found": final_stats["lab_urls_found"],
            "researchers_processed": len(researchers_batch),
            "total_cost": final_stats["total_cost"],
            "total_tokens": final_stats["total_tokens"],
            "stats": final_stats,
        }

    def _process_researcher(
        self, doc: Dict[str, Any], llm_permit: threading.Semaphore, stats_tracker: DiscoveryStats
    ) -> bool:
        print(f"[DEBUG] _process_researcher started for {doc.get('name')}", flush=True)
        name = doc.get("name", "Unknown Researcher")
        researcher_id = doc.get("_id")

        # Update current researcher being processed
        print(f"[DEBUG] Setting current researcher: {name}", flush=True)
        stats_tracker.set_current(name)

        # Get affiliation early for verbose logging
        name = doc.get("name")
        affiliation = doc.get("affiliation", "")

        self._log_verbose(f"\n[bold cyan]═══ Processing: {name} ═══[/bold cyan]")
        if affiliation:
            self._log_verbose(f"Affiliation: {affiliation}")

        # --- Claim the Lead ---
        # Try to atomically update the status to "in_progress".
        # The query ensures we only claim it if it's still in a valid starting state.
        print(f"[DEBUG] Attempting to claim lead {researcher_id}", flush=True)
        claim_query = {
            "_id": researcher_id,
            "$or": [
                {"status": {"$exists": False}},
                {
                    "status": {
                        "$nin": [
                            "discovery_in_progress",
                            "discovery_lab_url_found",
                            "discovery_no_lab_url_confirmed",
                        ]
                    }
                },
            ],
        }
        update_result = mongo_handler.get_leads_collection().update_one(
            claim_query, {"$set": {"status": "discovery_in_progress"}}
        )
        print(f"[DEBUG] Claim result: matched={update_result.matched_count}, modified={update_result.modified_count}", flush=True)

        if update_result.matched_count == 0:
            print("[DEBUG] Lead already claimed, skipping", flush=True)
            stats_tracker.increment("researchers_skipped")
            return False  # Another worker got to it first

        if not name:
            print("[DEBUG] No name, marking as failed", flush=True)
            mongo_handler.update_researcher_status(
                researcher_id, "discovery_failed_no_name"
            )
            stats_tracker.increment("errors_occurred")
            return False

        print(f"[DEBUG] Getting search queries for {name} at {affiliation}", flush=True)
        search_queries = _get_search_queries(name, affiliation)
        print(f"[DEBUG] Got {len(search_queries)} search queries", flush=True)

        # Full fallback chain retry loop:
        # Stage 1: SearXNG (tries all engines)
        # Stage 2: Google CSE (if SearXNG exhausted)
        # Stage 3: Tavily (if Google fails)
        # Stage 4: Backoff and retry from Stage 1
        unique_results = []
        retry_count = 0
        wait_time = RATE_LIMIT_INITIAL_WAIT
        current_provider = self.search_provider
        providers_tried = []

        print(f"[DEBUG] Entering search loop, retry_count={retry_count}", flush=True)
        while not unique_results and retry_count <= RATE_LIMIT_MAX_RETRIES:
            print(f"[DEBUG] Loop iteration {retry_count}, provider={current_provider}", flush=True)
            all_search_results = []
            tier_scores = {1: 50, 2: 20}

            # Track search queries
            stats_tracker.increment("search_queries_made", len(search_queries))

            if retry_count > 0:
                self._log_verbose(
                    f"[yellow]⚠️  Retry attempt {retry_count}/{RATE_LIMIT_MAX_RETRIES} after {wait_time}s wait[/yellow]"
                )

            self._log_verbose(
                f"[bold]Search Provider:[/bold] {current_provider.upper()}"
            )
            self._log_verbose(f"Running {len(search_queries)} search queries...")

            # Show search queries in verbose mode
            if self.verbose:
                for i, qi in enumerate(search_queries, 1):
                    tier = qi.get("tier", "?")
                    query = qi.get("query", "")
                    self._log_verbose(f"  [dim]Query {i} (Tier {tier}):[/dim] {query[:100]}{'...' if len(query) > 100 else ''}")

            # Execute search with current provider
            print(f"[DEBUG] Executing search with provider: {current_provider}", flush=True)
            try:
                if current_provider == "searxng":
                    print("[DEBUG] Using SearXNG provider", flush=True)
                    # Check and log available engines
                    if self.verbose:
                        try:
                            from scrapers.searxng_client import _get_base_url, _get_available_engines, _get_current_engine
                            base_url = _get_base_url()
                            available = _get_available_engines(base_url)
                            available_list = [e for e, avail in available.items() if avail]
                            suspended_list = [e for e, avail in available.items() if not avail]

                            self._log_verbose(f"[green]Available engines:[/green] {', '.join(available_list) if available_list else 'None!'}")
                            if suspended_list:
                                self._log_verbose(f"[red]Suspended engines:[/red] {', '.join(suspended_list)}")

                            # Show which engine will be used (single engine rotation)
                            current = _get_current_engine(base_url)
                            self._log_verbose(f"[cyan]Using engine:[/cyan] {current}")
                        except Exception as e:
                            self._log_verbose(f"[yellow]Could not check engine status: {e}[/yellow]")

                    # Run all tier queries concurrently when using SearXNG
                    from scrapers.searxng_client import search_searxng_batch, AllEnginesExhaustedError

                    queries = [qi["query"] for qi in search_queries]
                    mapping = search_searxng_batch(queries, num_results=5)
                    for qi in search_queries:
                        query = qi["query"]
                        tier = qi["tier"]
                        base_score = tier_scores.get(tier, 0)
                        for r in mapping.get(query, []) or []:
                            r["base_score"] = base_score
                            all_search_results.append(r)

                elif current_provider == "google":
                    print("[DEBUG] Using Google CSE provider", flush=True)
                    # Use Google Custom Search
                    for query_info in search_queries:
                        query = query_info["query"]
                        tier = query_info["tier"]
                        base_score = tier_scores.get(tier, 0)
                        print(f"[DEBUG] Calling search_google_cse for query: {query[:50]}...", flush=True)
                        search_results = search_google_cse(query, num_results=5)
                        print(f"[DEBUG] Got {len(search_results) if search_results else 0} results from Google", flush=True)
                        if search_results:
                            for r in search_results:
                                r["base_score"] = base_score
                            all_search_results.extend(search_results)

                elif current_provider == "tavily":
                    # Use Tavily Search
                    for query_info in search_queries:
                        query = query_info["query"]
                        tier = query_info["tier"]
                        base_score = tier_scores.get(tier, 0)
                        search_results = search_tavily(
                            query, num_results=5, exclude_domains=DOMAIN_BLOCKLIST
                        )
                        if search_results:
                            for r in search_results:
                                r["base_score"] = base_score
                            all_search_results.extend(search_results)

            except AllEnginesExhaustedError:
                # SearXNG exhausted all engines - switch to next provider
                self._log_verbose(
                    "[yellow]⚠️  All SearXNG engines exhausted - falling back to Google CSE[/yellow]",
                    style="yellow"
                )
                logger.warning(f"All SearXNG engines exhausted for {name} - switching to Google CSE")
                providers_tried.append(current_provider)
                current_provider = "google"
                continue
            except Exception as e:
                logger.error(f"{current_provider.upper()} search failed: {e}")
                stats_tracker.increment("errors_occurred")
                self._log_verbose(
                    f"[red]✗ {current_provider.upper()} search failed: {e}[/red]",
                    style="red"
                )

            # --- Deduplicate with tier preference, Filter, and Score the entire pool ---

            # Deduplicate so that higher-tier (higher base score) results are kept
            unique_results_dict = {}
            for result in all_search_results:
                link = result.get("link")
                if not link:
                    continue
                if (
                    link not in unique_results_dict
                    or result["base_score"] > unique_results_dict[link]["base_score"]
                ):
                    unique_results_dict[link] = result

            # FIX: This must be OUTSIDE the for loop but INSIDE the while loop!
            unique_results = list(unique_results_dict.values())

            self._log_verbose(
                f"Search Results: {len(all_search_results)} total → {len(unique_results)} unique URLs"
            )

            # If no results, try next provider in fallback chain
            if not unique_results:
                providers_tried.append(current_provider)

                # Stage 1 → Stage 2: SearXNG → Google CSE
                if current_provider == "searxng" and "google" not in providers_tried:
                    current_provider = "google"
                    self._log_verbose(
                        "[yellow]⚠️  No results from SearXNG - falling back to Google CSE[/yellow]",
                        style="yellow"
                    )
                    logger.info(f"Falling back from SearXNG to Google CSE for {name}")
                    continue

                # Stage 2 → Stage 3: Google CSE → Tavily
                elif current_provider == "google" and "tavily" not in providers_tried:
                    current_provider = "tavily"
                    self._log_verbose(
                        "[yellow]⚠️  No results from Google CSE - falling back to Tavily[/yellow]",
                        style="yellow"
                    )
                    logger.info(f"Falling back from Google CSE to Tavily for {name}")
                    continue

                # Stage 3 → Stage 4: All providers tried - backoff and retry from Stage 1
                elif "searxng" in providers_tried and "google" in providers_tried and "tavily" in providers_tried:
                    if retry_count < RATE_LIMIT_MAX_RETRIES:
                        retry_count += 1
                        self._log_verbose(
                            f"[yellow]⚠️  All providers exhausted - "
                            f"waiting {wait_time}s before retry {retry_count}/{RATE_LIMIT_MAX_RETRIES}[/yellow]",
                            style="yellow"
                        )
                        logger.warning(
                            f"No search results for {name} after trying all providers - "
                            f"retrying after {wait_time}s (attempt {retry_count}/{RATE_LIMIT_MAX_RETRIES})"
                        )
                        time.sleep(wait_time)
                        # Reset to initial provider and clear tried list
                        current_provider = self.search_provider
                        providers_tried = []
                        # Exponential backoff with cap
                        wait_time = min(wait_time * 2, RATE_LIMIT_MAX_WAIT)
                        continue

        # After all retries, check if we got results
        if not unique_results:
            stats_tracker.increment("no_urls_found")
            self._log_verbose(
                f"[red]✗ No search results found for {name} after trying all providers and {RATE_LIMIT_MAX_RETRIES} retries[/red]",
                style="red",
            )
            mongo_handler.update_lead_discovery_failed(
                researcher_id, current_provider  # Use final provider tried
            )
            return False

        # Filter out blocked domains early (before scoring/LLM)
        from shared.domain_blocklist import get_blocklist
        blocklist = get_blocklist()

        # Show blocklist info in verbose mode (only once per researcher)
        if self.verbose and not hasattr(self, "_blocklist_shown"):
            self._blocklist_shown = True
            stats = blocklist.get_stats()
            total_domains = len(blocklist.domains)
            self._log_verbose("\n[bold cyan]Domain Blocklist Status:[/bold cyan]")
            self._log_verbose(f"  Total blocked domains: [bold]{total_domains}[/bold]")

            # Show stats by category
            if stats:
                self._log_verbose("  Categories:")
                for category, count in sorted(stats.items(), key=lambda x: x[1], reverse=True):
                    self._log_verbose(f"    - {category}: {count}")

            # Show sample domains (first 20)
            sample_domains = sorted(list(blocklist.domains.keys()))[:20]
            self._log_verbose(f"  Sample domains (showing {len(sample_domains)}/{total_domains}):")
            for domain in sample_domains:
                category = blocklist.domains.get(domain, "unknown")
                self._log_verbose(f"    - {domain} ({category})")
            if total_domains > 20:
                self._log_verbose(f"    ... and {total_domains - 20} more\n")
            else:
                self._log_verbose("")

        urls_before_blocklist = [r.get("link") for r in unique_results if r.get("link")]
        filtered_urls = blocklist.filter_urls(urls_before_blocklist)
        filtered_urls_set = set(filtered_urls)

        # Keep only results with non-blocked URLs
        unique_results = [r for r in unique_results if r.get("link") in filtered_urls_set]

        blocked_count = len(urls_before_blocklist) - len(filtered_urls)
        if blocked_count > 0:
            stats_tracker.increment("domains_blocked", blocked_count)
            self._log_verbose(
                f"[red]✗ BLOCKED:[/red] {blocked_count} URLs from non-research domains (e-commerce, social media, etc.)",
                style="red"
            )

        if not unique_results:
            stats_tracker.increment("no_urls_found")
            self._log_verbose(
                "[yellow]✗ All URLs were blocked - no candidates remaining[/yellow]",
                style="yellow",
            )
            mongo_handler.update_lead_discovery_failed(
                researcher_id, self.search_provider
            )
            return False

        scored_candidates = filter_and_score_results(
            unique_results,
            name,
            stats_tracker,
            verbose_logger=self._log_verbose if self.verbose else None
        )

        self._log_verbose(
            f"After filtering: {len(scored_candidates)}/{len(unique_results)} candidates passed"
        )

        if not scored_candidates:
            stats_tracker.increment("no_urls_found")
            self._log_verbose(
                f"[yellow]✗ All URLs filtered out for {name}[/yellow]",
                style="yellow",
            )
            mongo_handler.update_lead_discovery_failed(
                researcher_id, self.search_provider
            )
            return False

        # --- Sort by final score and send Top 5 to LLM ---
        final_candidates = sorted(
            scored_candidates, key=lambda r: r["final_score"], reverse=True
        )

        # Log top candidates in verbose mode
        if self.verbose:
            self._log_verbose("[bold]Top 5 Candidates:[/bold]")
            for i, cand in enumerate(final_candidates[:5], 1):
                self._log_verbose(
                    f"  {i}. [{cand['final_score']:.1f}pts] {cand['link'][:80]}"
                )

        unique_urls = list(dict.fromkeys([c.get("link") for c in final_candidates]))
        mongo_handler.update_lead_with_candidate_urls(researcher_id, unique_urls)

        # --- Global Deduplication & LLM Verification ---
        unprocessed_urls = mongo_handler.filter_out_processed_urls(unique_urls)

        if not unprocessed_urls:
            stats_tracker.increment("already_processed_cached")
            self._log_verbose(
                "[blue]⟳ All URLs already processed (cached). Skipping LLM.[/blue]",
                style="blue",
            )
            # A more advanced implementation could re-use the cached results here
            mongo_handler.update_lead_discovery_failed(
                researcher_id, self.search_provider
            )
            return False

        # Send only the top 5 truly new candidates to the LLM
        candidates_to_verify = [
            c for c in final_candidates if c.get("link") in unprocessed_urls
        ][:5]

        with llm_permit:
            # Track LLM call
            stats_tracker.increment("llm_calls_made")

            # Reformat candidates for the new batch function
            # Filter out any candidates with missing required fields
            llm_candidates = []
            for c in candidates_to_verify:
                url = c.get("link")
                title = c.get("title", "")
                snippet = c.get("snippet", "")

                if url:  # Only include if we have a URL
                    llm_candidates.append({
                        "url": url,
                        "title": title,
                        "snippet": snippet,
                    })
                else:
                    logger.warning(f"Skipping candidate with missing URL: {c}")

            self._log_verbose(
                f"[magenta]🤖 Sending {len(llm_candidates)} URLs to LLM for verification...[/magenta]",
                style="magenta",
            )

            # Show LLM prompt in verbose mode
            if self.verbose:
                from prompts.discovery import build_lab_identification_prompt
                prompt = build_lab_identification_prompt(
                    candidates=llm_candidates,
                    researcher_name=name,
                    researcher_affiliation=affiliation,
                )
                self._log_verbose("\n[dim]─── LLM Prompt (first 500 chars) ───[/dim]")
                self._log_verbose(f"[dim]{prompt[:500]}...[/dim]")
                self._log_verbose("[dim]─── End Prompt Preview ───[/dim]\n")

            # Show model info in verbose mode
            if self.verbose:
                try:
                    from shared.llm_model_manager import get_model_manager
                    manager = get_model_manager()
                    pool = manager.task_pools.get("lab_discovery")
                    if pool:
                        model_config = pool.get_next_available_model()
                        if model_config:
                            tier_color = "green" if model_config.tier.value == "free" else "yellow"
                            self._log_verbose(f"[dim]Using model: [{tier_color}]{model_config.name}[/{tier_color}] (tier: {model_config.tier.value})[/dim]")
                except Exception:
                    pass

            batch_results = llm_service.identify_lab_websites_batch(
                candidates=llm_candidates,
                researcher_name=name,
                researcher_affiliation=affiliation,
            )

            # Track LLM usage and cost
            try:
                usage, cost = llm_service.get_last_usage()
                if usage and cost:
                    stats_tracker.increment("total_cost", cost.get("total_cost", 0.0))
                    stats_tracker.increment("total_tokens", usage.get("total_tokens", 0))
            except Exception:
                pass  # Cost tracking is best-effort

            # Show rate limit warnings in verbose mode
            if self.verbose:
                try:
                    from shared.llm_model_manager import get_model_manager
                    manager = get_model_manager()
                    pool = manager.task_pools.get("lab_discovery")
                    if pool:
                        rate_limited = [m for m in pool.models if not m.is_available()]
                        if rate_limited:
                            for model in rate_limited:
                                cooldown = model._get_cooldown_remaining()
                                if cooldown:
                                    tier_color = "green" if model.tier.value == "free" else "yellow"
                                    self._log_verbose(f"[yellow]⚠️  Model [{tier_color}]{model.name}[/{tier_color}] rate limited (cooldown: {cooldown})[/yellow]")
                except Exception:
                    pass

            # Learn from LLM responses and update blocklist
            if batch_results and batch_results.results:
                from shared.domain_blocklist import get_blocklist
                blocklist = get_blocklist()

                new_blocked_count = 0
                for result in batch_results.results:
                    if result.domain_never_research and result.domain_category:
                        # Add to blocklist
                        blocklist.add_domain(result.url, result.domain_category)
                        new_blocked_count += 1

                if new_blocked_count > 0:
                    logger.info(f"Learned {new_blocked_count} new blocked domains from LLM")

            # Show LLM response in verbose mode
            if self.verbose and batch_results and batch_results.results:
                self._log_verbose("[magenta]📥 LLM Response:[/magenta]")
                for i, result in enumerate(batch_results.results, 1):
                    domain_flag = ""
                    if result.domain_never_research:
                        domain_flag = f" [red]🚫 BLOCKED DOMAIN ({result.domain_category})[/red]"

                    self._log_verbose(
                        f"  {i}. {result.url[:60]} → "
                        f"[{'green' if result.is_promising else 'red'}]"
                        f"{result.website_type} "
                        f"(score: {result.final_score:.2f})"
                        f"[/{'green' if result.is_promising else 'red'}]"
                        f"{domain_flag}"
                    )
                    if result.override:
                        self._log_verbose(f"     Override: {result.override} - {result.override_reason}")
                    self._log_verbose(f"     Reasoning: {result.reasoning}")

            time.sleep(config.app.llm.gemini_api_call_delay_seconds)

        if not batch_results or not batch_results.results:
            stats_tracker.increment("errors_occurred")
            self._log_verbose(
                "[red]✗ LLM verification failed - no results returned[/red]",
                style="red",
            )
            mongo_handler.update_lead_discovery_failed(
                researcher_id, self.search_provider
            )
            return False

        # --- Store all new results in the global cache ---
        mongo_handler.store_processed_urls(
            [result.dict() for result in batch_results.results]
        )

        # --- Process the batch results with adjusted scoring (outside LLM) ---
        from prompts.discovery import compute_adjusted_score, determine_threshold

        scored: list[tuple[float, any]] = []
        for result in batch_results.results:
            try:
                score = compute_adjusted_score(
                    result.evaluated_criteria, result.website_type
                )
                th = determine_threshold(result.evaluated_criteria, result.website_type)
                is_promising = result.is_promising_page and (score >= th)
            except Exception:
                score = 0.0
                is_promising = False

            if is_promising:
                scored.append((score, result))

        if scored:
            best_score, best_match = sorted(scored, key=lambda t: t[0], reverse=True)[0]

            self._log_verbose(
                f"[bold green]✓ MATCH FOUND![/bold green] {best_match.url}",
                style="bold green",
            )
            self._log_verbose(
                f"  Type: {best_match.website_type}, Score: {best_score:.2f}"
            )
            self._log_verbose(f"  Reason: {best_match.reasoning}")

            candidate_data = {
                "url": best_match.url,
                "page_title": "",  # Title and snippet are not in the batch response
                "search_snippet": "",
            }
            # Persist with discovery score (0-100) and matched criteria for audit/tuning
            matched = (
                list(best_match.matched_criteria or [])
                if hasattr(best_match, "matched_criteria")
                else []
            )
            mongo_handler.update_lead_with_lab_url(
                researcher_id,
                candidate_data,
                self.search_provider,
                discovery_score=int(round(best_score * 100)),
                matched_criteria=matched,
                website_type=getattr(best_match, "website_type", None),
            )
            stats_tracker.increment("lab_urls_found")
            return True  # Success! Stop processing for this researcher.

        # If we reach here, it means no candidates in the batch were successful.
        stats_tracker.increment("no_urls_found")
        self._log_verbose(
            "[yellow]✗ No promising URLs found after LLM verification[/yellow]",
            style="yellow",
        )
        self._log_verbose(
            f"   Reason: All {len(batch_results.results)} candidates were rejected by LLM"
        )
        mongo_handler.update_lead_discovery_failed(researcher_id, self.search_provider)
        return False

    # --- Abstract Method Implementations ---
    def fetch_articles_by_query(
        self, query: str, max_results: int
    ) -> List[Dict[str, Any]]:
        """Not applicable for this scraper."""
        logger.warning(
            "fetch_articles_by_query is not implemented for GoogleResearcherScraper"
        )
        return []

    def fetch_and_store_publications(self, author_id: str, author_name: str) -> None:
        """Not applicable for this scraper."""
        logger.warning(
            "fetch_and_store_publications is not implemented for GoogleResearcherScraper"
        )
        pass
