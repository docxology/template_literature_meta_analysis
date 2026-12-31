from __future__ import annotations

import socket
from datetime import UTC, datetime
from threading import Event

import pytest
import requests
from werkzeug.wrappers import Response

from template_literature_meta_analysis.literature.http import (
    RequestStats,
    _retry_after_seconds,
    build_politeness_receipt,
    request_with_retry,
)
from template_literature_meta_analysis.literature.search_result import SearchResult


def test_request_with_retry_recovers_from_503(httpserver) -> None:
    calls = {"n": 0}

    def handler(_request):
        calls["n"] += 1
        return Response("err", status=503) if calls["n"] == 1 else Response("{}", status=200)

    httpserver.expect_request("/ping").respond_with_handler(handler)
    resp = request_with_retry(
        requests.Session(), "GET", httpserver.url_for("/ping"), delay_override=lambda _s: None, max_retries=2
    )
    assert resp.status_code == 200 and calls["n"] == 2


def test_politeness_receipt_is_bounded_and_typed() -> None:
    receipt = build_politeness_receipt(timeout_seconds=10, max_retries=2)
    assert receipt["schema_version"] == "template-literature-politeness-v1"
    assert receipt["retryable_statuses"] == [429, 500, 502, 503, 504]


def test_politeness_receipt_rejects_unbounded_values() -> None:
    with pytest.raises(ValueError):
        build_politeness_receipt(timeout_seconds=0, max_retries=2)
    with pytest.raises(ValueError):
        build_politeness_receipt(timeout_seconds=10, max_retries=-1)

    with pytest.raises(ValueError):
        build_politeness_receipt(timeout_seconds=float("nan"))
    with pytest.raises(ValueError):
        build_politeness_receipt(timeout_seconds=10, retry_base_seconds=float("inf"))


def test_retry_after_http_date_and_malformed_hints() -> None:
    now = datetime(1994, 11, 6, 8, 49, 30, tzinfo=UTC)
    assert _retry_after_seconds("Sun, 06 Nov 1994 08:49:37 GMT", now=now) == 7
    assert _retry_after_seconds("Sun Nov  6 08:49:37 1994", now=now) == 7
    assert _retry_after_seconds("Sun, 06 Nov 1994 08:00:00 GMT", now=now) == 0
    assert _retry_after_seconds(" 12 ") == 12
    assert _retry_after_seconds("9" * 5000) > 30
    for hint in (None, "", "-4", "0.25", "not a date", "x" * 200):
        assert _retry_after_seconds(hint) is None


def test_retry_after_is_a_minimum_and_invalid_hints_use_backoff(httpserver) -> None:
    httpserver.expect_ordered_request("/page").respond_with_data("", status=429, headers={"Retry-After": "7"})
    httpserver.expect_ordered_request("/page").respond_with_data("", status=503, headers={"Retry-After": "bad"})
    httpserver.expect_ordered_request("/page").respond_with_json({"results": []})
    delays = []
    statuses = []
    stats = RequestStats()
    with requests.Session() as session:
        response = request_with_retry(
            session, "get", httpserver.url_for("/page"), delay_override=delays.append,
            on_retry=statuses.append, stats=stats,
        )
    assert response.json() == {"results": []}
    assert statuses == [429, 503] and delays[0] == 7
    assert 2 <= delays[1] <= 2.5
    assert (stats.attempts, stats.retries, stats.rate_limit_hits, stats.http_status) == (3, 2, 1, 200)
    assert stats.retry_after_seen and not stats.retry_exhausted and not stats.retry_after_exceeded


def test_get_attempt_cap_survives_larger_caller_budget(httpserver) -> None:
    httpserver.expect_request("/busy").respond_with_data("busy", status=503)
    delays = []
    stats = RequestStats()
    with requests.Session() as session, pytest.raises(requests.HTTPError) as failed:
        request_with_retry(
            session, "GET", httpserver.url_for("/busy"), max_retries=99, stats=stats, delay_override=delays.append
        )
    assert failed.value.response.status_code == 503
    assert (stats.attempts, stats.retries, stats.retry_exhausted) == (3, 2, True)
    first, second = delays
    assert 1 <= first <= 1.5 and 2 <= second <= 2.5
    assert build_politeness_receipt(timeout_seconds=30, max_retries=99)["max_attempts_per_request"] == 3


def test_post_never_replays_even_with_retry_after(httpserver) -> None:
    httpserver.expect_request("/submit", method="POST").respond_with_data(
        "", status=429, headers={"Retry-After": "2"}
    )
    delays = []
    stats = RequestStats()
    with requests.Session() as session, pytest.raises(requests.HTTPError) as failed:
        request_with_retry(
            session, "POST", httpserver.url_for("/submit"), delay_override=delays.append, stats=stats
        )
    assert failed.value.response.status_code == 429
    assert stats.attempts == stats.rate_limit_hits == 1
    assert stats.retry_after_seen and not stats.retry_exhausted
    assert stats.retries == 0 and delays == []


def test_transport_kinds_preserve_no_response_and_hide_exception_text() -> None:
    for exc, kind in [
        (requests.ConnectTimeout("sensitive"), "timeout"),
        (requests.ConnectionError("sensitive"), "transport"),
        (requests.exceptions.JSONDecodeError("sensitive", "data", 0), "parse_error"),
        (RuntimeError("sensitive"), "unexpected"),
    ]:
        papers = SearchResult()
        papers.fail(exc)
        assert (papers.status, papers.outcome, papers.error_kind) == ("error", "degraded", kind)
        assert papers.http.http_status is None and "sensitive" not in papers.detail


def test_transport_exhaustion_clears_prior_page_status(httpserver) -> None:
    httpserver.expect_ordered_request("/first").respond_with_json({"page": 1})
    stats = RequestStats()
    waits = []
    with requests.Session() as session, socket.socket() as reserved:
        session.trust_env = False
        first = request_with_retry(session, "GET", httpserver.url_for("/first"), stats=stats)
        assert first.json() == {"page": 1} and stats.http_status == 200

        # Reserve a loopback port without listening so no other service can answer.
        reserved.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{reserved.getsockname()[1]}/next"
        with pytest.raises(requests.ConnectionError):
            request_with_retry(session, "GET", url, timeout=1, delay_override=waits.append, stats=stats)
    assert (stats.attempts, stats.retries, stats.rate_limit_hits) == (4, 2, 0)
    assert stats.retry_exhausted and stats.http_status is None
    first_wait, second_wait = waits
    assert 1 <= first_wait <= 1.5 and 2 <= second_wait <= 2.5


@pytest.mark.parametrize(("method", "status"), [("GET", 302), ("POST", 307), ("POST", 308)])
def test_redirect_is_terminal_even_with_a_broken_body(httpserver, method: str, status: int) -> None:
    reply = Response("short", status=status, headers={"Location": "/replay", "Retry-After": "90"})
    reply.content_length = 100
    httpserver.expect_ordered_request("/start", method=method).respond_with_response(reply)
    waits = []
    stats = RequestStats()
    with requests.Session() as session, pytest.raises(requests.HTTPError) as failed:
        request_with_retry(
            session, method, httpserver.url_for("/start"), stats=stats, delay_override=waits.append,
            data=b"payload" if method == "POST" else None,
        )
    assert failed.value.response.status_code == stats.http_status == status
    assert failed.value.response.raw.closed
    assert stats.retry_after_seen and waits == [] and not stats.retry_exhausted
    assert (stats.attempts, stats.retries) == (1, 0)
    assert [(request.method, request.path) for request, _ in httpserver.log] == [(method, "/start")]


@pytest.mark.parametrize("status", [429, 503, 200])
def test_retry_after_survives_premature_body_close(httpserver, status: int) -> None:
    # Set the length after creating the response. Werkzeug closes the
    # connection after sending only the short body, even for HTTP 200.
    reply = Response(b"short", status=status, headers={"Retry-After": "7"})
    reply.content_length = 100
    httpserver.expect_ordered_request("/page").respond_with_response(reply)
    httpserver.expect_ordered_request("/page").respond_with_json({"data": ["complete"]})
    waits, statuses = [], []
    stats = RequestStats()
    with requests.Session() as session:
        response = request_with_retry(
            session, "GET", httpserver.url_for("/page"), stats=stats,
            delay_override=waits.append, on_retry=statuses.append,
        )
    assert response.json() == {"data": ["complete"]}
    assert statuses == [status] and waits == [7]
    assert stats.retry_after_seen and not stats.retry_exhausted and not stats.retry_after_exceeded
    assert (stats.attempts, stats.retries, stats.http_status) == (2, 1, 200)
    assert stats.rate_limit_hits == (1 if status == 429 else 0)


def test_explicit_stream_leaves_body_errors_to_the_reader(httpserver) -> None:
    reply = Response(b"short")
    reply.content_length = 100
    httpserver.expect_ordered_request("/stream").respond_with_response(reply)
    stats = RequestStats()
    with requests.Session() as session:
        with request_with_retry(session, "GET", httpserver.url_for("/stream"), stats=stats, stream=True) as response:
            assert response.status_code == 200
            with pytest.raises(requests.exceptions.ChunkedEncodingError):
                _ = response.content
    assert (stats.http_status, stats.attempts, stats.retries) == (200, 1, 0)
    assert not stats.retry_exhausted


def test_body_read_timeout_is_not_a_generic_connection_failure(httpserver) -> None:
    release = Event()

    def slow_body():
        yield b"start"
        release.wait(timeout=5)
        yield b"end"

    httpserver.expect_ordered_request("/slow").respond_with_response(Response(slow_body()))
    result = SearchResult()
    try:
        with requests.Session() as session, pytest.raises(requests.ConnectionError) as failed:
            request_with_retry(
                session, "GET", httpserver.url_for("/slow"), timeout=0.5, max_retries=0, stats=result.http
            )
    finally:
        release.set()
    result.fail(failed.value)
    assert (result.status, result.outcome, result.error_kind) == ("error", "degraded", "timeout")
    assert (result.http.attempts, result.http.http_status, result.http.retries) == (1, 200, 0)
    assert result.http.retry_exhausted and result.truncated_reason == "timeout"
