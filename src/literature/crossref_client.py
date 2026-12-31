"""Crossref REST API client.

Provides a keyless engine adapter over the Crossref ``works`` endpoint
(https://api.crossref.org/works?query=...). Mirrors the shape of the sibling
adapters (``arxiv_client``, ``openalex_client``, ``semantic_scholar``): a
module-level ``CROSSREF_API_URL`` constant, a pure ``_parse_crossref_work``
parser, and a ``search_crossref`` entry point with ``rows``/``offset``
pagination and a polite ``mailto`` parameter.

The Crossref ``works`` response wraps results as
``{"message": {"items": [ ...work objects... ]}}``. Work objects expose
``DOI``, ``title`` (list), ``abstract`` (JATS XML), ``author`` (list of
``{given, family, affiliation}``), ``issued.date-parts``,
``container-title`` (list), ``is-referenced-by-count``, and ``URL``.

All functions accept an injectable ``base_url`` for testing with
pytest-httpserver. ``search_crossref`` is graceful: on any network error or
non-200 status it logs and returns the results collected so far (``[]`` if
none) and never raises to the caller.

API reference: https://api.crossref.org/swagger-ui/index.html
"""

from __future__ import annotations

import html
import logging
import re
from typing import Callable, Optional

import requests

from .http import request_with_retry
from .models import Author, Paper
from .search_result import SearchResult, page_total, response_json, response_object

logger = logging.getLogger(__name__)

# Default API base URL (the works endpoint is f"{base_url}/works").
CROSSREF_API_URL = "https://api.crossref.org"

# Pagination settings. Crossref permits up to 1000 rows per request.
CROSSREF_PAGE_SIZE = 1000

# Matches any XML/JATS tag, e.g. "<jats:p>" or "</jats:italic>".
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_jats(raw: str) -> str:
    """Strip JATS/XML markup from a Crossref abstract.

    Crossref stores abstracts as JATS XML (e.g. ``<jats:p>Text</jats:p>``).
    This removes all tags, unescapes XML/HTML entities, and collapses runs of
    whitespace into single spaces.

    Args:
        raw: Raw abstract string, possibly containing JATS markup.

    Returns:
        Plain-text abstract with markup removed and whitespace normalized.
    """
    if not raw:
        return ""
    without_tags = _TAG_RE.sub(" ", raw)
    unescaped = html.unescape(without_tags)
    return " ".join(unescaped.split())


def _extract_year(item: dict) -> Optional[int]:
    """Extract the publication year from a Crossref work's ``issued`` field.

    Crossref encodes dates as ``{"date-parts": [[year, month, day]]}``. The
    ``date-parts`` list may be missing, empty, or contain an empty inner list
    (``[[]]``) when no date is known.

    Args:
        item: Crossref work object.

    Returns:
        Year as an int, or None if it cannot be resolved.
    """
    issued = item.get("issued")
    if not isinstance(issued, dict):
        return None
    date_parts = issued.get("date-parts")
    if not isinstance(date_parts, list) or not date_parts:
        return None
    first = date_parts[0]
    if not isinstance(first, list) or not first:
        return None
    year = first[0]
    if isinstance(year, int):
        return year
    return None


def _extract_authors(item: dict) -> list[Author]:
    """Build the author list from a Crossref work's ``author`` array.

    Each Crossref author has optional ``given``/``family`` (personal) or
    ``name`` (organizational). Affiliation comes from
    ``author[i].affiliation[0].name`` when present. Authors with no resolvable
    name are skipped.

    Args:
        item: Crossref work object.

    Returns:
        List of Author objects (possibly empty).
    """
    authors: list[Author] = []
    for entry in item.get("author", []) or []:
        if not isinstance(entry, dict):
            continue

        org_name = entry.get("name")
        if org_name:
            name = str(org_name).strip()
        else:
            given = (entry.get("given") or "").strip()
            family = (entry.get("family") or "").strip()
            name = f"{given} {family}".strip()

        if not name:
            continue

        affiliation: Optional[str] = None
        affil_list = entry.get("affiliation")
        if isinstance(affil_list, list) and affil_list:
            first_affil = affil_list[0]
            if isinstance(first_affil, dict) and first_affil.get("name"):
                affiliation = first_affil["name"]

        authors.append(Author(name=name, affiliation=affiliation))
    return authors


def _first_str(value: object) -> Optional[str]:
    """Return the first non-empty string from a Crossref list-valued field.

    Crossref returns ``title`` and ``container-title`` as lists of strings.

    Args:
        value: The raw field value (expected to be a list).

    Returns:
        The first nonblank string, or None.
    """
    if isinstance(value, list):
        for element in value:
            if isinstance(element, str) and element.strip():
                return element
    return None


def _parse_crossref_work(item: dict) -> Paper:
    """Parse a single Crossref ``message.items`` object into a Paper.

    Args:
        item: Dictionary representing one Crossref work.

    Returns:
        Paper populated from the Crossref fields. Pure: performs no I/O.
    """
    title = _first_str(item.get("title")) or ""
    abstract = _strip_jats(item.get("abstract") or "")
    authors = _extract_authors(item)
    year = _extract_year(item)
    doi = item.get("DOI")
    venue = _first_str(item.get("container-title"))

    citation_count = item.get("is-referenced-by-count")
    if not isinstance(citation_count, int):
        citation_count = 0

    url = item.get("URL")
    pdf_url = url if url else None
    license_url = None
    raw_licenses = item.get("license")
    if isinstance(raw_licenses, list):
        for raw_license in raw_licenses:
            if isinstance(raw_license, dict) and raw_license.get("URL"):
                license_url = str(raw_license["URL"])
                break

    return Paper(
        title=title,
        abstract=abstract,
        authors=authors,
        year=year,
        doi=doi,
        venue=venue,
        citation_count=citation_count,
        pdf_url=pdf_url,
        license_url=license_url,
    )


def search_crossref(
    query: str,
    *,
    base_url: str = CROSSREF_API_URL,
    max_results: int = 100,
    mailto: Optional[str] = None,
    rows_per_page: int = CROSSREF_PAGE_SIZE,
    session: Optional[requests.Session] = None,
    delay_override: Optional[Callable[[float], None]] = None,
) -> SearchResult:
    """Search Crossref for works matching a free-text query.

    Pages through results with a fixed ``rows`` window and an advancing
    ``offset`` until ``max_results`` is reached or the API stops returning full
    pages. Graceful by contract: any network error or non-200 status is logged
    and the results collected so far are returned (``[]`` if none) — this
    function never raises for transport or HTTP problems.

    Args:
        query: Free-text search query.
        base_url: API base URL (injectable for testing). The ``works`` endpoint
            is ``f"{base_url}/works"``.
        max_results: Maximum number of results to retrieve.
        mailto: Optional contact email for Crossref's polite pool. Included as a
            query parameter only when provided.
        rows_per_page: Number of rows requested per page. Defaults to the
            Crossref maximum; lower values force multi-page traversal. The final
            page may request fewer rows so the total never exceeds max_results.
        session: Optional requests.Session for connection reuse.
        delay_override: Optional sleep function (test injection).

    Returns:
        List of Paper objects (possibly empty).
    """
    http = session or requests.Session()
    all_papers = SearchResult()
    works_url = f"{base_url}/works"
    window = max(1, min(rows_per_page, CROSSREF_PAGE_SIZE))

    try:
        offset = 0
        total = None
        page_num = 0

        while offset < max_results:
            page_size = min(window, max_results - offset)
            page_num += 1

            params: dict = {
                "query": query,
                "rows": page_size,
                "offset": offset,
            }
            if mailto:
                params["mailto"] = mailto

            logger.info(
                "Crossref page %d: fetching %d results at offset %d (total so far: %d, target: %d)",
                page_num,
                page_size,
                offset,
                len(all_papers),
                max_results,
            )

            try:
                response = request_with_retry(
                    http,
                    "GET",
                    works_url,
                    params=params,
                    delay_override=delay_override,
                    stats=all_papers.http,
                )
                payload = response_object(response_json(response))
                message = response_object(payload.get("message"))
                items, received = all_papers.response_page(message, "items", page_size)
                all_papers.collect(items, _parse_crossref_work)
                total = page_total(message.get("total-results"), total)
                offset += received
                if received > page_size and (total is None or offset <= total):
                    all_papers.truncate("overfull_page")
                    break
                if total is not None and offset >= total:
                    if offset > total:
                        all_papers.truncate("inconsistent_total")
                    break
                if received < page_size:
                    if total is not None and offset < total:
                        all_papers.truncate("short_page")
                    break
            except (requests.RequestException, ValueError, TypeError, AttributeError, LookupError) as exc:
                all_papers.fail(exc)
                logger.warning("Crossref search stopped early: %s", all_papers.detail)
                break
    finally:
        if session is None:
            http.close()

    logger.info(
        "Crossref search complete: %d total papers for query '%s'",
        len(all_papers),
        query[:80],
    )
    return all_papers
