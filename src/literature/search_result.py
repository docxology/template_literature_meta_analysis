"""Per-attempt retrieval outcomes that keep the clients' list interface."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from typing import Literal
from xml.etree.ElementTree import ParseError  # noqa: S405 -- exception type only

import requests
from urllib3.exceptions import ReadTimeoutError

from .http import RequestStats
from .models import Paper

ErrorKind = Literal[
    "rate_limited", "http_error", "auth", "timeout", "transport", "parse_error", "page_limit", "unexpected"
]
TruncationReason = Literal[
    "invalid_record", "invalid_cursor", "invalid_offset", "inconsistent_total", "missing_cursor",
    "contradictory_continuation", "short_page", "empty_page", "incomplete_batch", "page_limit", "overfull_page",
]


def failure_kind(exc: Exception) -> ErrorKind:
    """Classify exceptions without persisting URLs, headers or response text."""
    if isinstance(exc, requests.HTTPError):
        status = exc.response.status_code if exc.response is not None else None
        if status == 429:
            return "rate_limited"
        return "auth" if status in (401, 403) else "http_error"
    # Requests wraps an urllib3 read timeout in ConnectionError during
    # Response.content, unlike a timeout before the headers arrive.
    if isinstance(exc, requests.Timeout) or (
        isinstance(exc, requests.ConnectionError) and exc.args and isinstance(exc.args[0], ReadTimeoutError)
    ):
        return "timeout"
    # requests' JSON decoder exception also inherits RequestException.
    if isinstance(exc, requests.exceptions.JSONDecodeError):
        return "parse_error"
    if isinstance(exc, requests.RequestException):
        return "transport"
    if isinstance(exc, (ParseError, ValueError, TypeError, LookupError, AttributeError, OverflowError)):
        return "parse_error"
    return "unexpected"


def failure_detail(exc: Exception) -> str:
    """Keep exception text, request URLs and provider responses out of receipts."""
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return f"HTTP {exc.response.status_code}"
    return type(exc).__name__


def response_json(response: requests.Response) -> dict:
    """Decode network JSON strictly. Response.text can replace invalid bytes."""
    return json.loads(response.content.decode("utf-8-sig"))


def response_object(payload: object) -> dict:
    """Reject provider errors even when the transport returned HTTP 200."""
    if not isinstance(payload, dict) or payload.get("error") or payload.get("errors"):
        raise ValueError("Invalid search response")
    if str(payload.get("status", "")).lower() in {"error", "failed", "failure"}:
        raise ValueError("Search provider reported an error")
    return payload


def page_total(value: object, previous: int | None = None) -> int | None:
    """Keep an advertised total across pages that omit it."""
    if value is None:
        return previous
    if isinstance(value, str) and value.strip().isdecimal():
        value = int(value)
    if type(value) is not int or value < 0 or (previous is not None and previous != value):
        raise ValueError("Invalid or inconsistent search total")
    return value


class SearchResult(list[Paper]):
    """Keep collected papers and diagnostics together across adapter boundaries."""

    def __init__(self) -> None:
        super().__init__()
        self.status: Literal["ok", "partial", "error"] = "ok"
        self.detail = ""
        self.http = RequestStats()
        self.error_kind: ErrorKind | None = None
        self.truncated_reason: TruncationReason | ErrorKind | None = None

    @property
    def outcome(self) -> Literal["complete", "empty", "degraded"]:
        """Separate genuine zero hits from interrupted scans with no matches."""
        if self.status != "ok":
            return "degraded"
        return "complete" if self else "empty"

    @property
    def retries(self) -> int:
        return self.http.retries

    @property
    def rate_limit_hits(self) -> int:
        return self.http.rate_limit_hits

    def collect[T](
        self,
        items: Iterable[T],
        parse: Callable[[T], Paper],
        *,
        limit: int | None = None,
        include: Callable[[T], bool] | None = None,
    ) -> None:
        """Keep valid neighbors when a provider row cannot be parsed or merged."""
        if limit is not None and len(self) >= limit:
            return
        for item in items:
            try:
                paper = parse(item)
                # These fields are used after dispatch by filtering and deduplication.
                if (
                    not isinstance(paper.title, str)
                    or not paper.title.strip()
                    or not isinstance(paper.abstract, str)
                    or (paper.year is not None and type(paper.year) is not int)
                    or type(paper.citation_count) is not int
                    or paper.citation_count < 0
                    or any(not isinstance(author.name, str) for author in paper.authors)
                    or any(
                        v is not None and not isinstance(v, str)
                        for v in (
                            paper.doi, paper.pmid, paper.arxiv_id, paper.s2_id, paper.openalex_id,
                            paper.venue, paper.pdf_url, paper.full_text_source,
                        )
                    )
                ):
                    raise ValueError("Invalid paper metadata")
                # JSON escapes can decode to lone surrogates. Check the exact
                # persisted shape, including nested authors and references,
                # before matching, computing a title ID or mutating the corpus.
                json.dumps(paper.to_dict(), ensure_ascii=False, allow_nan=False).encode("utf-8")
                if include is not None and not include(item):
                    continue
            except (ValueError, TypeError, AttributeError, LookupError, OverflowError):
                self.truncate("invalid_record")
                continue
            self.append(paper)
            if limit is not None and len(self) >= limit:
                break

    def response_items(self, payload: object, key: str) -> list[dict]:
        """Distinguish an empty result array from missing data or invalid records."""
        records, _ = self.response_page(payload, key)
        return records

    def response_page(self, payload: object, key: str, limit: int | None = None) -> tuple[list[dict], int]:
        """Offsets and request budgets count raw rows, including unusable records."""
        items = response_object(payload).get(key)
        if not isinstance(items, list):
            raise ValueError(f"Missing result array: {key}")
        # Compare the entire provider response with its advertised total.
        # Only the requested prefix is eligible for inclusion in the corpus.
        received = len(items)
        if limit is not None:
            items = items[:limit]
        records = [item for item in items if isinstance(item, dict)]
        if len(records) != len(items):
            self.truncate("invalid_record")
        return records, received

    def next_cursor(
        self, value: object, seen: set[str], *, received: int, total: int | None, scanned: int | None = None
    ) -> str | None:
        """Advance once per distinct cursor while the caller still needs records."""
        if value is None or value == "":
            if total is not None and (len(self) if scanned is None else scanned) < total:
                self.truncate("missing_cursor")
        elif not isinstance(value, str) or not value.strip() or value in seen:
            self.truncate("invalid_cursor")
        elif not received:
            self.truncate("empty_page")
        else:
            try:
                value.encode("utf-8")
            except UnicodeEncodeError:
                self.truncate("invalid_cursor")
                return None
            seen.add(value)
            return value
        return None

    def record_retry(self, status_code: int | None) -> None:
        """Support callers using the original retry callback without transport stats."""
        self.http.retries += 1
        if status_code == 429:
            self.http.rate_limit_hits += 1

    def fail(self, exc: Exception) -> None:
        """A failed later page leaves earlier records usable but incomplete."""
        self.status = "partial" if self else "error"
        self.detail = failure_detail(exc)
        self.error_kind = failure_kind(exc)
        self.truncated_reason = self.error_kind
        if self.http.attempts == 0 and isinstance(exc, requests.HTTPError) and exc.response is not None:
            self.http.http_status = exc.response.status_code
            if self.http.http_status == 429:
                self.http.rate_limit_hits += 1

    def truncate(self, reason: TruncationReason) -> None:
        """A bounded or partially malformed response may have zero matches."""
        if self.truncated_reason is not None:
            return
        self.status = "partial"
        self.detail = reason
        self.error_kind = "page_limit" if reason == "page_limit" else "parse_error"
        self.truncated_reason = reason
