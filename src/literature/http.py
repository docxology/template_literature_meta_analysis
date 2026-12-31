"""Shared HTTP retry policy and per-search transport counters."""

from __future__ import annotations

import math
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Optional

import requests

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
DEFAULT_MAX_RETRIES = 2
DEFAULT_RETRY_BASE_SECONDS = 1.0
JITTER_MAX_SECONDS = 0.5
MAX_RETRY_AFTER_SECONDS = 30.0


@dataclass
class RequestStats:
    """Accumulate one engine's GETs, including pages, batches and retries."""

    attempts: int = 0
    retries: int = 0
    rate_limit_hits: int = 0
    http_status: int | None = None
    retry_after_seen: bool = False
    retry_exhausted: bool = False
    retry_after_exceeded: bool = False


def build_politeness_receipt(
    *,
    timeout_seconds: float,
    max_retries: int = DEFAULT_MAX_RETRIES,
    retry_base_seconds: float = DEFAULT_RETRY_BASE_SECONDS,
    jitter_max_seconds: float = JITTER_MAX_SECONDS,
) -> dict[str, Any]:
    """Describe the effective ceiling for each request, independent of page count."""
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive and finite")
    if type(max_retries) is not int or max_retries < 0:
        raise ValueError("max_retries must be a non-negative integer")
    if any(not math.isfinite(v) or v < 0 for v in (retry_base_seconds, jitter_max_seconds)):
        raise ValueError("backoff values must be finite and non-negative")
    limit = min(max_retries, DEFAULT_MAX_RETRIES)
    return {
        "schema_version": "template-literature-politeness-v1",
        "timeout_seconds": float(timeout_seconds),
        "max_retries": limit,
        "max_attempts_per_request": limit + 1,
        "retry_methods": ["GET"],
        "accepted_status": 200,
        "follow_redirects": False,
        "retryable_statuses": sorted(RETRYABLE_STATUS),
        "backoff": "bounded-exponential-with-jitter",
        "retry_base_seconds": float(retry_base_seconds),
        "jitter_max_seconds": float(jitter_max_seconds),
        "max_retry_after_seconds": MAX_RETRY_AFTER_SECONDS,
    }


def _retry_after_seconds(value: str | None, *, now: datetime | None = None) -> float | None:
    """Parse delta-seconds or an HTTP date. Ignore invalid provider hints."""
    if value is None:
        return None
    value = value.strip()
    if value.isascii() and value.isdecimal():
        # Very long decimal strings also exceed the wait budget.
        return float(value)
    if not value or len(value) > 128:
        return None
    try:
        when = parsedate_to_datetime(value)
        if when.tzinfo is None:  # Obsolete HTTP asctime format uses UTC.
            when = when.replace(tzinfo=UTC)
        return max(0.0, (when - (now or datetime.now(UTC))).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def request_with_retry(
    http: requests.Session,
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 30,
    max_retries: int = DEFAULT_MAX_RETRIES,
    delay_override: Optional[Callable[[float], None]] = None,
    stream: bool = False,
    on_retry: Callable[[int | None], None] | None = None,
    stats: RequestStats | None = None,
    **kwargs: Any,
) -> requests.Response:
    """Return HTTP 200 only. Retry transient GET failures within the per-request budget.

    The default buffers the body here so a failed transfer is retryable. With
    stream=True the caller owns the returned response and subsequent reads.
    """
    policy = build_politeness_receipt(timeout_seconds=timeout, max_retries=max_retries)
    limit = policy["max_retries"]
    is_get = method.upper() == "GET"
    sleep_fn = delay_override or time.sleep
    if stats is None:
        stats = RequestStats()

    def check_headers(response: requests.Response, **_kwargs: Any) -> None:
        # Requests can consume even a disabled redirect's body to prepare
        # Response.next. Inspect and reject it before that step or any read.
        nonlocal retry_after
        stats.http_status = response.status_code
        if response.status_code == 429:
            stats.rate_limit_hits += 1
        hint = response.headers.get("Retry-After")
        stats.retry_after_seen |= hint is not None
        retry_after = _retry_after_seconds(hint)
        if response.status_code != 200:
            response.close()
            raise requests.HTTPError(f"HTTP {response.status_code}", response=response)

    # A request-level list supersedes session hooks in Requests. Keep the
    # caller's success hooks, without mutating either set or allowing replay.
    hooks = kwargs.pop("hooks", None) or {}
    callbacks = hooks.get("response") or http.hooks.get("response", [])
    if callable(callbacks):
        callbacks = [callbacks]
    kwargs["hooks"] = {**hooks, "response": [check_headers, *callbacks]}
    kwargs["allow_redirects"] = False

    for attempt in range(limit + 1):
        stats.attempts += 1
        stats.http_status = None  # Never attribute the preceding page's status to a new attempt.
        retry_after: float | None = None
        try:
            response = http.request(
                method,
                url,
                params=params,
                headers=headers,
                timeout=timeout,
                stream=True,
                **kwargs,
            )
            if not stream:
                with response:
                    _ = response.content
            return response
        except (
            requests.HTTPError,
            requests.Timeout,
            requests.ConnectionError,
            requests.exceptions.ChunkedEncodingError,
            requests.exceptions.ContentDecodingError,
        ) as exc:
            if not is_get or isinstance(exc, requests.exceptions.SSLError):
                raise
            if isinstance(exc, requests.HTTPError) and stats.http_status not in RETRYABLE_STATUS:
                raise
            # A local time budget never licenses retrying before the provider permits it.
            stats.retry_after_exceeded = retry_after is not None and retry_after > MAX_RETRY_AFTER_SECONDS
            stats.retry_exhausted = attempt == limit
            if stats.retry_exhausted or stats.retry_after_exceeded:
                raise

        backoff = DEFAULT_RETRY_BASE_SECONDS * (2**attempt) + random.uniform(0, JITTER_MAX_SECONDS)
        if on_retry is not None:
            on_retry(stats.http_status)
        sleep_fn(max(retry_after or 0.0, backoff))
        stats.retries += 1

    raise RuntimeError("Unreachable retry state")


__all__ = ["RequestStats", "build_politeness_receipt", "request_with_retry"]
