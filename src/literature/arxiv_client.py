"""arXiv Atom API search client.

Provides functions to query the arXiv API and parse Atom XML responses
into Paper objects. Supports injectable base_url for testing with
pytest-httpserver.

The arXiv API returns Atom XML. We parse it using xml.etree.ElementTree.
Rate limiting is enforced with a configurable sleep between requests.
Pagination is handled automatically for large result sets.
"""

from __future__ import annotations

import logging
import time
import xml.etree.ElementTree as ET  # noqa: S405 — used only for type hints / ParseError
from datetime import date
from typing import Optional, Callable

from defusedxml.ElementTree import fromstring as _safe_fromstring

import requests

from .http import RequestStats, request_with_retry
from .models import Author, Paper
from .search_result import SearchResult, page_total

logger = logging.getLogger(__name__)

# arXiv Atom XML namespaces
ATOM_NS = "http://www.w3.org/2005/Atom"
ARXIV_NS = "http://arxiv.org/schemas/atom"

# Default API endpoint
ARXIV_API_URL = "https://export.arxiv.org/api/query"

# Rate limit sleep in seconds (arXiv requests 3s between calls)
DEFAULT_RATE_LIMIT_SECONDS = 3.0

# Pagination batch size (arXiv API max per page)
ARXIV_PAGE_SIZE = 100


def parse_arxiv_response(xml_text: str) -> list[Paper]:
    """Parse arXiv Atom XML response into Paper objects.

    Args:
        xml_text: Raw XML string from the arXiv API.

    Returns:
        List of Paper objects parsed from the Atom feed entries.

    Raises:
        ET.ParseError: If the XML is malformed.
        ValueError: If the provider returns an error instead of a result feed.
    """
    papers, _, _, _ = _parse_arxiv_page(xml_text)
    return papers


def _parse_arxiv_page(
    xml_text: str | bytes, limit: int | None = None
) -> tuple[list[Paper], int, str | None, str | None]:
    """Validate the Atom envelope and retain page metadata for the search."""
    root = _safe_fromstring(xml_text)
    if root.tag != f"{{{ATOM_NS}}}feed" or any(
        root.find(f".//{{*}}{name}") is not None for name in ("error", "ERROR")
    ):
        raise ValueError("Expected an arXiv result feed")
    entries = root.findall(f"{{{ATOM_NS}}}entry")
    if not entries and root.findtext(f"{{{ATOM_NS}}}title", "").strip().lower() == "error":
        raise ValueError("arXiv returned an error feed")
    papers: list[Paper] = []
    for entry in entries[:limit]:
        # The API can encode a query error as an Atom entry with HTTP 200.
        identifier = entry.findtext(f"{{{ATOM_NS}}}id", "").strip()
        title = entry.findtext(f"{{{ATOM_NS}}}title", "").strip()
        if "/api/errors" in identifier or (title == "Error" and "/abs/" not in identifier):
            raise ValueError("arXiv returned an error entry")
        paper = _parse_entry(entry)
        if paper is not None:
            papers.append(paper)

    logger.debug("Parsed %d papers from arXiv XML response", len(papers))
    return papers, len(entries), root.findtext("{*}totalResults"), root.findtext("{*}startIndex")


def _parse_entry(entry: ET.Element) -> Optional[Paper]:
    """Parse a single Atom entry element into a Paper.

    Args:
        entry: An Atom <entry> XML element.

    Returns:
        Paper object, or None if the entry lacks a title.
    """
    title_elem = entry.find(f"{{{ATOM_NS}}}title")
    if title_elem is None or title_elem.text is None:
        return None

    title = " ".join(title_elem.text.strip().split())

    # Abstract / summary
    summary_elem = entry.find(f"{{{ATOM_NS}}}summary")
    abstract = ""
    if summary_elem is not None and summary_elem.text:
        abstract = " ".join(summary_elem.text.strip().split())

    # Authors
    authors: list[Author] = []
    for author_elem in entry.findall(f"{{{ATOM_NS}}}author"):
        name_elem = author_elem.find(f"{{{ATOM_NS}}}name")
        if name_elem is not None and name_elem.text:
            affiliation_elem = author_elem.find(f"{{{ARXIV_NS}}}affiliation")
            affiliation = None
            if affiliation_elem is not None and affiliation_elem.text:
                affiliation = affiliation_elem.text.strip()
            authors.append(Author(name=name_elem.text.strip(), affiliation=affiliation))

    # Publication date
    published_elem = entry.find(f"{{{ATOM_NS}}}published")
    pub_date: Optional[date] = None
    year: Optional[int] = None
    if published_elem is not None and published_elem.text:
        date_str = published_elem.text.strip()
        try:
            pub_date = date.fromisoformat(date_str[:10])
            year = pub_date.year
        except ValueError:
            pass

    # arXiv ID from the <id> element
    arxiv_id: Optional[str] = None
    id_elem = entry.find(f"{{{ATOM_NS}}}id")
    if id_elem is not None and id_elem.text:
        raw_id = id_elem.text.strip()
        # Extract ID from URL like http://arxiv.org/abs/2201.06387v1
        if "/abs/" in raw_id:
            arxiv_id = raw_id.split("/abs/")[-1]
            # Strip version suffix for canonical form
            if "v" in arxiv_id:
                arxiv_id = arxiv_id.rsplit("v", 1)[0]

    # DOI from arxiv namespace
    doi: Optional[str] = None
    doi_elem = entry.find(f"{{{ARXIV_NS}}}doi")
    if doi_elem is not None and doi_elem.text:
        doi = doi_elem.text.strip()

    # All arXiv papers are open access with PDF available
    pdf_url = None
    if arxiv_id:
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"

    return Paper(
        title=title,
        abstract=abstract,
        authors=authors,
        year=year,
        doi=doi,
        arxiv_id=arxiv_id,
        publication_date=pub_date,
        pdf_url=pdf_url,
        is_open_access=True,
        full_text_source="arxiv" if arxiv_id else None,
    )


def _fetch_page(
    query: str,
    start: int,
    page_size: int,
    base_url: str,
    session: requests.Session,
    rate_limit_seconds: float,
    delay_override: Optional[Callable[[float], None]] = None,
    stats: RequestStats | None = None,
) -> tuple[list[Paper], int, str | None, str | None]:
    """Fetch a single page of results from the arXiv API with retry.

    Args:
        query: arXiv search query string.
        start: Starting index for pagination.
        page_size: Number of results to request.
        base_url: API endpoint URL.
        session: requests.Session for connection reuse.
        rate_limit_seconds: Seconds to sleep before making the request.
        delay_override: Optional sleep function (test injection).

    Returns:
        Parsed papers, raw entry count, optional total and echoed page offset.

    Raises:
        requests.HTTPError: If all retries are exhausted.
    """
    sleep_fn = delay_override or time.sleep
    params: dict[str, str | int] = {
        "search_query": query,
        "start": start,
        "max_results": page_size,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }

    def wait_for_retry(seconds: float) -> None:
        """Keep the configured pacing interval separate from retry backoff."""
        sleep_fn(seconds)
        if rate_limit_seconds > 0:
            sleep_fn(rate_limit_seconds)

    if rate_limit_seconds > 0:
        sleep_fn(rate_limit_seconds)
    response = request_with_retry(
        session,
        "GET",
        base_url,
        params=params,
        stats=stats,
        delay_override=wait_for_retry,
    )
    return _parse_arxiv_page(response.content, page_size)


def search_arxiv(
    query: str,
    max_results: int = 100,
    base_url: str = ARXIV_API_URL,
    session: Optional[requests.Session] = None,
    rate_limit_seconds: float = DEFAULT_RATE_LIMIT_SECONDS,
    delay_override: Optional[Callable[[float], None]] = None,
    *,
    raise_on_error: bool = True,
) -> SearchResult:
    """Search the arXiv API for papers matching a query.

    Automatically paginates when max_results exceeds the per-page limit
    (100 results per page). Each page request respects rate limits and
    retries on HTTP errors with exponential backoff.

    Args:
        query: arXiv search query string (e.g., 'all:"modafinil"').
        max_results: Maximum number of results to retrieve.
        base_url: API endpoint URL (injectable for testing).
        session: Optional requests.Session for connection reuse.
        rate_limit_seconds: Seconds to sleep before making each request.
        raise_on_error: Preserve direct-call errors. The runner requests partial results.

    Returns:
        List of Paper objects from the search results.

    Raises:
        requests.HTTPError: If the API returns a non-200 status after retries.
        requests.ConnectionError: If the API is unreachable.
    """
    http = session or requests.Session()
    all_papers = SearchResult()

    try:
        start = 0
        total = None
        page_num = 0
        while start < max_results:
            page_size = min(ARXIV_PAGE_SIZE, max_results - start)
            page_num += 1

            logger.info(
                "arXiv page %d: fetching %d results (offset %d, target %d)",
                page_num,
                page_size,
                start,
                max_results,
            )

            page_papers, received, advertised, echoed = _fetch_page(
                query,
                start,
                page_size,
                base_url,
                http,
                rate_limit_seconds,
                delay_override=delay_override,
                stats=all_papers.http,
            )

            if echoed is not None:
                position = echoed.strip()
                if (
                    not position.isascii()
                    or not position.isdecimal()
                    or (position.lstrip("0") or "0") != str(start)
                ):
                    all_papers.truncate("invalid_offset")
                    break
            all_papers.collect(page_papers, lambda paper: paper)
            if min(received, page_size) != len(page_papers):
                all_papers.truncate("invalid_record")
            total = page_total(advertised, total)
            start += received
            if received > page_size and (total is None or start <= total):
                all_papers.truncate("overfull_page")
                break
            if total is not None and start >= total:
                if start > total:
                    all_papers.truncate("inconsistent_total")
                break
            if received < page_size:
                if total is not None and start < total:
                    all_papers.truncate("short_page")
                break
    except (requests.RequestException, ET.ParseError, ValueError, LookupError) as exc:
        if raise_on_error:
            raise
        all_papers.fail(exc)
    finally:
        if session is None:
            http.close()

    logger.info("arXiv search complete: %d total papers for query '%s'", len(all_papers), query[:80])
    return all_papers
