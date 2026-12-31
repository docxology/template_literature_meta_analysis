"""Semantic Scholar Graph API client.

Provides functions to search papers, retrieve paper details, and
fetch citation relationships via the Semantic Scholar API. All
functions accept an injectable base_url for testing with pytest-httpserver.

Includes pagination via offset, retry with exponential backoff and jitter
on transient responses, and structured logging throughout.

API reference: https://api.semanticscholar.org/api-docs/graph
"""

from __future__ import annotations

import logging
from typing import Optional, Callable

import requests

from .http import request_with_retry
from .models import Author, Citation, Paper
from .search_result import SearchResult, page_total, response_json

logger = logging.getLogger(__name__)

# Default API base URL
S2_API_URL = "https://api.semanticscholar.org/graph/v1"

# Fields we request from the API
PAPER_FIELDS = "title,abstract,authors,year,externalIds,citationCount,venue,references,isOpenAccess,openAccessPdf"
CITATION_FIELDS = "title,authors,year,externalIds"

# Pagination
S2_PAGE_SIZE = 100


def _parse_s2_paper(data: dict) -> Paper:
    """Parse a Semantic Scholar paper JSON object into a Paper.

    Args:
        data: Dictionary from the S2 API representing a paper.

    Returns:
        Paper object populated from the API data.
    """
    # Authors
    authors = []
    for a in data.get("authors", []) or []:
        name = a.get("name") or a.get("authorId", "Unknown")
        authors.append(Author(name=name))

    # External IDs
    ext_ids = data.get("externalIds") or {}
    doi = ext_ids.get("DOI")
    arxiv_id = ext_ids.get("ArXiv")

    # References (list of paper IDs)
    references = []
    for ref in data.get("references", []) or []:
        if isinstance(ref, dict) and ref.get("paperId"):
            references.append(f"s2:{ref['paperId']}")
        elif isinstance(ref, str):
            references.append(f"s2:{ref}")

    # Open access and PDF URL
    is_open_access = data.get("isOpenAccess")
    pdf_url = None
    full_text_source = None
    oa_pdf = data.get("openAccessPdf")
    if isinstance(oa_pdf, dict) and oa_pdf.get("url"):
        pdf_url = oa_pdf["url"]
        full_text_source = "semantic_scholar"

    return Paper(
        title=data.get("title") or "",
        abstract=data.get("abstract") or "",
        authors=authors,
        year=data.get("year"),
        doi=doi,
        arxiv_id=arxiv_id,
        s2_id=data.get("paperId"),
        venue=data.get("venue") or None,
        citation_count=data.get("citationCount") or 0,
        references=references,
        pdf_url=pdf_url,
        is_open_access=is_open_access,
        full_text_source=full_text_source,
    )


def search_semantic_scholar(
    query: str,
    max_results: int = 100,
    base_url: str = S2_API_URL,
    session: Optional[requests.Session] = None,
    delay_override: Optional[Callable[[float], None]] = None,
) -> SearchResult:
    """Search Semantic Scholar for papers matching a query.

    Automatically paginates via offset when max_results exceeds the
    per-page limit (100 per page). Retries transient GET failures
    with exponential backoff and jitter.

    Args:
        query: Free-text search query.
        max_results: Maximum number of results to retrieve.
        base_url: API base URL (injectable for testing).
        session: Optional requests.Session for connection reuse.

    Returns:
        Collected papers with failure diagnostics if a page could not be read.
    """
    http = session or requests.Session()
    all_papers = SearchResult()

    try:
        offset = 0
        total = None
        page_num = 0

        while offset < max_results:
            page_size = min(S2_PAGE_SIZE, max_results - offset)
            page_num += 1

            params = {
                "query": query,
                "offset": offset,
                "limit": page_size,
                "fields": PAPER_FIELDS,
            }

            logger.info(
                "S2 page %d: fetching %d results (offset %d, target %d)",
                page_num,
                page_size,
                offset,
                max_results,
            )

            try:
                response = request_with_retry(
                    http,
                    "GET",
                    f"{base_url}/paper/search",
                    params=params,
                    delay_override=delay_override,
                    stats=all_papers.http,
                )
                result = response_json(response)
                items, received = all_papers.response_page(result, "data", page_size)
                current = result.get("offset", offset)
                if type(current) is not int or current != offset:
                    all_papers.truncate("invalid_offset")
                    break
                all_papers.collect(items, _parse_s2_paper)
                # Offsets count actual rows, even when a provider sends a short page.
                end = offset + received
                total = page_total(result.get("total"), total)
                next_offset = result.get("next")
                if next_offset is not None and (
                    type(next_offset) is not int or next_offset != end or next_offset <= offset
                ):
                    all_papers.truncate("invalid_offset")
                    break
                if received > page_size and (total is None or end <= total):
                    all_papers.truncate("overfull_page")
                    break
                if total is not None and end >= total:
                    if end > total:
                        all_papers.truncate("inconsistent_total")
                    elif next_offset is not None:
                        all_papers.truncate("contradictory_continuation")
                    break
                if end >= max_results:
                    break
                if next_offset is None and received < page_size:
                    if total is not None and end < total:
                        all_papers.truncate("short_page")
                    break
                offset = end
            except (requests.RequestException, ValueError, TypeError, AttributeError, LookupError) as exc:
                all_papers.fail(exc)
                logger.warning("S2 search stopped early: %s", all_papers.detail)
                break
    finally:
        if session is None:
            http.close()

    logger.info("S2 search complete: %d total papers for query '%s'", len(all_papers), query[:80])
    return all_papers


def get_paper_details(
    paper_id: str,
    base_url: str = S2_API_URL,
    session: Optional[requests.Session] = None,
) -> Paper:
    """Retrieve detailed metadata for a single paper by ID.

    Args:
        paper_id: Semantic Scholar paper ID, DOI, or arXiv ID.
        base_url: API base URL (injectable for testing).
        session: Optional requests.Session for connection reuse.

    Returns:
        Paper object with full metadata.

    Raises:
        requests.HTTPError: If the API returns a non-200 status (e.g. 404).
    """
    url = f"{base_url}/paper/{paper_id}"
    params = {"fields": PAPER_FIELDS}

    http = session or requests.Session()
    try:
        response = request_with_retry(http, "GET", url, params=params)
    finally:
        if session is None:
            http.close()

    logger.debug("Retrieved paper details for %s", paper_id)
    return _parse_s2_paper(response_json(response))


def get_citations(
    paper_id: str,
    max_results: int = 100,
    base_url: str = S2_API_URL,
    session: Optional[requests.Session] = None,
) -> list[Citation]:
    """Retrieve papers that cite the given paper.

    Args:
        paper_id: Semantic Scholar paper ID.
        max_results: Maximum number of citations to retrieve.
        base_url: API base URL (injectable for testing).
        session: Optional requests.Session for connection reuse.

    Returns:
        List of Citation objects representing citing papers.

    Raises:
        requests.HTTPError: If the API returns a non-200 status.
    """
    url = f"{base_url}/paper/{paper_id}/citations"
    params = {
        "limit": min(max_results, 100),
        "fields": CITATION_FIELDS,
    }

    http = session or requests.Session()
    try:
        response = request_with_retry(http, "GET", url, params=params)
    finally:
        if session is None:
            http.close()

    result = response_json(response)
    citations: list[Citation] = []
    target_id = f"s2:{paper_id}"

    for item in result.get("data", []):
        citing_paper = item.get("citingPaper", {})
        citing_id = citing_paper.get("paperId")
        if citing_id:
            context = item.get("contexts", [None])
            context_text = context[0] if isinstance(context, list) and context else None
            citations.append(
                Citation(
                    source_id=f"s2:{citing_id}",
                    target_id=target_id,
                    context=context_text,
                )
            )

    logger.info("Retrieved %d citations for paper %s", len(citations), paper_id)
    return citations
