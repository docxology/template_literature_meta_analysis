"""bioRxiv / medRxiv public API client.

Provides a keyless engine adapter over the unified bioRxiv/medRxiv
``/details/{server}/{interval}/{cursor}/json`` endpoint. bioRxiv
(https://www.biorxiv.org) and medRxiv (https://www.medrxiv.org) are life-
science and medical preprint servers that share the identical Rxivist-style
public API hosted at ``https://api.biorxiv.org``. The ``server`` parameter
(``"biorxiv"`` or ``"medrxiv"``) selects which corpus is queried — mirroring
the ``source`` parameter precedent in ``sovietrxiv_client``.

The details API exposes a date interval and cursor, without a free-text
query. The adapter filters titles and abstracts locally. Quoted phrases
remain intact, adjacent terms are required together and OR introduces
an alternative. Results are unranked.

Response shape for one page::

    {
        "collection": [
            {
                "doi": "10.1101/2020.01.01.000001",
                "title": "...",
                "authors": "Last A;Last B",  # semicolon-separated string
                "date": "2020-01-01",
                "abstract": "...",
                "category": "...",
                "server": "biorxiv",
            },
            ...
        ],
        "messages": [...],
    }

The first page provides an archive size when available. For intervals
larger than the page budget, use that page only as a probe and walk the
newest pages first. Without a total, follow the API's forward cursors.
The request budget includes the probe. Report an incomplete search if
the budget expires while more matches could remain.

API reference: https://api.biorxiv.org
"""

from __future__ import annotations

import logging
from typing import Callable, Optional

import requests

from template_literature_meta_analysis.literature.http import request_with_retry

from .models import Author, Paper
from .query_router import query_alternatives
from .search_result import SearchResult, page_total, response_json

logger = logging.getLogger(__name__)

# Default API base URL. The per-page details endpoint is
# f"{base_url}/details/{server}/{interval}/{cursor}/json".
BIORXIV_API_URL = "https://api.biorxiv.org"

# The API returns up to 100 items per page; this is fixed by the server, not
# a caller-tunable request parameter.
BIORXIV_PAGE_SIZE = 100

# Hard cap on pages walked per search (2000 raw items) — bounds worst-case
# latency for a date-window-then-filter query over the default multi-decade
# window. Deliberate, documented constraint (see module docstring).
BIORXIV_MAX_PAGES = 20

# Default date window: bioRxiv's actual launch year (2013) through a far-
# future date. medRxiv launched in 2019, but using the same 2013 lower bound
# is harmless — medRxiv simply has no items before its own launch.
BIORXIV_YEAR_MIN = 2013
BIORXIV_YEAR_MAX = 2099


def _extract_year(date_str: Optional[str]) -> Optional[int]:
    """Extract the publication year from an ISO date string (YYYY-MM-DD).

    Args:
        date_str: ISO date string or None.

    Returns:
        Year as an int, or None if it cannot be resolved.
    """
    if not date_str or not isinstance(date_str, str):
        return None
    year_part = date_str[:4]
    try:
        return int(year_part)
    except ValueError:
        return None


def _extract_authors(authors_raw: object) -> list[Author]:
    """Split a bioRxiv ``authors`` field into individual Author objects.

    bioRxiv/medRxiv return authors as a single semicolon-separated string
    (e.g. ``"Smith J;Doe A"``), not a list like most other engines. Empty or
    whitespace-only parts are dropped.

    Args:
        authors_raw: The raw ``authors`` field (expected a string).

    Returns:
        List of Author objects (possibly empty).
    """
    if not isinstance(authors_raw, str):
        return []
    return [Author(name=part.strip()) for part in authors_raw.split(";") if part.strip()]


def _build_pdf_url(server: str, doi: Optional[str]) -> Optional[str]:
    """Build the conventional bioRxiv/medRxiv full-text PDF URL for a DOI.

    Args:
        server: ``"biorxiv"`` or ``"medrxiv"``.
        doi: The preprint's DOI, if present.

    Returns:
        The PDF URL, or None when no DOI is available.
    """
    if not doi:
        return None
    return f"https://www.{server}.org/content/{doi}v1.full.pdf"


def _parse_biorxiv_paper(item: dict, server: str) -> Paper:
    """Parse a single bioRxiv/medRxiv ``collection`` entry into a Paper.

    Args:
        item: Dictionary representing one collection entry.
        server: ``"biorxiv"`` or ``"medrxiv"`` — recorded as
            ``full_text_source`` (this also doubles as the ``is_preprint``
            hint the ``Paper.is_preprint`` property already checks for).

    Returns:
        Paper populated from the bioRxiv/medRxiv fields. Pure: no I/O.
    """
    title = item.get("title") or ""
    abstract = item.get("abstract")
    if abstract is None:
        abstract = ""
    authors = _extract_authors(item.get("authors"))
    year = _extract_year(item.get("date"))
    doi = item.get("doi") or None

    return Paper(
        title=title,
        abstract=abstract,
        authors=authors,
        year=year,
        doi=doi,
        venue=None,
        pdf_url=_build_pdf_url(server, doi),
        is_open_access=True,
        full_text_source=server,
    )


def _matches_query(item: dict, terms: list[str]) -> bool:
    """Check whether every query term appears in an item's title + abstract.

    Case-insensitive substring match, mirroring the reference connector's
    client-side filter (the bioRxiv API itself has no free-text search).
    An empty ``terms`` list matches every item (vacuously true).

    Args:
        item: Raw collection entry (title/abstract fields).
        terms: Required lower-case terms or phrases from one alternative.

    Returns:
        True if all terms are present in the concatenated text.
    """
    text = f"{item.get('title', '') or ''} {item.get('abstract', '') or ''}".lower()
    text = " ".join(text.split())
    return all(term in text for term in terms)


def search_biorxiv(
    query: str,
    *,
    max_results: int = 100,
    base_url: str = BIORXIV_API_URL,
    session: Optional[requests.Session] = None,
    delay_override: Optional[Callable[[float], None]] = None,
    server: str = "biorxiv",
) -> SearchResult:
    """Search bioRxiv/medRxiv for papers matching a free-text query.

    Search at most BIORXIV_MAX_PAGES pages and preserve any records
    collected before a failure or truncation.

    Args:
        query: Quoted phrases and required terms, with optional OR branches.
            An empty query matches every item in the window.
        max_results: Maximum number of matching results to retrieve.
        base_url: API base URL (injectable for testing). The per-page
            endpoint is ``f"{base_url}/details/{server}/{interval}/{cursor}/json"``.
        session: Optional requests.Session for connection reuse.
        delay_override: Optional sleep function (test injection), forwarded
            to ``request_with_retry``.
        server: ``"biorxiv"`` or ``"medrxiv"`` — selects which preprint
            corpus is queried.

    Returns:
        List of Paper objects (possibly empty).
    """
    http = session or requests.Session()
    matches = SearchResult()
    alternatives = query_alternatives(query) if query.strip() else [[]]
    interval = f"{BIORXIV_YEAR_MIN}-01-01/{BIORXIV_YEAR_MAX}-12-31"

    try:
        cursor = 0
        descending = False
        total = None
        for page_num in range(BIORXIV_MAX_PAGES):
            if len(matches) >= max_results:
                break
            url = f"{base_url}/details/{server}/{interval}/{cursor}/json"
            response = request_with_retry(
                http, "GET", url, delay_override=delay_override, stats=matches.http
            )
            payload = response_json(response)
            items, received = matches.response_page(payload, "collection", BIORXIV_PAGE_SIZE)
            messages = payload.get("messages") or []
            if messages:
                message = messages[0]
                if not isinstance(message, dict) or str(message.get("status", "ok")).lower() != "ok":
                    raise ValueError("Invalid preprint response status")
                total = page_total(message.get("total"), total)
                if page_num == 0 and total is not None and total > BIORXIV_PAGE_SIZE * BIORXIV_MAX_PAGES:
                    if received > BIORXIV_PAGE_SIZE:
                        matches.truncate("overfull_page")
                        break
                    # Cursor zero is the oldest slice. Spend the remaining
                    # budget on the tail, including a short final page.
                    cursor = ((total - 1) // BIORXIV_PAGE_SIZE) * BIORXIV_PAGE_SIZE
                    descending = True
                    continue

            matches.collect(
                items,
                lambda item: _parse_biorxiv_paper(item, server),
                limit=max_results,
                include=lambda item: any(_matches_query(item, terms) for terms in alternatives),
            )

            if total is not None and cursor + received > total:
                matches.truncate("inconsistent_total")
                break
            if received > BIORXIV_PAGE_SIZE:
                matches.truncate("overfull_page")
                break
            if len(matches) >= max_results:
                break
            if total is not None and received < min(BIORXIV_PAGE_SIZE, total - cursor):
                matches.truncate("short_page")
                break
            if descending:
                cursor -= BIORXIV_PAGE_SIZE
            elif received < BIORXIV_PAGE_SIZE or (total is not None and cursor + received >= total):
                break
            else:
                cursor += BIORXIV_PAGE_SIZE
        else:
            if len(matches) < max_results:
                matches.truncate("page_limit")
                logger.warning("%s search reached the %d-page cap", server, BIORXIV_MAX_PAGES)
    except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
        matches.fail(exc)
        logger.warning("%s search stopped early: %s", server, matches.detail)
    finally:
        if session is None:
            http.close()

    logger.info("%s search complete: %d matches", server, len(matches))
    return matches
