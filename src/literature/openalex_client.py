"""OpenAlex API client.

Provides functions to search works and retrieve work details via the
OpenAlex API. All functions accept an injectable base_url for testing
with pytest-httpserver.

Includes cursor-based pagination for comprehensive result retrieval,
retry with exponential backoff on HTTP errors, and structured logging.

API reference: https://docs.openalex.org/
"""

from __future__ import annotations

import logging
from typing import Optional, Callable

import requests

from .http import request_with_retry
from .models import Author, Paper
from .search_result import SearchResult, page_total, response_json

logger = logging.getLogger(__name__)

# Default API base URL
OPENALEX_API_URL = "https://api.openalex.org"

# Pagination settings
OPENALEX_PAGE_SIZE = 200  # OpenAlex max per_page


def _reconstruct_abstract(inverted_index: dict) -> str:
    """Reconstruct full abstract text from OpenAlex inverted index format.

    OpenAlex stores abstracts as an inverted index mapping each word to a
    list of positional indices. This function reverses that to produce
    readable text.

    Args:
        inverted_index: Dictionary mapping words to position lists.
            Example: {"The": [0], "free": [1], "energy": [2]}

    Returns:
        Reconstructed abstract as a single string.
    """
    if not inverted_index:
        return ""

    # Build list of (position, word) tuples
    position_words: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        for pos in positions:
            position_words.append((pos, word))

    # Sort by position and join
    position_words.sort(key=lambda x: x[0])
    return " ".join(word for _, word in position_words)


def _parse_openalex_work(data: dict) -> Paper:
    """Parse an OpenAlex work JSON object into a Paper.

    Args:
        data: Dictionary from the OpenAlex API representing a work.

    Returns:
        Paper object populated from the API data.
    """
    # Title
    title = data.get("display_name") or data.get("title") or ""

    # Abstract
    abstract = ""
    inverted_index = data.get("abstract_inverted_index")
    if inverted_index:
        abstract = _reconstruct_abstract(inverted_index)

    # Authors from authorships
    authors: list[Author] = []
    for authorship in data.get("authorships", []) or []:
        author_data = authorship.get("author", {})
        name = author_data.get("display_name", "")
        if name:
            # Extract first institution if available
            institutions = authorship.get("institutions", [])
            affiliation = None
            if institutions and institutions[0].get("display_name"):
                affiliation = institutions[0]["display_name"]
            orcid = author_data.get("orcid")
            if orcid and orcid.startswith("https://orcid.org/"):
                orcid = orcid.replace("https://orcid.org/", "")
            authors.append(Author(name=name, affiliation=affiliation, orcid=orcid))

    # DOI: OpenAlex prefixes with https://doi.org/
    doi = data.get("doi")
    if doi and doi.startswith("https://doi.org/"):
        doi = doi.replace("https://doi.org/", "")

    # OpenAlex ID
    openalex_id = data.get("id")

    # Year
    year = data.get("publication_year")

    # Citation count
    citation_count = data.get("cited_by_count") or 0

    # Venue / primary location
    venue = None
    primary_location = data.get("primary_location")
    if primary_location:
        source = primary_location.get("source")
        if source:
            venue = source.get("display_name")

    # References from referenced_works
    references = []
    for ref_url in data.get("referenced_works", []) or []:
        if isinstance(ref_url, str):
            # Extract the OpenAlex work ID from the URL
            ref_id = ref_url.split("/")[-1] if "/" in ref_url else ref_url
            references.append(f"openalex:{ref_id}")

    # Open access status and PDF URL
    oa_data = data.get("open_access") or {}
    is_open_access = oa_data.get("is_oa")
    pdf_url = None
    full_text_source = None

    # Try oa_url first, then best_oa_location for PDF
    oa_url = oa_data.get("oa_url")
    if oa_url and oa_url.endswith(".pdf"):
        pdf_url = oa_url

    best_oa = data.get("best_oa_location") or {}
    if not pdf_url and best_oa.get("pdf_url"):
        pdf_url = best_oa["pdf_url"]
    elif not pdf_url and best_oa.get("url"):
        # Landing page URL as fallback (not direct PDF)
        pass

    license_value = best_oa.get("license") or oa_data.get("license")
    license_name = str(license_value) if license_value else None
    license_url_value = best_oa.get("license_id") or oa_data.get("license_id")
    license_url = str(license_url_value) if license_url_value else None

    # Determine full_text_source from location type
    if pdf_url:
        source_obj = best_oa.get("source") or {}
        source_type = source_obj.get("type", "")
        if source_type == "repository":
            full_text_source = "repository"
        elif source_type == "journal":
            full_text_source = "publisher"
        else:
            full_text_source = "openalex"

    return Paper(
        title=title,
        abstract=abstract,
        authors=authors,
        year=year,
        doi=doi,
        openalex_id=openalex_id,
        venue=venue,
        citation_count=citation_count,
        references=references,
        pdf_url=pdf_url,
        is_open_access=is_open_access,
        full_text_source=full_text_source,
        license=license_name,
        license_url=license_url,
    )


def search_openalex(
    query: str,
    max_results: int = 100,
    base_url: str = OPENALEX_API_URL,
    session: Optional[requests.Session] = None,
    delay_override: Optional[Callable[[float], None]] = None,
) -> SearchResult:
    """Search OpenAlex for works matching a query.

    Uses cursor-based pagination to retrieve results beyond the first
    page. Each page respects rate limits and retries on HTTP errors.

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
        cursor = "*"  # OpenAlex initial cursor value
        seen_cursors = {cursor}
        total = None
        page_num = 0

        scanned = 0
        while scanned < max_results:
            page_size = min(OPENALEX_PAGE_SIZE, max_results - scanned)
            page_num += 1

            params = {
                "search": query,
                "per_page": page_size,
                "cursor": cursor,
            }

            logger.info(
                "OpenAlex page %d: fetching %d results (total so far: %d, target: %d)",
                page_num,
                page_size,
                len(all_papers),
                max_results,
            )

            try:
                response = request_with_retry(
                    http,
                    "GET",
                    f"{base_url}/works",
                    params=params,
                    delay_override=delay_override,
                    stats=all_papers.http,
                )
                payload = response_json(response)
                items, received = all_papers.response_page(payload, "results", page_size)
                all_papers.collect(items, _parse_openalex_work)
                scanned += received

                # A short page may still carry an explicit continuation.
                meta = payload.get("meta", {})
                if not isinstance(meta, dict):
                    raise ValueError("Invalid pagination metadata")
                total = page_total(meta.get("count"), total)
                if total is not None and scanned > total:
                    all_papers.truncate("inconsistent_total")
                    break
                if received > page_size:
                    all_papers.truncate("overfull_page")
                    break
                if scanned >= max_results:
                    break
                next_cursor = all_papers.next_cursor(
                    meta.get("next_cursor"), seen_cursors, received=received, total=total, scanned=scanned
                )
                if next_cursor is None:
                    break
                cursor = next_cursor
            except (requests.RequestException, ValueError, TypeError, AttributeError, LookupError) as exc:
                all_papers.fail(exc)
                logger.warning("OpenAlex search stopped early: %s", all_papers.detail)
                break
    finally:
        if session is None:
            http.close()

    logger.info("OpenAlex search complete: %d total papers for query '%s'", len(all_papers), query[:80])
    return all_papers


def get_work_by_doi(
    doi: str,
    base_url: str = OPENALEX_API_URL,
    session: Optional[requests.Session] = None,
) -> Paper:
    """Retrieve a single work by its DOI.

    Args:
        doi: Digital Object Identifier (e.g., "10.1038/nrn2787").
        base_url: API base URL (injectable for testing).
        session: Optional requests.Session for connection reuse.

    Returns:
        Paper object with metadata from OpenAlex.

    Raises:
        requests.HTTPError: If the API returns a non-200 status (e.g. 404).
    """
    url = f"{base_url}/works/https://doi.org/{doi}"

    http = session or requests.Session()
    try:
        response = request_with_retry(http, "GET", url, params={})
    finally:
        if session is None:
            http.close()

    logger.debug("Retrieved work by DOI: %s", doi)
    return _parse_openalex_work(response_json(response))
