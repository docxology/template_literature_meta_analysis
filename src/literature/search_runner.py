"""Literature search pipeline (multi-source retrieval and corpus persistence)."""

from __future__ import annotations

import argparse
import errno
import json
import logging
import os
import time
from contextlib import suppress
from pathlib import Path
from typing import Callable, Literal, TypedDict
from urllib.parse import urlsplit

from template_literature_meta_analysis.config import resolve_manuscript_dir
from template_literature_meta_analysis.config_loader import load_search_config
from template_literature_meta_analysis.config_validation import require_valid_search_config
from template_literature_meta_analysis.literature.corpus import Corpus
from template_literature_meta_analysis.literature.http import build_politeness_receipt
from template_literature_meta_analysis.literature.models import Paper
from template_literature_meta_analysis.literature.engine_dispatch import dispatch_ordered
from template_literature_meta_analysis.literature.query_router import QueryRouter, query_alternatives
from template_literature_meta_analysis.literature.search_engines import (
    arxiv_search_fn as _arxiv_search_fn,
    biorxiv_search_fn as _biorxiv_search_fn,
    crossref_search_fn as _crossref_search_fn,
    europepmc_search_fn as _europepmc_search_fn,
    openalex_search_fn as _openalex_search_fn,
    pubmed_search_fn as _pubmed_search_fn,
    semantic_scholar_search_fn as _semantic_scholar_search_fn,
    sovietrxiv_search_fn as _sovietrxiv_search_fn,
)
from template_literature_meta_analysis.literature.search_result import ErrorKind, SearchResult, TruncationReason

_RUN_MANIFEST = "retrieval_run_manifest.json"


class RetrievalObservation(TypedDict, total=False):
    """Per-source provenance for a single query, including all pages and retries."""

    source: str
    status: Literal["ok", "partial", "error", "skipped"]
    outcome: Literal["complete", "empty", "degraded", "skipped"]
    error_kind: ErrorKind | None
    http_status: int | None
    attempts: int | None
    retry_after_seen: bool
    retry_after_exceeded: bool
    retry_exhausted: bool
    truncated: bool
    truncated_reason: TruncationReason | ErrorKind | None
    elapsed_ms: int
    returned_count: int
    fetched: int
    new_records: int
    duplicates: int
    detail: str
    elapsed_seconds: float
    rate_limit_hits: int
    retries: int


def _observation(
    source: str,
    result: SearchResult,
    new_records: int,
    elapsed: float,
    *,
    skipped: str | None = None,
) -> RetrievalObservation:
    """Use the same observed counters in the report and manifest."""
    http = result.http
    return {
        "source": source,
        "status": "skipped" if skipped is not None else result.status,
        "outcome": "skipped" if skipped is not None else result.outcome,
        "fetched": len(result),
        "returned_count": len(result),
        "new_records": new_records,
        "duplicates": len(result) - new_records,
        "detail": skipped if skipped is not None else result.detail,
        "error_kind": result.error_kind,
        "truncated": result.truncated_reason is not None,
        "truncated_reason": result.truncated_reason,
        "http_status": http.http_status,
        # Legacy list-returning callables cannot attest how many requests they made.
        "attempts": 0 if skipped is not None else http.attempts or None,
        "retries": http.retries,
        "rate_limit_hits": http.rate_limit_hits,
        "retry_after_seen": http.retry_after_seen,
        "retry_after_exceeded": http.retry_after_exceeded,
        "retry_exhausted": http.retry_exhausted,
        "elapsed_seconds": round(elapsed, 2),
        "elapsed_ms": round(elapsed * 1000),
    }


def _record_skipped(observations: list[RetrievalObservation], source: str, detail: str) -> None:
    observations.append(_observation(source, SearchResult(), 0, 0.0, skipped=detail))


def _receipt_scratch_paths(report: Path) -> tuple[Path, Path]:
    manifest_path = report.with_name(_RUN_MANIFEST)
    return (
        report.with_suffix(report.suffix + ".tmp"),
        manifest_path.with_suffix(manifest_path.suffix + ".tmp"),
    )


def _check_receipt_scratch(report: Path) -> None:
    """Refuse occupied scratch names, including dangling links, before changing the corpus."""
    for scratch in _receipt_scratch_paths(report):
        try:
            scratch.lstat()
        except FileNotFoundError:
            continue
        raise FileExistsError(errno.EEXIST, "Retrieval scratch path already occupied", str(scratch))


def _write_retrieval_report(
    path: Path,
    *,
    query: str,
    max_results: int,
    corpus_records: int,
    run_mode: str,
    observations: list[RetrievalObservation],
    route: dict[str, object] | None = None,
    wait_mode: Literal["normal", "simulated_loopback", "not_attempted"] = "not_attempted",
) -> Path:
    """Persist timestamp-free receipts sharing the same duration measurements."""
    payload = {
        "schema_version": "template-literature-retrieval-report-v1",
        "query": query,
        "max_results_per_engine": max_results,
        "corpus_records": corpus_records,
        "run_mode": run_mode,
        "wait_mode": wait_mode,
        "route": route or {},
        "engines": observations,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary, manifest_temporary = _receipt_scratch_paths(path)
    manifest = {
        "schema_version": "template-literature-retrieval-run-manifest-v1",
        "query": query,
        "max_results_per_engine": max_results,
        "corpus_records": corpus_records,
        "run_mode": run_mode,
        "wait_mode": wait_mode,
        "route": route or {},
        "politeness": build_politeness_receipt(timeout_seconds=30.0),
        "engines": [
            {key: value for key, value in observation.items() if key != "elapsed_seconds"}
            for observation in observations
        ],
    }
    manifest_path = path.with_name(_RUN_MANIFEST)

    # Validate both documents before replacing either prior receipt.
    def encode(document: dict) -> bytes:
        text = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        return (text + "\n").encode("utf-8")

    report_bytes, manifest_bytes = encode(payload), encode(manifest)
    # A previous interruption may have left either scratch name occupied.
    # Prepare both exclusively and clean up only files created by this call.
    pending: dict[Path, os.stat_result] = {}
    try:
        for scratch, content in ((temporary, report_bytes), (manifest_temporary, manifest_bytes)):
            with scratch.open("xb") as stream:
                pending[scratch] = os.fstat(stream.fileno())
                stream.write(content)
        for scratch, target in ((temporary, path), (manifest_temporary, manifest_path)):
            if not os.path.samestat(pending[scratch], scratch.lstat()):
                raise FileExistsError(f"Retrieval scratch file changed: {scratch.name}")
            scratch.replace(target)
            del pending[scratch]
    finally:
        for scratch, identity in pending.items():
            with suppress(FileNotFoundError):
                if os.path.samestat(identity, scratch.lstat()):
                    scratch.unlink()
    return path


def search_source(
    source_name: str,
    search_fn: Callable[..., list[Paper]],
    query: str,
    max_results: int,
    corpus: Corpus,
    logger: logging.Logger,
    *,
    observations: list[RetrievalObservation] | None = None,
) -> str | None:
    """Search one API source and merge papers into *corpus*."""
    if max_results <= 0:
        if observations is not None:
            _record_skipped(observations, source_name, "non_positive_limit")
        return None
    t0 = time.monotonic()
    result = SearchResult()
    before_count = len(corpus)
    merged = 0
    try:
        logger.info("Searching %s for: %s (max %d)", source_name, query[:80], max_results)
        papers = search_fn(query, max_results=max_results)
        if isinstance(papers, SearchResult):
            result = papers
        else:
            result.collect(papers, lambda paper: paper)
        for paper in result:
            corpus.add(paper)
            merged += 1
    except Exception as exc:  # noqa: BLE001 -- keep each engine failure local
        # Only the prefix actually merged can contribute new records or duplicates.
        failed = SearchResult()
        failed.http = result.http
        failed.extend(result[:merged])
        failed.fail(exc)
        result = failed
        logger.error("  %s search failed: %s", source_name, result.detail)

    elapsed = time.monotonic() - t0
    new_papers = len(corpus) - before_count
    logger.info(
        "  %s (%s): %d fetched, %d new, %d duplicates (%.1fs)",
        source_name,
        result.status,
        len(result),
        new_papers,
        len(result) - new_papers,
        elapsed,
    )
    if observations is not None:
        observations.append(_observation(source_name, result, new_papers, elapsed))
    if result.status == "error":
        return None
    suffix = ", partial" if result.status == "partial" else ""
    return f"{source_name} ({len(result)} papers, {new_papers} new{suffix})"


def apply_relevance_filter(
    corpus: Corpus,
    keywords: list[str],
    logger: logging.Logger,
    *,
    fallback_query: str | None = None,
) -> None:
    """Drop papers whose title+abstract lack any *keywords*.

    Keywords are matched case-insensitively: the paper text is lower-cased AND so
    are the keywords, so a configured keyword like ``"ADHD"`` or ``"Sleep
    Deprivation"`` matches regardless of case. With no keyword list the
    runner may supply the original query as a fallback. Without either
    source, leave the corpus unchanged.
    """
    alternatives = [[kw.lower()] for kw in keywords if kw and kw.strip()]
    if not keywords and fallback_query:
        # A Boolean query is not itself a literal relevance keyword.
        groups = query_alternatives(fallback_query)
        if len(groups) > 1 or '"' in fallback_query or " AND " in fallback_query.upper():
            alternatives = groups
        else:
            alternatives = [[" ".join(fallback_query.lower().split())]]
    if not alternatives:
        logger.warning(
            "Relevance filter: no usable keywords configured — skipping filter "
            "(all %d papers retained) to avoid silently emptying the corpus.",
            len(corpus),
        )
        return

    pre_filter = len(corpus)
    to_remove: list[str] = []
    for paper in corpus.papers:
        text = (paper.title + " " + paper.abstract).lower()
        if fallback_query and not keywords:
            text = " ".join(text.split())
        if not any(all(term in text for term in group) for group in alternatives):
            to_remove.append(paper.canonical_id)
    for cid in to_remove:
        corpus.remove(cid)
    if to_remove:
        logger.info(
            "Relevance filter: removed %d off-topic papers (%d → %d)",
            len(to_remove),
            pre_filter,
            len(corpus),
        )
    if pre_filter and len(corpus) == 0:
        logger.warning(
            "Relevance filter removed ALL %d papers — check that relevance_keywords "
            "(%s) actually occur in the retrieved corpus.",
            pre_filter,
            alternatives,
        )


def _loopback_endpoint(url: str) -> bool:
    """Simulate waits only for explicit HTTP fixtures on the local host."""
    parsed = urlsplit(url)
    return (
        parsed.scheme in {"http", "https"}
        and parsed.username is None
        and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    )


def run_literature_search(
    args: argparse.Namespace,
    *,
    project_root: Path,
    arxiv_base_url: str | None = None,
    semantic_scholar_base_url: str | None = None,
    openalex_base_url: str | None = None,
    crossref_base_url: str | None = None,
    pubmed_esearch_url: str | None = None,
    pubmed_efetch_url: str | None = None,
    sovietrxiv_base_url: str | None = None,
    chinarxiv_base_url: str | None = None,
    europepmc_base_url: str | None = None,
    biorxiv_base_url: str | None = None,
) -> Path:
    """Execute literature search; return path to saved corpus JSONL.

    With any supplied URL, dispatch only explicitly supplied endpoints.
    Both PubMed URLs are required. Only all-loopback fixtures skip waits.
    """
    logger = logging.getLogger("literature_search")
    config_path = Path(args.config) if args.config else resolve_manuscript_dir(project_root) / "config.yaml"
    if args.config and not config_path.exists():
        raise FileNotFoundError(f"Configuration file does not exist: {config_path}")
    if config_path.exists():
        require_valid_search_config(
            config_path,
            query_override=getattr(args, "query", None),
        )
        cfg = load_search_config(config_path)
        if cfg.get("query"):
            args.query = cfg["query"]
        if cfg.get("max_results"):
            args.max_results = cfg["max_results"]
        if cfg.get("resume") is not None:
            args.resume = cfg["resume"]
        if cfg.get("clear_corpus") is not None:
            args.clear_corpus = cfg["clear_corpus"]
        if cfg.get("start_year") is not None and args.start_year is None:
            args.start_year = cfg["start_year"]
        arxiv_queries = cfg["arxiv_queries"]
        relevance_keywords = cfg["relevance_keywords"]
        engines = cfg.get("engines", {})
    else:
        from template_literature_meta_analysis.config import DEFAULT_ARXIV_QUERIES, DEFAULT_RELEVANCE_KEYWORDS

        arxiv_queries = list(DEFAULT_ARXIV_QUERIES)
        relevance_keywords = list(DEFAULT_RELEVANCE_KEYWORDS)
        engines = {}
        cfg = {}

    if getattr(args, "query", None) is None:
        q = cfg.get("query") if isinstance(cfg, dict) else None
        if not q and config_path.exists():
            import yaml

            raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
            search_block = raw.get("project_config", {}).get("search", {})
            q = search_block.get("query") or search_block.get("term")
        if q:
            args.query = str(q)
        else:
            raise ValueError("Search query missing: pass --query or set project_config.search.query/term in config")

    # Term-driven fallback: when no explicit per-engine queries / keywords are
    # configured, derive them from the single search term. This keeps the
    # template fully domain-agnostic — no hardcoded default queries are needed.
    if not arxiv_queries and getattr(args, "query", None):
        arxiv_queries = [f'all:"{args.query}"']

    # Reject malformed caller text before clearing any retained files or dispatching.
    for text in (args.query, *arxiv_queries, *relevance_keywords):
        text.encode("utf-8")

    injected = [
        url
        for url in (
            arxiv_base_url,
            semantic_scholar_base_url,
            openalex_base_url,
            crossref_base_url,
            pubmed_esearch_url,
            pubmed_efetch_url,
            sovietrxiv_base_url,
            chinarxiv_base_url,
            europepmc_base_url,
            biorxiv_base_url,
        )
        if url is not None
    ]

    if any(not url.strip() for url in injected):
        raise ValueError("An injected search endpoint cannot be empty")
    fast_api = bool(injected) and all(_loopback_endpoint(url) for url in injected)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    data_dir = output_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    corpus_path = data_dir / "corpus.jsonl"
    retrieval_report_path = data_dir / "retrieval_report.json"
    observations: list[RetrievalObservation] = []

    loaded_resume = False
    if args.resume and not args.clear_corpus and corpus_path.exists():
        corpus = Corpus.load(corpus_path)
        logger.info("Resumed existing corpus with %d papers from %s", len(corpus), corpus_path)
        if len(corpus) > 0:
            logger.info(
                "Corpus already populated (%d papers) — skipping network searches.",
                len(corpus),
            )
            # Loading a Paper drops unknown fields, including fixture provenance.
            # A no-search resume must leave the original JSONL untouched.
            # A report alone is a valid historical record. The writer replaces
            # both receipts, so use it only when neither name is occupied.
            if not retrieval_report_path.exists(follow_symlinks=False):
                if (data_dir / _RUN_MANIFEST).exists(follow_symlinks=False):
                    raise FileExistsError(
                        f"Cannot resume with {_RUN_MANIFEST} alone. Preserve this run and "
                        "restore its matching retrieval_report.json before retrying."
                    )
                _write_retrieval_report(
                    retrieval_report_path,
                    query=str(args.query),
                    max_results=int(args.max_results),
                    corpus_records=len(corpus),
                    run_mode="resume_without_prior_retrieval_report",
                    observations=observations,
                )
            print(str(corpus_path))
            return corpus_path
        loaded_resume = True

    # A populated resume with a report needs no scratch files. Every remaining
    # path clears, dispatches or saves, so refuse occupied scratch names first.
    _check_receipt_scratch(retrieval_report_path)
    if args.clear_corpus and corpus_path.exists():
        corpus_path.unlink()
        logger.info("Cleared existing corpus: %s", corpus_path)
    if not loaded_resume:
        corpus = Corpus()

    sources_searched: list[str] = []
    pipeline_start = time.monotonic()

    route = QueryRouter().route(
        args.query,
        [
            "arxiv",
            "semantic_scholar",
            "openalex",
            "crossref",
            "pubmed",
            "sovietrxiv",
            "chinarxiv",
            "europepmc",
            "biorxiv",
            "medrxiv",
        ],
    )
    logger.info(
        "Routing query as %s (confidence %.2f, preprints=%s)",
        route.query_type,
        route.confidence,
        "preferred" if route.prefer_preprints else "deprioritized",
    )

    def run_arxiv() -> None:
        """Run arxiv."""
        if args.skip_arxiv or not engines.get("arxiv", True):
            _record_skipped(observations, "arXiv", "disabled")
            return
        if arxiv_base_url is None and injected:
            _record_skipped(observations, "arXiv", "not_injected_in_hermetic_run")
            return
        arxiv_search = _arxiv_search_fn(arxiv_base_url, fast=fast_api)
        arxiv_total_before = len(corpus)
        for i, arxiv_query in enumerate(arxiv_queries, 1):
            logger.info("arXiv query %d/%d: %s", i, len(arxiv_queries), arxiv_query)
            result = search_source(
                f"arXiv[{i}]",
                arxiv_search,
                arxiv_query,
                args.max_results,
                corpus,
                logger,
                observations=observations,
            )
            if result:
                sources_searched.append(result)
        logger.info(
            "arXiv total: %d new unique papers from %d queries",
            len(corpus) - arxiv_total_before,
            len(arxiv_queries),
        )

    def run_semantic_scholar() -> None:
        """Run semantic scholar."""
        if args.skip_s2 or not engines.get("semantic_scholar", True):
            _record_skipped(observations, "Semantic Scholar", "disabled")
            return
        if semantic_scholar_base_url is None and injected:
            _record_skipped(observations, "Semantic Scholar", "not_injected_in_hermetic_run")
            return
        s2_search = _semantic_scholar_search_fn(semantic_scholar_base_url, fast=fast_api)
        result = search_source(
            "Semantic Scholar",
            s2_search,
            args.query,
            args.max_results,
            corpus,
            logger,
            observations=observations,
        )
        if result:
            sources_searched.append(result)

    def run_openalex() -> None:
        """Run openalex."""
        if args.skip_openalex or not engines.get("openalex", True):
            _record_skipped(observations, "OpenAlex", "disabled")
            return
        if openalex_base_url is None and injected:
            _record_skipped(observations, "OpenAlex", "not_injected_in_hermetic_run")
            return
        openalex_search = _openalex_search_fn(openalex_base_url, fast=fast_api)
        result = search_source(
            "OpenAlex",
            openalex_search,
            args.query,
            args.max_results,
            corpus,
            logger,
            observations=observations,
        )
        if result:
            sources_searched.append(result)

    def run_crossref() -> None:
        """Run crossref."""
        crossref_on = engines.get("crossref", True) and not getattr(args, "skip_crossref", False)
        if not crossref_on or (crossref_base_url is None and injected):
            _record_skipped(
                observations,
                "Crossref",
                "disabled" if not crossref_on else "not_injected_in_hermetic_run",
            )
            return
        crossref_search = _crossref_search_fn(crossref_base_url, fast=fast_api)
        result = search_source(
            "Crossref",
            crossref_search,
            args.query,
            args.max_results,
            corpus,
            logger,
            observations=observations,
        )
        if result:
            sources_searched.append(result)

    def run_pubmed() -> None:
        """Run pubmed."""
        pubmed_on = engines.get("pubmed", True) and not getattr(args, "skip_pubmed", False)
        if not pubmed_on or (injected and (pubmed_esearch_url is None or pubmed_efetch_url is None)):
            _record_skipped(
                observations,
                "PubMed",
                "disabled" if not pubmed_on else "not_injected_in_hermetic_run",
            )
            return
        pubmed_search = _pubmed_search_fn(pubmed_esearch_url, pubmed_efetch_url, fast=fast_api)
        result = search_source(
            "PubMed",
            pubmed_search,
            args.query,
            args.max_results,
            corpus,
            logger,
            observations=observations,
        )
        if result:
            sources_searched.append(result)

    def run_sovietrxiv() -> None:
        """Run sovietrxiv."""
        sovietrxiv_cfg = cfg.get("sovietrxiv", {}) if isinstance(cfg, dict) else {}
        if not engines.get("sovietrxiv", True) or getattr(args, "skip_sovietrxiv", False):
            _record_skipped(observations, "SovietRxiv", "disabled")
            return
        if sovietrxiv_base_url is None and injected:
            _record_skipped(observations, "SovietRxiv", "not_injected_in_hermetic_run")
            return
        sovietrxiv_email = sovietrxiv_cfg.get("api_email") if isinstance(sovietrxiv_cfg, dict) else None
        sovietrxiv_source = sovietrxiv_cfg.get("source") if isinstance(sovietrxiv_cfg, dict) else None
        sovietrxiv_search = _sovietrxiv_search_fn(
            sovietrxiv_base_url,
            fast=fast_api,
            api_email=sovietrxiv_email,
            source=sovietrxiv_source,
        )
        result = search_source(
            "SovietRxiv",
            sovietrxiv_search,
            args.query,
            args.max_results,
            corpus,
            logger,
            observations=observations,
        )
        if result:
            sources_searched.append(result)

    def run_chinarxiv() -> None:
        """Run chinarxiv."""
        chinarxiv_cfg = cfg.get("chinarxiv", {}) if isinstance(cfg, dict) else {}
        if not engines.get("chinarxiv", True) or getattr(args, "skip_chinarxiv", False):
            _record_skipped(observations, "ChinaRxiv", "disabled")
            return
        if chinarxiv_base_url is None and injected:
            _record_skipped(observations, "ChinaRxiv", "not_injected_in_hermetic_run")
            return
        chinarxiv_email = chinarxiv_cfg.get("api_email") if isinstance(chinarxiv_cfg, dict) else None
        chinarxiv_search = _sovietrxiv_search_fn(
            chinarxiv_base_url,
            fast=fast_api,
            api_email=chinarxiv_email,
            source="chinaxiv",
        )
        result = search_source(
            "ChinaRxiv",
            chinarxiv_search,
            args.query,
            args.max_results,
            corpus,
            logger,
            observations=observations,
        )
        if result:
            sources_searched.append(result)

    def run_europepmc() -> None:
        """Run europepmc."""
        europepmc_on = engines.get("europepmc", True) and not getattr(args, "skip_europepmc", False)
        if not europepmc_on or (europepmc_base_url is None and injected):
            _record_skipped(
                observations,
                "Europe PMC",
                "disabled" if not europepmc_on else "not_injected_in_hermetic_run",
            )
            return
        europepmc_search = _europepmc_search_fn(europepmc_base_url, fast=fast_api)
        result = search_source(
            "Europe PMC",
            europepmc_search,
            args.query,
            args.max_results,
            corpus,
            logger,
            observations=observations,
        )
        if result:
            sources_searched.append(result)

    def run_biorxiv() -> None:
        """Run biorxiv."""
        biorxiv_on = engines.get("biorxiv", True) and not getattr(args, "skip_biorxiv", False)
        if not biorxiv_on or (biorxiv_base_url is None and injected):
            _record_skipped(
                observations,
                "bioRxiv",
                "disabled" if not biorxiv_on else "not_injected_in_hermetic_run",
            )
            return
        biorxiv_search = _biorxiv_search_fn(biorxiv_base_url, fast=fast_api)
        result = search_source(
            "bioRxiv",
            biorxiv_search,
            args.query,
            args.max_results,
            corpus,
            logger,
            observations=observations,
        )
        if result:
            sources_searched.append(result)

    def run_medrxiv() -> None:
        """Run medRxiv as a distinct provenance-bearing preprint source."""
        skip_medrxiv = getattr(args, "skip_medrxiv", getattr(args, "skip_biorxiv", False))
        medrxiv_on = engines.get("medrxiv", True) and not skip_medrxiv
        if not medrxiv_on or (biorxiv_base_url is None and injected):
            _record_skipped(
                observations,
                "medRxiv",
                "disabled" if not medrxiv_on else "not_injected_in_hermetic_run",
            )
            return
        medrxiv_search = _biorxiv_search_fn(
            biorxiv_base_url,
            fast=fast_api,
            server="medrxiv",
        )
        result = search_source(
            "medRxiv",
            medrxiv_search,
            args.query,
            args.max_results,
            corpus,
            logger,
            observations=observations,
        )
        if result:
            sources_searched.append(result)

    source_runners = {
        "arxiv": run_arxiv,
        "semantic_scholar": run_semantic_scholar,
        "openalex": run_openalex,
        "crossref": run_crossref,
        "pubmed": run_pubmed,
        "sovietrxiv": run_sovietrxiv,
        "chinarxiv": run_chinarxiv,
        "europepmc": run_europepmc,
        "biorxiv": run_biorxiv,
        "medrxiv": run_medrxiv,
    }

    dispatch_ordered(route.source_order, source_runners)

    apply_relevance_filter(corpus, relevance_keywords, logger, fallback_query=args.query)

    if args.start_year is not None:
        pre_year = len(corpus)
        corpus = corpus.filter_by_year(start=args.start_year)
        dropped = pre_year - len(corpus)
        if dropped:
            logger.info(
                "Year filter: removed %d papers published before %d (%d → %d)",
                dropped,
                args.start_year,
                pre_year,
                len(corpus),
            )

    deduped = corpus.deduplicate_by_metadata(prefer_preprints=route.prefer_preprints)
    if deduped:
        logger.info(
            "Metadata dedupe: removed %d versioned duplicate papers (%d total remaining)",
            deduped,
            len(corpus),
        )

    corpus.save(corpus_path)
    _write_retrieval_report(
        retrieval_report_path,
        query=str(args.query),
        max_results=int(args.max_results),
        corpus_records=len(corpus),
        run_mode="retrieval",
        wait_mode="simulated_loopback" if fast_api else "normal",
        observations=observations,
        route={
            "query_type": route.query_type,
            "confidence": route.confidence,
            "prefer_preprints": route.prefer_preprints,
            "source_order": route.source_order,
        },
    )
    total_elapsed = time.monotonic() - pipeline_start
    logger.info("--- Literature Search Summary ---")
    logger.info("Sources: %s", ", ".join(sources_searched) if sources_searched else "None")
    logger.info("Total unique papers: %d", len(corpus))
    logger.info("Corpus saved to: %s", corpus_path)
    logger.info("Total search time: %.1fs", total_elapsed)
    print(str(corpus_path))
    return corpus_path
