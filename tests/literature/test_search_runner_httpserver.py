"""HTTPServer integration tests for literature.search_runner."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest
from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Response

from template_literature_meta_analysis.config_loader import load_search_config
from template_literature_meta_analysis.literature.corpus import Corpus
from template_literature_meta_analysis.literature.search_runner import _loopback_endpoint, run_literature_search
from template_literature_meta_analysis.literature.semantic_scholar import PAPER_FIELDS

ARXIV_ENTRY = """\
<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>Active Inference Overview</title>
    <summary>Active inference and the free energy principle unify perception and action.</summary>
    <published>2020-01-01T00:00:00Z</published>
  </entry>
</feed>
"""

S2_RESPONSE = {
    "total": 1,
    "data": [
        {
            "paperId": "s2_test_1",
            "title": "Deep Active Inference",
            "abstract": "We study active inference agents using free energy minimization.",
            "year": 2021,
            "authors": [{"name": "Test Author"}],
            "citationCount": 10,
        }
    ],
}

OPENALEX_RESPONSE = {
    "meta": {"count": 1},
    "results": [
        {
            "id": "https://openalex.org/W999",
            "display_name": "OpenAlex Active Inference Paper",
            "publication_year": 2019,
            "abstract_inverted_index": {
                "Active": [0],
                "inference": [1],
                "and": [2],
                "free": [3],
                "energy": [4],
            },
        }
    ],
}


def _base_args(output_dir: Path) -> argparse.Namespace:
    return argparse.Namespace(
        query="active inference",
        max_results=5,
        output_dir=str(output_dir),
        skip_arxiv=False,
        skip_s2=False,
        skip_openalex=False,
        skip_crossref=False,
        skip_pubmed=False,
        skip_sovietrxiv=False,
        skip_chinarxiv=False,
        skip_europepmc=False,
        skip_biorxiv=False,
        resume=False,
        clear_corpus=False,
        start_year=None,
        config=None,
    )


def test_run_literature_search_arxiv_httpserver(
    httpserver: HTTPServer,
    tmp_path: Path,
) -> None:
    httpserver.expect_request("/api/query").respond_with_data(
        ARXIV_ENTRY,
        content_type="application/atom+xml",
    )
    output_dir = tmp_path / "output"
    args = _base_args(output_dir)
    args.skip_s2 = True
    args.skip_openalex = True

    path = run_literature_search(
        args,
        project_root=tmp_path,
        arxiv_base_url=httpserver.url_for("/api/query"),
    )
    corpus = Corpus.load(path)
    assert len(corpus) >= 1
    report = json.loads((output_dir / "data" / "retrieval_report.json").read_text())
    arxiv = next(row for row in report["engines"] if row["source"].startswith("arXiv"))
    assert arxiv["status"] == "ok"
    assert arxiv["fetched"] == 1
    assert report["route"]["source_order"]


def test_run_literature_search_all_sources_httpserver(
    httpserver: HTTPServer,
    tmp_path: Path,
) -> None:
    httpserver.expect_request("/api/query").respond_with_data(
        ARXIV_ENTRY,
        content_type="application/atom+xml",
    )
    httpserver.expect_request("/paper/search").respond_with_json(S2_RESPONSE)
    httpserver.expect_request("/works").respond_with_json(OPENALEX_RESPONSE)

    output_dir = tmp_path / "output"
    args = _base_args(output_dir)
    base = httpserver.url_for("")
    path = run_literature_search(
        args,
        project_root=tmp_path,
        arxiv_base_url=f"{base}/api/query",
        semantic_scholar_base_url=base,
        openalex_base_url=base,
    )
    corpus = Corpus.load(path)
    assert len(corpus) >= 1


_CROSSREF_RESPONSE = {
    "message": {
        "items": [
            {
                "DOI": "10.1/shared",
                "title": ["Modafinil and wakefulness: a Crossref record"],
                "author": [{"given": "A.", "family": "Author"}],
                "issued": {"date-parts": [[2018]]},
                "container-title": ["Sleep"],
                "is-referenced-by-count": 12,
            },
            {
                "DOI": "10.1/crossref-only",
                "title": ["A Crossref-only modafinil record"],
                "issued": {"date-parts": [[2019]]},
            },
        ]
    }
}

_PUBMED_ESEARCH = {"esearchresult": {"idlist": ["111"]}}
_PUBMED_EFETCH = """\
<?xml version="1.0"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <Article>
        <ArticleTitle>Modafinil and wakefulness: a PubMed record</ArticleTitle>
        <Abstract><AbstractText>Modafinil promotes wakefulness.</AbstractText></Abstract>
        <Journal><Title>Sleep</Title></Journal>
      </Article>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList><ArticleId IdType="doi">10.1/shared</ArticleId></ArticleIdList>
    </PubmedData>
  </PubmedArticle>
</PubmedArticleSet>
"""


def test_run_literature_search_crossref_pubmed_dispatch_and_dedup(
    httpserver: HTTPServer,
    tmp_path: Path,
) -> None:
    """Crossref + PubMed dispatch and a DOI shared across engines collapses to one record."""
    httpserver.expect_request("/works").respond_with_json(_CROSSREF_RESPONSE)
    httpserver.expect_request("/esearch").respond_with_json(_PUBMED_ESEARCH)
    httpserver.expect_request("/efetch").respond_with_data(_PUBMED_EFETCH, content_type="application/xml")

    output_dir = tmp_path / "output"
    args = _base_args(output_dir)
    args.query = "modafinil"
    args.skip_arxiv = True
    args.skip_s2 = True
    args.skip_openalex = True

    path = run_literature_search(
        args,
        project_root=tmp_path,
        crossref_base_url=httpserver.url_for(""),
        pubmed_esearch_url=httpserver.url_for("/esearch"),
        pubmed_efetch_url=httpserver.url_for("/efetch"),
    )
    corpus = Corpus.load(path)
    dois = sorted(p.doi for p in corpus.papers)
    # 3 fetched records, but DOI 10.1/shared appears from BOTH engines -> deduped.
    assert dois == ["10.1/crossref-only", "10.1/shared"]


def test_run_literature_search_clear_corpus_and_start_year(
    httpserver: HTTPServer,
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "output"
    data_dir = output_dir / "data"
    data_dir.mkdir(parents=True)
    stale_path = data_dir / "corpus.jsonl"
    stale_path.write_text('{"title":"Old"}\n', encoding="utf-8")

    httpserver.expect_request("/api/query").respond_with_data(
        ARXIV_ENTRY,
        content_type="application/atom+xml",
    )

    args = _base_args(output_dir)
    args.clear_corpus = True
    args.start_year = 2020
    args.skip_s2 = True
    args.skip_openalex = True

    path = run_literature_search(
        args,
        project_root=tmp_path,
        arxiv_base_url=httpserver.url_for("/api/query"),
    )
    corpus = Corpus.load(path)
    assert all(paper.year is None or paper.year >= 2020 for paper in corpus.papers)
    assert path == stale_path


# ---------------------------------------------------------------------------
# SovietRxiv dispatch tests
# ---------------------------------------------------------------------------

_SOVIETRXIV_RESPONSE = {
    "total": 2,
    "limit": 100,
    "next_cursor": None,
    "data": [
        {
            "id": "202312.00010",
            "title": "Modafinil and wakefulness: a SovietRxiv record",
            "authors": ["Cyril Researcher"],
            "abstract": "Modafinil promotes wakefulness in sleep-deprived populations.",
            "date": "1988-05-20",
            "source": "russiarxiv",
            "source_url": "https://mathnet.ru/abc1",
            "has_pdf": True,
            "has_full_text": True,
        },
        {
            "id": "202312.00011",
            "title": "A SovietRxiv-only modafinil record",
            "authors": ["Another Author"],
            "date": "1992-01-10",
            "source": "russiarxiv",
        },
    ],
}


def test_run_literature_search_sovietrxiv_dispatch(
    httpserver: HTTPServer,
    tmp_path: Path,
) -> None:
    """SovietRxiv engine dispatches and its papers enter the corpus."""
    httpserver.expect_request("/api/v1/papers").respond_with_json(_SOVIETRXIV_RESPONSE)

    output_dir = tmp_path / "output"
    args = _base_args(output_dir)
    args.query = "modafinil"
    args.skip_arxiv = True
    args.skip_s2 = True
    args.skip_openalex = True

    path = run_literature_search(
        args,
        project_root=tmp_path,
        sovietrxiv_base_url=httpserver.url_for(""),
    )
    corpus = Corpus.load(path)
    titles = sorted(p.title for p in corpus.papers)
    assert "Modafinil and wakefulness: a SovietRxiv record" in titles
    assert "A SovietRxiv-only modafinil record" in titles


def test_run_literature_search_sovietrxiv_skip_flag(
    httpserver: HTTPServer,
    tmp_path: Path,
) -> None:
    """--skip-sovietrxiv prevents the SovietRxiv engine from dispatching."""
    # All other keyless engines (Crossref, PubMed, Europe PMC, bioRxiv/medRxiv) would
    # also dispatch to their real production URLs when no fixture base_url is
    # provided. Skip them all so the corpus stays empty, proving SovietRxiv did not
    # fire either.
    output_dir = tmp_path / "output"
    args = _base_args(output_dir)
    args.skip_arxiv = True
    args.skip_s2 = True
    args.skip_openalex = True
    args.skip_crossref = True
    args.skip_pubmed = True
    args.skip_sovietrxiv = True
    args.skip_chinarxiv = True
    args.skip_europepmc = True
    args.skip_biorxiv = True

    path = run_literature_search(
        args,
        project_root=tmp_path,
    )
    corpus = Corpus.load(path)
    assert len(corpus) == 0


# ---------------------------------------------------------------------------
# ChinaRxiv dispatch tests (same unified API as SovietRxiv)
# ---------------------------------------------------------------------------

_CHINARXIV_RESPONSE = {
    "total": 1,
    "limit": 100,
    "next_cursor": None,
    "data": [
        {
            "id": "202401.00001",
            "title": "Modafinil effects on cognition: a ChinaRxiv record",
            "authors": ["Wei Zhang"],
            "abstract": "Modafinil improves cognitive performance under sleep restriction.",
            "date": "2021-07-15",
            "source": "chinaxiv",
            "source_url": "https://chinaxiv.org/abc1",
            "has_pdf": True,
        },
    ],
}


_EUROPEPMC_RESPONSE = {
    "resultList": {
        "result": [
            {
                "doi": "10.1/shared",
                "title": "Modafinil and wakefulness: a Europe PMC record",
                "authorList": {"author": [{"fullName": "A. Author"}]},
                "pubYear": "2018",
                "abstractText": "Modafinil promotes wakefulness (Europe PMC).",
            },
            {
                "doi": "10.1/europepmc-only",
                "title": "A Europe PMC-only modafinil record",
                "pubYear": "2020",
            },
        ]
    }
}


def test_run_literature_search_europepmc_dispatch_and_dedup_with_crossref(
    httpserver: HTTPServer,
    tmp_path: Path,
) -> None:
    """Europe PMC dispatches; a DOI shared with Crossref collapses to one record."""
    httpserver.expect_request("/works").respond_with_json(_CROSSREF_RESPONSE)
    httpserver.expect_request("/search").respond_with_json(_EUROPEPMC_RESPONSE)

    output_dir = tmp_path / "output"
    args = _base_args(output_dir)
    args.query = "modafinil"
    args.skip_arxiv = True
    args.skip_s2 = True
    args.skip_openalex = True
    args.skip_pubmed = True

    path = run_literature_search(
        args,
        project_root=tmp_path,
        crossref_base_url=httpserver.url_for(""),
        europepmc_base_url=httpserver.url_for(""),
    )
    corpus = Corpus.load(path)
    dois = sorted(p.doi for p in corpus.papers)
    # Crossref returns 2 (10.1/shared, 10.1/crossref-only); Europe PMC returns 2
    # (10.1/shared, 10.1/europepmc-only). DOI 10.1/shared appears from BOTH -> deduped.
    assert dois == ["10.1/crossref-only", "10.1/europepmc-only", "10.1/shared"]


def test_run_literature_search_chinarxiv_dispatch(
    httpserver: HTTPServer,
    tmp_path: Path,
) -> None:
    """ChinaRxiv engine dispatches via the unified API and its papers enter the corpus."""
    httpserver.expect_request("/api/v1/papers").respond_with_json(_CHINARXIV_RESPONSE)

    output_dir = tmp_path / "output"
    args = _base_args(output_dir)
    args.query = "modafinil"
    args.skip_arxiv = True
    args.skip_s2 = True
    args.skip_openalex = True

    path = run_literature_search(
        args,
        project_root=tmp_path,
        chinarxiv_base_url=httpserver.url_for(""),
    )
    corpus = Corpus.load(path)
    titles = [p.title for p in corpus.papers]
    assert "Modafinil effects on cognition: a ChinaRxiv record" in titles


def test_run_literature_search_dispatches_biorxiv_and_medrxiv_distinctly(
    httpserver: HTTPServer,
    tmp_path: Path,
) -> None:
    """Both preprint corpora are queried and retain distinct provenance."""
    interval = "2013-01-01/2099-12-31"
    httpserver.expect_request(f"/details/biorxiv/{interval}/0/json").respond_with_json(
        {
            "collection": [
                {
                    "doi": "10.1101/bio",
                    "title": "Modafinil bioRxiv study",
                    "abstract": "A modafinil preclinical study.",
                    "date": "2024-01-01",
                    "authors": "Bio Author",
                }
            ]
        }
    )
    httpserver.expect_request(f"/details/medrxiv/{interval}/0/json").respond_with_json(
        {
            "collection": [
                {
                    "doi": "10.1101/med",
                    "title": "Modafinil medRxiv trial",
                    "abstract": "A modafinil clinical trial.",
                    "date": "2024-02-01",
                    "authors": "Med Author",
                }
            ]
        }
    )

    output_dir = tmp_path / "output"
    args = _base_args(output_dir)
    args.query = "modafinil"
    args.skip_arxiv = True
    args.skip_s2 = True
    args.skip_openalex = True
    args.skip_crossref = True
    args.skip_pubmed = True
    args.skip_sovietrxiv = True
    args.skip_chinarxiv = True
    args.skip_europepmc = True
    args.skip_biorxiv = False
    args.skip_medrxiv = False

    path = run_literature_search(
        args,
        project_root=tmp_path,
        biorxiv_base_url=httpserver.url_for(""),
    )

    corpus = Corpus.load(path)
    assert {paper.full_text_source for paper in corpus.papers} == {"biorxiv", "medrxiv"}
    report = json.loads((output_dir / "data" / "retrieval_report.json").read_text())
    rows = {row["source"]: row for row in report["engines"]}
    assert rows["bioRxiv"]["status"] == "ok"
    assert rows["medRxiv"]["status"] == "ok"
    assert rows["bioRxiv"]["fetched"] == 1
    assert rows["medRxiv"]["fetched"] == 1


def test_report_and_manifest_distinguish_failed_and_empty_engines(httpserver: HTTPServer, tmp_path: Path) -> None:
    """All ten adapters use local endpoints. An empty array is a successful search."""
    httpserver.expect_request("/arxiv").respond_with_data("unavailable", status=503)
    httpserver.expect_request("/paper/search").respond_with_data("limit", status=429)
    httpserver.expect_request("/oa/works").respond_with_json({"results": [], "meta": {"count": 0}})
    httpserver.expect_request("/cr/works").respond_with_data("denied", status=403)
    httpserver.expect_request("/esearch").respond_with_json({"esearchresult": {"idlist": []}})
    httpserver.expect_request("/search").respond_with_json({"error": "upstream unavailable"})
    httpserver.expect_request("/soviet/api/v1/papers").respond_with_data("denied", status=403)
    httpserver.expect_request("/china/api/v1/papers").respond_with_json({"data": []})
    httpserver.expect_request("/details/biorxiv/2013-01-01/2099-12-31/0/json").respond_with_data("", status=429)
    httpserver.expect_request("/details/medrxiv/2013-01-01/2099-12-31/0/json").respond_with_json(
        {"messages": [{"status": "error"}], "collection": []}
    )

    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    path = run_literature_search(
        args,
        project_root=tmp_path,
        arxiv_base_url=httpserver.url_for("/arxiv"),
        semantic_scholar_base_url=httpserver.url_for(""),
        openalex_base_url=httpserver.url_for("/oa"),
        crossref_base_url=httpserver.url_for("/cr"),
        pubmed_esearch_url=httpserver.url_for("/esearch"),
        pubmed_efetch_url=httpserver.url_for("/efetch"),
        sovietrxiv_base_url=httpserver.url_for("/soviet"),
        chinarxiv_base_url=httpserver.url_for("/china"),
        europepmc_base_url=httpserver.url_for(""),
        biorxiv_base_url=httpserver.url_for(""),
    )

    for filename in ("retrieval_report.json", "retrieval_run_manifest.json"):
        report = json.loads((path.parent / filename).read_text(encoding="utf-8"))
        assert report["corpus_records"] == 0
        rows = {row["source"]: row for row in report["engines"]}
        assert {name: (row["status"], row["detail"]) for name, row in rows.items()} == {
            "arXiv[1]": ("error", "HTTP 503"),
            "Semantic Scholar": ("error", "HTTP 429"),
            "OpenAlex": ("ok", ""),
            "Crossref": ("error", "HTTP 403"),
            "PubMed": ("ok", ""),
            "Europe PMC": ("error", "ValueError"),
            "SovietRxiv": ("error", "HTTP 403"),
            "ChinaRxiv": ("ok", ""),
            "bioRxiv": ("error", "HTTP 429"),
            "medRxiv": ("error", "ValueError"),
        }
        for name, row in rows.items():
            assert row["returned_count"] == row["fetched"] == row["new_records"] == row["duplicates"] == 0
            assert type(row["elapsed_ms"]) is int and row["elapsed_ms"] >= 0
            assert row["outcome"] == ("empty" if row["status"] == "ok" else "degraded")
            assert row["truncated"] is (row["status"] == "error")
            exhausted = name in ("arXiv[1]", "Semantic Scholar", "bioRxiv")
            assert row["retry_exhausted"] is exhausted
            assert row["attempts"] == (3 if exhausted else 1)
            assert row["retries"] == (2 if exhausted else 0)
            assert row["rate_limit_hits"] == (3 if name in ("Semantic Scholar", "bioRxiv") else 0)
            assert row["http_status"] == (int(row["detail"][5:]) if row["detail"].startswith("HTTP ") else 200)
            assert row["error_kind"] == row["truncated_reason"] == {
                "HTTP 429": "rate_limited", "HTTP 503": "http_error", "HTTP 403": "auth",
                "ValueError": "parse_error", "": None,
            }[row["detail"]]
        if filename == "retrieval_run_manifest.json":
            policy = report["politeness"]
            assert policy["retry_methods"] == ["GET"]
            assert (policy["max_retries"], policy["max_attempts_per_request"]) == (2, 3)
            assert policy["max_retry_after_seconds"] == 30


def test_later_failure_preserves_records_and_retry_provenance(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_ordered_request("/paper/search").respond_with_data("", status=429)
    httpserver.expect_ordered_request("/paper/search").respond_with_json(
        {"total": 101, "data": [{"paperId": "a", "title": "Catalogue design"}] * 100}
    )
    httpserver.expect_ordered_request("/paper/search").respond_with_data("", status=403)

    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.max_results = 101
    args.skip_arxiv = args.skip_openalex = True
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    assert [paper.title for paper in Corpus.load(path).papers] == ["Catalogue design"]
    for filename in ("retrieval_report.json", "retrieval_run_manifest.json"):
        report = json.loads((path.parent / filename).read_text(encoding="utf-8"))
        row = next(row for row in report["engines"] if row["source"] == "Semantic Scholar")
        assert (row["status"], row["detail"]) == ("partial", "HTTP 403")
        assert (row["fetched"], row["new_records"], row["duplicates"]) == (100, 1, 99)
        assert row["retries"] == row["rate_limit_hits"] == 1
        assert (row["attempts"], row["http_status"], row["error_kind"]) == (3, 403, "auth")
        assert row["outcome"] == "degraded" and not row["retry_exhausted"]


def test_retry_that_recovers_is_successful(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_ordered_request("/works").respond_with_data("", status=429, headers={"Retry-After": "7"})
    httpserver.expect_ordered_request("/works").respond_with_json({"results": [{"display_name": "Catalogue"}]})
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.skip_arxiv = args.skip_s2 = True
    path = run_literature_search(args, project_root=tmp_path, openalex_base_url=httpserver.url_for(""))
    row = _matching_receipts(path)["OpenAlex"]
    assert (row["status"], row["detail"], row["fetched"]) == ("ok", "", 1)
    assert row["retries"] == row["rate_limit_hits"] == 1
    assert (row["outcome"], row["attempts"], row["http_status"]) == ("complete", 2, 200)
    assert row["retry_after_seen"] and not row["retry_exhausted"]
    assert not row["truncated"] and row["truncated_reason"] is row["error_kind"] is None


def test_preprint_alternatives_survive_the_relevance_filter(httpserver: HTTPServer, tmp_path: Path) -> None:
    # Same three quoted alternatives as the bundled query, with generic catalogue records.
    args = _base_args(tmp_path / "output")
    args.query = '"catalogue" OR "library map" OR "indexing"'
    args.skip_arxiv = args.skip_s2 = args.skip_openalex = True
    for server, title in (("biorxiv", "New CATALOGUE"), ("medrxiv", "Indexing guide")):
        httpserver.expect_request(f"/details/{server}/2013-01-01/2099-12-31/0/json").respond_with_json(
            {"collection": [{"title": title}, {"title": "Library subject map"}, {"title": "Other"}]}
        )
    path = run_literature_search(args, project_root=tmp_path, biorxiv_base_url=httpserver.url_for(""))
    assert {paper.title for paper in Corpus.load(path).papers} == {"New CATALOGUE", "Indexing guide"}


def _check_receipts(path: Path, source: str, status: str, detail: str, fetched: int) -> None:
    for filename in ("retrieval_report.json", "retrieval_run_manifest.json"):
        report = json.loads((path.parent / filename).read_text(encoding="utf-8"))
        row = next(row for row in report["engines"] if row["source"] == source)
        assert (row["status"], row["detail"], row["fetched"]) == (status, detail, fetched)
        assert row["new_records"] + row["duplicates"] == fetched


@pytest.mark.parametrize("source", ["OpenAlex", "Semantic Scholar"])
@pytest.mark.parametrize("failure", [False, True], ids=["complete", "second-page-error"])
def test_explicit_continuation_after_short_page(
    httpserver: HTTPServer, tmp_path: Path, source: str, failure: bool
) -> None:
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.max_results = 2
    args.skip_arxiv = True
    args.skip_openalex = source != "OpenAlex"
    args.skip_s2 = source != "Semantic Scholar"
    first = {"title": "Catalogue entry one"}
    second = {"title": "Catalogue entry two"}
    if source == "OpenAlex":
        endpoint = {"openalex_base_url": httpserver.url_for("")}
        httpserver.expect_ordered_request(
            "/works", query_string={"search": args.query, "per_page": "2", "cursor": "*"}
        ).respond_with_json({"meta": {"count": 2, "next_cursor": "next-page"}, "results": [first]})
        continuation = httpserver.expect_ordered_request(
            "/works", query_string={"search": args.query, "per_page": "1", "cursor": "next-page"}
        )
        last_page = {"meta": {"count": 2, "next_cursor": None}, "results": [second]}
    else:
        endpoint = {"semantic_scholar_base_url": httpserver.url_for("")}
        query = {"query": args.query, "fields": PAPER_FIELDS}
        httpserver.expect_ordered_request(
            "/paper/search", query_string={**query, "limit": "2", "offset": "0"}
        ).respond_with_json({"total": 2, "next": 1, "data": [first]})
        continuation = httpserver.expect_ordered_request(
            "/paper/search", query_string={**query, "limit": "1", "offset": "1"}
        )
        last_page = {"total": 2, "offset": 1, "data": [second]}
    if failure:
        continuation.respond_with_data("private response", status=403)
    else:
        continuation.respond_with_json(last_page)

    path = run_literature_search(args, project_root=tmp_path, **endpoint)
    titles = {paper.title for paper in Corpus.load(path).papers}
    if failure:
        assert titles == {first["title"]}
        _check_receipts(path, source, "partial", "HTTP 403", 1)
    else:
        assert titles == {first["title"], second["title"]}
        _check_receipts(path, source, "ok", "", 2)


def test_repeated_continuations_keep_records_and_stop(httpserver: HTTPServer, tmp_path: Path) -> None:
    for i, cursor in enumerate(("*", "opaque-value")):
        httpserver.expect_request(
            "/works", query_string={"search": "catalogue", "cursor": cursor, "per_page": str(3 - i)}
        ).respond_with_json(
            {"meta": {"next_cursor": "opaque-value"}, "results": [{"title": f"Catalogue A{i + 1}"}]}
        )
        query = {"query": "catalogue", "fields": PAPER_FIELDS, "limit": str(3 - i), "offset": str(i)}
        httpserver.expect_request("/paper/search", query_string=query).respond_with_json(
            {"total": 3, "next": 1, "data": [{"title": f"Catalogue B{i + 1}"}]}
        )
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.max_results = 3
    args.skip_arxiv = True
    base = httpserver.url_for("")
    path = run_literature_search(args, project_root=tmp_path, openalex_base_url=base, semantic_scholar_base_url=base)
    assert {p.title for p in Corpus.load(path).papers} == {
        "Catalogue A1", "Catalogue A2", "Catalogue B1", "Catalogue B2"
    }
    _check_receipts(path, "OpenAlex", "partial", "invalid_cursor", 2)
    _check_receipts(path, "Semantic Scholar", "partial", "invalid_offset", 2)


def test_advertised_results_missing_from_short_responses(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_request("/oa/works").respond_with_json(
        {"meta": {"count": 2}, "results": [{"title": "Catalogue A"}]}
    )
    httpserver.expect_request("/paper/search").respond_with_json(
        {"total": 2, "next": 2, "data": [{"title": "Catalogue B"}]}
    )
    httpserver.expect_request("/cr/works").respond_with_json(
        {"message": {"total-results": 2, "items": [{"title": ["Catalogue C"]}]}}
    )
    httpserver.expect_request("/search").respond_with_json(
        {"hitCount": 2, "resultList": {"result": [{"title": "Catalogue D"}]}}
    )
    httpserver.expect_request("/esearch").respond_with_json({"esearchresult": {"idlist": ["1"]}})
    httpserver.expect_request("/efetch").respond_with_data("<PubmedArticleSet/>")
    httpserver.expect_request("/api/v1/papers").respond_with_json({"data": [], "next_cursor": "opaque"})
    httpserver.expect_request("/details/biorxiv/2013-01-01/2099-12-31/0/json").respond_with_json(
        {"messages": [{"total": "2"}], "collection": [{"title": "Catalogue E"}]}
    )
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.skip_arxiv = args.skip_medrxiv = True
    base = httpserver.url_for("")
    path = run_literature_search(
        args,
        project_root=tmp_path,
        openalex_base_url=httpserver.url_for("/oa"),
        semantic_scholar_base_url=base,
        crossref_base_url=httpserver.url_for("/cr"),
        europepmc_base_url=base,
        pubmed_esearch_url=httpserver.url_for("/esearch"),
        pubmed_efetch_url=httpserver.url_for("/efetch"),
        sovietrxiv_base_url=base,
        biorxiv_base_url=base,
    )
    assert {p.title for p in Corpus.load(path).papers} == {f"Catalogue {letter}" for letter in "ABCDE"}
    _check_receipts(path, "OpenAlex", "partial", "missing_cursor", 1)
    _check_receipts(path, "Semantic Scholar", "partial", "invalid_offset", 1)
    _check_receipts(path, "PubMed", "partial", "incomplete_batch", 0)
    pubmed = _matching_receipts(path)["PubMed"]
    assert (pubmed["attempts"], pubmed["retries"], pubmed["http_status"]) == (2, 0, 200)
    assert (pubmed["outcome"], pubmed["truncated_reason"]) == ("degraded", "incomplete_batch")
    _check_receipts(path, "SovietRxiv", "partial", "empty_page", 0)
    for source in ("Crossref", "Europe PMC", "bioRxiv"):
        _check_receipts(path, source, "partial", "short_page", 1)


@pytest.mark.parametrize(
    ("document", "status", "detail"),
    [
        ("<error>provider text</error>", "error", "ValueError"),
        ('<feed xmlns="http://www.w3.org/2005/Atom"><title>Error</title></feed>', "error", "ValueError"),
        ('<feed xmlns="http://www.w3.org/2005/Atom"/>', "ok", ""),
        (
            '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Error</title>'
            "<id>https://arxiv.org/api/errors#bad-request</id></entry></feed>",
            "error",
            "ValueError",
        ),
        ('<feed xmlns="http://www.w3.org/2005/Atom"><totalResults>1</totalResults></feed>', "partial", "short_page"),
    ],
)
def test_arxiv_http_200_requires_a_result_feed(
    httpserver: HTTPServer, tmp_path: Path, document: str, status: str, detail: str
) -> None:
    httpserver.expect_request("/arxiv").respond_with_data(document, content_type="application/xml")
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.skip_s2 = args.skip_openalex = True
    path = run_literature_search(args, project_root=tmp_path, arxiv_base_url=httpserver.url_for("/arxiv"))
    assert len(Corpus.load(path)) == 0
    _check_receipts(path, "arXiv[1]", status, detail, 0)


def test_http_200_error_envelopes_do_not_override_prior_pages(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_ordered_request("/works").respond_with_json(
        {"results": [{"title": "Catalogue entry"}], "meta": {"next_cursor": "opaque-token"}}
    )
    httpserver.expect_ordered_request("/works").respond_with_json(
        {"error": "provider error text", "results": []}
    )
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.skip_arxiv = args.skip_s2 = True
    path = run_literature_search(args, project_root=tmp_path, openalex_base_url=httpserver.url_for(""))
    assert [p.title for p in Corpus.load(path).papers] == ["Catalogue entry"]
    _check_receipts(path, "OpenAlex", "partial", "ValueError", 1)
    for filename in ("retrieval_report.json", "retrieval_run_manifest.json"):
        receipt = (path.parent / filename).read_text(encoding="utf-8")
        assert "provider error text" not in receipt and "opaque-token" not in receipt


def test_bundled_query_and_relevance_keywords_together(httpserver: HTTPServer, tmp_path: Path) -> None:
    """Use the distributed query as data and serve only synthetic catalogue titles."""
    config = Path(__file__).resolve().parents[2] / "docs/manuscript/config.yaml"
    search = load_search_config(config)
    alternatives = [part.strip('"') for part in search["query"].split(" OR ")]
    assert len(alternatives) > 1
    assert set(alternatives) <= set(search["relevance_keywords"])

    expected = set()
    for server in ("biorxiv", "medrxiv"):
        titles = [f"Catalogue {server} {term}" for term in alternatives]
        expected.update(titles)
        httpserver.expect_request(f"/details/{server}/2013-01-01/2099-12-31/0/json").respond_with_json(
            {"collection": [{"title": title, "date": "2024-01-01"} for title in [*titles, "Unrelated"]]}
        )
    args = _base_args(tmp_path / "output")
    args.config = str(config)
    args.skip_arxiv = args.skip_s2 = args.skip_openalex = True
    path = run_literature_search(args, project_root=tmp_path, biorxiv_base_url=httpserver.url_for(""))
    assert {paper.title for paper in Corpus.load(path).papers} == expected
    for source in ("bioRxiv", "medRxiv"):
        _check_receipts(path, source, "ok", "", len(alternatives))


def _matching_receipts(path: Path) -> dict[str, dict]:
    """Check the complete per-engine observations, including timing and skip state."""
    report = json.loads((path.parent / "retrieval_report.json").read_text(encoding="utf-8"))
    manifest = json.loads((path.parent / "retrieval_run_manifest.json").read_text(encoding="utf-8"))
    assert report["corpus_records"] == manifest["corpus_records"] == len(Corpus.load(path))
    assert report["wait_mode"] == manifest["wait_mode"]
    assert manifest["politeness"]["accepted_status"] == 200
    assert manifest["politeness"]["follow_redirects"] is False
    assert manifest["engines"] == [
        {key: value for key, value in row.items() if key != "elapsed_seconds"} for row in report["engines"]
    ]
    for row in report["engines"]:
        assert row["fetched"] == row["returned_count"] == row["new_records"] + row["duplicates"]
        assert type(row["elapsed_ms"]) is int and row["elapsed_ms"] >= 0
        assert abs(row["elapsed_seconds"] * 1000 - row["elapsed_ms"]) <= 6
        if row["status"] == "skipped":
            assert row["outcome"] == "skipped" and row["attempts"] == row["elapsed_ms"] == 0
            assert row["http_status"] is row["error_kind"] is None and not row["truncated"]
    return {row["source"]: row for row in report["engines"]}


def test_semantic_scholar_contradictory_continuation_keeps_row(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_ordered_request("/paper/search").respond_with_json(
        {"total": 1, "next": 1, "data": [{"paperId": "kept", "title": "Catalogue entry"}]}
    )
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.skip_arxiv = args.skip_openalex = True
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    assert [paper.s2_id for paper in Corpus.load(path).papers] == ["kept"]
    row = _matching_receipts(path)["Semantic Scholar"]
    assert (row["status"], row["outcome"], row["returned_count"]) == ("partial", "degraded", 1)
    assert (row["http_status"], row["attempts"], row["error_kind"]) == (200, 1, "parse_error")
    assert row["truncated"] and row["truncated_reason"] == row["detail"] == "contradictory_continuation"


@pytest.mark.parametrize("mixed", [False, True], ids=["null-only", "valid-neighbors"])
def test_null_title_does_not_abort_other_engines(httpserver: HTTPServer, tmp_path: Path, mixed: bool) -> None:
    bad = {"paperId": "invalid", "title": None, "abstract": "Catalogue cannot rescue a missing title"}
    first = {"paperId": "first", "title": "Catalogue first"}
    second = {"paperId": "second", "title": "Catalogue second"}
    items = [first, bad, second] if mixed else [bad]
    httpserver.expect_request("/paper/search").respond_with_json({"total": len(items), "data": items})
    httpserver.expect_request("/works").respond_with_json(
        {"meta": {"count": 1}, "results": [{"id": "W1", "title": "Catalogue independent"}]}
    )
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.skip_arxiv = True
    base = httpserver.url_for("")
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=base, openalex_base_url=base)
    expected = {"Catalogue independent"}
    if mixed:
        expected.update({first["title"], second["title"]})
    assert {p.title for p in Corpus.load(path).papers} == expected
    rows = _matching_receipts(path)
    row = rows["Semantic Scholar"]
    assert (row["status"], row["outcome"], row["error_kind"]) == ("partial", "degraded", "parse_error")
    assert row["truncated"] and row["detail"] == row["truncated_reason"] == "invalid_record"
    assert row["returned_count"] == row["new_records"] == len(items) - 1
    assert (rows["OpenAlex"]["status"], rows["OpenAlex"]["outcome"], rows["OpenAlex"]["fetched"]) == (
        "ok", "complete", 1
    )


def test_late_exhaustion_is_per_page_and_keeps_prior_hits(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_ordered_request("/paper/search").respond_with_json(
        {"total": 2, "next": 1, "data": [{"paperId": "kept", "title": "Catalogue entry"}]}
    )
    for _ in range(3):
        httpserver.expect_ordered_request("/paper/search").respond_with_data(
            "unpublished provider text", status=429, headers={"Retry-After": "0"}
        )
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.skip_arxiv = args.skip_openalex = True
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    assert [p.s2_id for p in Corpus.load(path).papers] == ["kept"]
    row = _matching_receipts(path)["Semantic Scholar"]
    assert (row["status"], row["outcome"], row["returned_count"]) == ("partial", "degraded", 1)
    assert (row["http_status"], row["error_kind"], row["truncated_reason"]) == (429, "rate_limited", "rate_limited")
    assert (row["attempts"], row["retries"], row["rate_limit_hits"]) == (4, 2, 3)
    assert row["retry_after_seen"] and row["retry_exhausted"] and not row["retry_after_exceeded"]
    assert "unpublished provider text" not in json.dumps(row)


def test_excessive_retry_after_stops_without_early_retry(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_ordered_request("/works").respond_with_data("", status=503, headers={"Retry-After": "86400"})
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.skip_arxiv = args.skip_s2 = True
    path = run_literature_search(args, project_root=tmp_path, openalex_base_url=httpserver.url_for(""))
    row = _matching_receipts(path)["OpenAlex"]
    assert (row["status"], row["outcome"], row["error_kind"]) == ("error", "degraded", "http_error")
    assert (row["attempts"], row["retries"], row["http_status"]) == (1, 0, 503)
    assert row["retry_after_seen"] and row["retry_after_exceeded"] and not row["retry_exhausted"]
    assert "86400" not in json.dumps(row)


def test_raw_offsets_survive_malformed_records(httpserver: HTTPServer, tmp_path: Path) -> None:
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.max_results = 4
    args.skip_arxiv = args.skip_openalex = True
    query = {"query": args.query, "fields": PAPER_FIELDS}
    httpserver.expect_ordered_request(
        "/paper/search", query_string={**query, "limit": "4", "offset": "0"}
    ).respond_with_json(
        {
            "total": 4,
            "next": 3,
            "data": [None, {"title": "Catalogue broken", "authors": [None]}, {"title": "Catalogue before"}],
        }
    )
    httpserver.expect_ordered_request(
        "/paper/search", query_string={**query, "limit": "1", "offset": "3"}
    ).respond_with_json({"offset": 3, "data": [{"title": "Catalogue after"}]})
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    assert {p.title for p in Corpus.load(path).papers} == {"Catalogue before", "Catalogue after"}
    row = _matching_receipts(path)["Semantic Scholar"]
    assert (row["outcome"], row["truncated_reason"], row["attempts"]) == ("degraded", "invalid_record", 2)


def test_zero_budget_is_unattempted(httpserver: HTTPServer, tmp_path: Path) -> None:
    args = _base_args(tmp_path / "output")
    args.max_results = 0
    args.skip_arxiv = args.skip_openalex = True
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    row = _matching_receipts(path)["Semantic Scholar"]
    assert (row["status"], row["detail"], row["attempts"]) == ("skipped", "non_positive_limit", 0)


def test_page_limit_with_zero_hits_is_degraded(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_ordered_request("/search").respond_with_json(
        {"resultList": {"result": []}, "nextCursorMark": "private continuation"}
    )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_s2 = args.skip_openalex = True
    path = run_literature_search(args, project_root=tmp_path, europepmc_base_url=httpserver.url_for(""))
    row = _matching_receipts(path)["Europe PMC"]
    assert (row["status"], row["outcome"], row["returned_count"]) == ("partial", "degraded", 0)
    assert row["truncated"] and row["truncated_reason"] == row["error_kind"] == "page_limit"
    assert row["http_status"] == 200 and not row["retry_exhausted"]
    assert "private continuation" not in json.dumps(row)


@pytest.mark.parametrize("status", [202, 206, 300])
@pytest.mark.parametrize("later", [False, True], ids=["first-page", "after-hit"])
def test_non_200_cannot_certify_an_empty_page(
    httpserver: HTTPServer, tmp_path: Path, status: int, later: bool
) -> None:
    if later:
        httpserver.expect_ordered_request("/paper/search").respond_with_json(
            {"total": 2, "next": 1, "data": [{"paperId": "first", "title": "Catalogue first"}]}
        )
    httpserver.expect_ordered_request("/paper/search").respond_with_json({"data": []}, status=status)
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_openalex = True
    args.query = "catalogue"
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    assert [p.s2_id for p in Corpus.load(path).papers] == (["first"] if later else [])
    row = _matching_receipts(path)["Semantic Scholar"]
    assert row["status"] == ("partial" if later else "error")
    assert row["outcome"] == "degraded" and row["truncated"]
    assert row["http_status"] == status and row["detail"] == f"HTTP {status}"
    assert row["error_kind"] == row["truncated_reason"] == "http_error"
    assert (row["returned_count"], row["attempts"], row["retries"]) == (int(later), 1 + int(later), 0)
    assert not row["retry_exhausted"] and not row["retry_after_seen"]
    assert [req.args["offset"] for req, _ in httpserver.log] == (["0", "1"] if later else ["0"])


@pytest.mark.parametrize(
    "bad",
    [
        {"paperId": "p", "title": "Catalogue \ud800"},
        {"title": "Catalogue \ud800"},
        {"title": "Catalogue abstract", "abstract": "hidden \udc00"},
        {"title": "Catalogue author", "authors": [{"name": "hidden \udfff"}]},
        {"title": "Catalogue reference", "references": [{"paperId": "hidden \ud800"}]},
        {"title": "Catalogue metadata", "externalIds": {"ArXiv": "hidden \udfff"}},
        {"title": "Catalogue PDF", "openAccessPdf": {"url": "hidden \ud800"}},
    ],
    ids=["identified", "title-hash", "abstract", "author", "reference", "external-id", "pdf"],
)
def test_unpaired_surrogate_rejects_only_one_record(httpserver: HTTPServer, tmp_path: Path, bad: dict) -> None:
    first = {"paperId": "before", "title": "Catalogue before \U0001f52d", "authors": [{"name": "A \U0001f680"}]}
    after = {"title": "Catalogue after"}
    # ASCII wire data exercises JSON escape decoding, including a valid surrogate pair.
    document = json.dumps({"total": 3, "data": [first, bad, after]}, ensure_ascii=True)
    httpserver.expect_request("/paper/search").respond_with_data(document, content_type="application/json")
    httpserver.expect_request("/works").respond_with_json(
        {"meta": {"count": 1}, "results": [{"id": "W1", "title": "Catalogue independent"}]}
    )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = True
    args.query = "catalogue"
    base = httpserver.url_for("")
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=base, openalex_base_url=base)
    papers = {paper.title: paper for paper in Corpus.load(path).papers}
    assert set(papers) == {first["title"], after["title"], "Catalogue independent"}
    assert papers[first["title"]].authors[0].name == "A \U0001f680"
    assert papers[after["title"]].canonical_id.startswith("title:")
    rows = _matching_receipts(path)
    row = rows["Semantic Scholar"]
    assert (row["status"], row["outcome"], row["error_kind"]) == ("partial", "degraded", "parse_error")
    assert row["truncated"] and row["detail"] == row["truncated_reason"] == "invalid_record"
    assert (row["attempts"], row["http_status"], row["returned_count"], row["new_records"]) == (1, 200, 2, 2)
    assert (rows["OpenAlex"]["outcome"], rows["OpenAlex"]["returned_count"]) == ("complete", 1)
    for filename in ("retrieval_report.json", "retrieval_run_manifest.json"):
        text = (path.parent / filename).read_text(encoding="utf-8")
        assert "hidden" not in text and "\ufffd" not in text
        json.dumps(json.loads(text), ensure_ascii=False).encode("utf-8")


def test_invalid_wire_bytes_degrade_the_page_without_replacement_text(
    httpserver: HTTPServer, tmp_path: Path
) -> None:
    httpserver.expect_ordered_request("/paper/search").respond_with_data(
        b'{"data":[{"title":"Catalogue \xff"}]}', content_type="application/json"
    )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_openalex = True
    args.query = "catalogue"
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    assert len(Corpus.load(path)) == 0
    row = _matching_receipts(path)["Semantic Scholar"]
    assert (row["status"], row["outcome"], row["error_kind"]) == ("error", "degraded", "parse_error")
    assert row["truncated_reason"] == "parse_error" and row["attempts"] == 1 and row["http_status"] == 200


def test_invalid_query_leaves_prior_corpus_and_receipts_intact(httpserver: HTTPServer, tmp_path: Path) -> None:
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_openalex = True
    args.query = "catalogue \ud800"
    args.clear_corpus = True
    data = Path(args.output_dir) / "data"
    data.mkdir(parents=True)
    prior = {
        "corpus.jsonl": b'{"title":"Retained"}\n',
        "retrieval_report.json": b'{"engines":[]}\n',
        "retrieval_run_manifest.json": b'{"run_mode":"retrieval"}\n',
    }
    for name, content in prior.items():
        (data / name).write_bytes(content)
    with pytest.raises(UnicodeEncodeError):
        run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    assert {item.name: item.read_bytes() for item in data.iterdir()} == prior
    assert not httpserver.log


@pytest.mark.parametrize("hint", ["90", "7"], ids=["over-budget", "recovered"])
def test_broken_429_body_keeps_wait_policy_in_both_receipts(
    httpserver: HTTPServer, tmp_path: Path, hint: str
) -> None:
    reply = Response("private", status=429, headers={"Retry-After": hint})
    reply.content_length = 100
    httpserver.expect_ordered_request("/paper/search").respond_with_response(reply)
    recovered = hint == "7"
    if recovered:
        httpserver.expect_ordered_request("/paper/search").respond_with_json(
            {"total": 1, "data": [{"paperId": "kept", "title": "Catalogue record"}]}
        )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_openalex = True
    args.query = "catalogue"
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    row = _matching_receipts(path)["Semantic Scholar"]
    assert row["rate_limit_hits"] == 1 and row["retry_after_seen"] and not row["retry_exhausted"]
    assert row["retry_after_exceeded"] is (not recovered)
    assert [p.s2_id for p in Corpus.load(path).papers] == (["kept"] if recovered else [])
    if recovered:
        assert (row["status"], row["outcome"], row["returned_count"]) == ("ok", "complete", 1)
        assert (row["attempts"], row["retries"], row["http_status"]) == (2, 1, 200)
        assert not row["truncated"] and row["error_kind"] is row["truncated_reason"] is None
    else:
        assert (row["status"], row["outcome"], row["returned_count"]) == ("error", "degraded", 0)
        assert (row["attempts"], row["retries"], row["http_status"]) == (1, 0, 429)
        assert row["truncated"] and row["truncated_reason"] == row["error_kind"] == "rate_limited"
        assert row["detail"] == "HTTP 429"
    assert [req.path for req, _ in httpserver.log] == ["/paper/search"] * (2 if recovered else 1)
    for filename in ("retrieval_report.json", "retrieval_run_manifest.json"):
        text = (path.parent / filename).read_text(encoding="utf-8")
        assert json.loads(text)["wait_mode"] == "simulated_loopback" and "private" not in text


def test_broken_success_body_exhausts_only_its_own_page(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_ordered_request("/paper/search").respond_with_json(
        {"total": 2, "next": 1, "data": [{"paperId": "kept", "title": "Catalogue entry"}]}
    )
    for _ in range(3):
        reply = Response(b'{"data":[]}', content_type="application/json")
        reply.content_length = 100
        httpserver.expect_ordered_request("/paper/search").respond_with_response(reply)
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_openalex = True
    args.query = "catalogue"
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    assert [p.s2_id for p in Corpus.load(path).papers] == ["kept"]
    row = _matching_receipts(path)["Semantic Scholar"]
    assert (row["status"], row["outcome"], row["error_kind"]) == ("partial", "degraded", "transport")
    assert (row["attempts"], row["retries"], row["http_status"], row["returned_count"]) == (4, 2, 200, 1)
    assert row["truncated"] and row["retry_exhausted"] and row["truncated_reason"] == "transport"
    assert [req.args["offset"] for req, _ in httpserver.log] == ["0", "1", "1", "1"]


@pytest.mark.parametrize("single_url", ["pubmed_esearch_url", "pubmed_efetch_url"])
def test_partial_injection_never_falls_back_to_default_hosts(
    httpserver: HTTPServer, tmp_path: Path, single_url: str
) -> None:
    httpserver.expect_ordered_request("/works").respond_with_json(
        {"message": {"items": [{"title": ["Catalogue local"]}]}}
    )
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    path = run_literature_search(
        args, project_root=tmp_path, crossref_base_url=httpserver.url_for(""),
        **{single_url: httpserver.url_for("/unpaired")},
    )
    assert [paper.title for paper in Corpus.load(path).papers] == ["Catalogue local"]
    rows = _matching_receipts(path)
    assert rows["Crossref"]["outcome"] == "complete"
    for source in ("arXiv", "Semantic Scholar", "OpenAlex", "PubMed"):
        assert rows[source]["detail"] == "not_injected_in_hermetic_run"
        assert rows[source]["outcome"] == "skipped" and rows[source]["attempts"] == 0
    assert [req.path for req, _ in httpserver.log] == ["/works"]
    assert _loopback_endpoint(httpserver.url_for("")) and _loopback_endpoint("http://[::1]:1234")
    assert not _loopback_endpoint("https://localhost.example.invalid")
    assert not _loopback_endpoint("https://127.0.0.1@example.invalid")


def test_malformed_bibliographic_fields_keep_valid_neighbors(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_request("/cr/works").respond_with_json(
        {"message": {"items": [
            {"title": [{"text": "Catalogue invalid"}]},
            {"title": [None, {"text": "Catalogue invalid"}, " ", "Catalogue Crossref"]},
            {"title": ["Catalogue negative"], "is-referenced-by-count": -1},
        ]}}
    )
    httpserver.expect_request("/paper/search").respond_with_json(
        {"data": [
            {"title": "Catalogue negative", "citationCount": -1},
            {"title": "Catalogue Scholar", "citationCount": None},
        ]}
    )
    httpserver.expect_request("/works").respond_with_json(
        {"results": [
            {"title": "Catalogue negative", "cited_by_count": -1},
            {"title": "Catalogue bad affiliation", "authorships": [
                {"author": {"display_name": "A"}, "institutions": [{"display_name": "\ud800"}]}
            ]},
            {"title": "Catalogue OpenAlex", "cited_by_count": None},
        ]}
    )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = True
    args.query = "catalogue"
    base = httpserver.url_for("")
    path = run_literature_search(
        args, project_root=tmp_path, crossref_base_url=httpserver.url_for("/cr"),
        semantic_scholar_base_url=base, openalex_base_url=base,
    )
    assert {p.title: p.citation_count for p in Corpus.load(path).papers} == {
        "Catalogue Crossref": 0, "Catalogue Scholar": 0, "Catalogue OpenAlex": 0,
    }
    rows = _matching_receipts(path)
    for source in ("Crossref", "Semantic Scholar", "OpenAlex"):
        row = rows[source]
        assert (row["outcome"], row["truncated_reason"], row["fetched"]) == ("degraded", "invalid_record", 1)


@pytest.mark.parametrize("bad", [{"title": None}, {"title": "Other \ud800"}], ids=["null", "surrogate"])
def test_invalid_preprint_text_is_not_a_nonmatch(httpserver: HTTPServer, tmp_path: Path, bad: dict) -> None:
    for server, item in (("biorxiv", bad), ("medrxiv", {"title": "Other topic"})):
        httpserver.expect_request(f"/details/{server}/2013-01-01/2099-12-31/0/json").respond_with_json(
            {"messages": [{"total": 1}], "collection": [item]}
        )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_s2 = args.skip_openalex = True
    args.query = "catalogue"
    path = run_literature_search(args, project_root=tmp_path, biorxiv_base_url=httpserver.url_for(""))
    assert len(Corpus.load(path)) == 0
    rows = _matching_receipts(path)
    assert rows["bioRxiv"]["outcome"] == "degraded" and rows["bioRxiv"]["truncated_reason"] == "invalid_record"
    assert rows["medRxiv"]["outcome"] == "empty" and not rows["medRxiv"]["truncated"]


def test_raw_slots_continue_past_a_page_of_nonobjects(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_ordered_request("/paper/search").respond_with_json({"data": [None], "total": 2, "next": 1})
    httpserver.expect_ordered_request("/paper/search").respond_with_json(
        {"offset": 1, "data": [{"title": "Catalogue next"}]}
    )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_openalex = True
    args.query = "catalogue"
    args.max_results = 2
    path = run_literature_search(args, project_root=tmp_path, semantic_scholar_base_url=httpserver.url_for(""))
    assert [p.title for p in Corpus.load(path).papers] == ["Catalogue next"]
    row = _matching_receipts(path)["Semantic Scholar"]
    assert (row["outcome"], row["truncated_reason"], row["attempts"]) == ("degraded", "invalid_record", 2)
    assert [req.args["offset"] for req, _ in httpserver.log] == ["0", "1"]


def test_preprint_raw_page_includes_rejected_slots(httpserver: HTTPServer, tmp_path: Path) -> None:
    prefix = "/details/biorxiv/2013-01-01/2099-12-31"
    httpserver.expect_ordered_request(f"{prefix}/0/json").respond_with_json(
        {"messages": [{"total": 101}], "collection": [{"title": "Other"}] * 99 + [None]}
    )
    httpserver.expect_ordered_request(f"{prefix}/100/json").respond_with_json(
        {"collection": [{"title": "Catalogue next"}]}
    )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_s2 = args.skip_openalex = True
    args.query = "catalogue"
    args.skip_medrxiv = True
    path = run_literature_search(args, project_root=tmp_path, biorxiv_base_url=httpserver.url_for(""))
    assert [p.title for p in Corpus.load(path).papers] == ["Catalogue next"]
    row = _matching_receipts(path)["bioRxiv"]
    assert (row["outcome"], row["truncated_reason"], row["attempts"]) == ("degraded", "invalid_record", 2)


def test_arxiv_raw_page_includes_rejected_slots(httpserver: HTTPServer, tmp_path: Path) -> None:
    entries = "".join(f"<entry><title>Catalogue {i}</title></entry>" for i in range(99))
    for page in (entries + "<entry/>", "<entry><title>Catalogue last</title></entry>"):
        httpserver.expect_ordered_request("/atom").respond_with_data(
            f'<feed xmlns="http://www.w3.org/2005/Atom"><totalResults>101</totalResults>{page}</feed>',
            content_type="application/atom+xml",
        )
    args = _base_args(tmp_path / "output")
    args.skip_s2 = args.skip_openalex = True
    args.query = "catalogue"
    args.max_results = 101
    path = run_literature_search(args, project_root=tmp_path, arxiv_base_url=httpserver.url_for("/atom"))
    titles = {p.title for p in Corpus.load(path).papers}
    assert len(titles) == 100 and "Catalogue last" in titles
    row = _matching_receipts(path)["arXiv[1]"]
    assert (row["outcome"], row["truncated_reason"], row["returned_count"]) == ("degraded", "invalid_record", 100)
    assert [req.args["start"] for req, _ in httpserver.log] == ["0", "100"]


@pytest.mark.parametrize("total", [0, 2], ids=["impossible", "more-than-requested"])
def test_advertised_total_is_checked_at_the_cap(httpserver: HTTPServer, tmp_path: Path, total: int) -> None:
    httpserver.expect_request("/works").respond_with_json(
        {"results": [{"title": "Catalogue OpenAlex"}], "meta": {"count": total}}
    )
    httpserver.expect_request("/api/v1/papers").respond_with_json(
        {"data": [{"title": "Catalogue Soviet"}], "total": total}
    )
    httpserver.expect_request("/search").respond_with_json(
        {"hitCount": total, "resultList": {"result": [{"title": "Catalogue Europe"}]}}
    )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_s2 = True
    args.query = "catalogue"
    args.max_results = 1
    base = httpserver.url_for("")
    path = run_literature_search(
        args, project_root=tmp_path, openalex_base_url=base, sovietrxiv_base_url=base, europepmc_base_url=base
    )
    assert {p.title for p in Corpus.load(path).papers} == {"Catalogue OpenAlex", "Catalogue Soviet", "Catalogue Europe"}
    rows = _matching_receipts(path)
    for source in ("OpenAlex", "SovietRxiv", "Europe PMC"):
        row = rows[source]
        assert row["returned_count"] == row["attempts"] == 1
        assert row["outcome"] == ("complete" if total else "degraded")
        assert row["truncated_reason"] == (None if total else "inconsistent_total")


@pytest.mark.parametrize(
    ("requested", "received", "kept"),
    [
        (["1", "2"], ["1", "1"], ["1"]),
        (["1", "2"], ["1", "99"], ["1"]),
        (["1", "2"], ["99", "2", "1"], ["1", "2"]),
        (["1"], [None], [None]),
        (["1", "2"], ["2", "1"], ["1", "2"]),
    ],
    ids=["duplicate", "unexpected", "overfull", "sparse-singleton", "reordered"],
)
def test_pubmed_reconciles_batch_identifiers(
    httpserver: HTTPServer, tmp_path: Path, requested: list, received: list, kept: list
) -> None:
    httpserver.expect_ordered_request("/esearch").respond_with_json({"esearchresult": {"idlist": requested}})
    articles = []
    for pmid in received:
        identifier = f"<PMID>{pmid}</PMID>" if pmid else ""
        articles.append(
            f"<PubmedArticle><MedlineCitation>{identifier}<Article><ArticleTitle>Catalogue {pmid}</ArticleTitle>"
            "</Article></MedlineCitation></PubmedArticle>"
        )
    httpserver.expect_ordered_request("/efetch").respond_with_data(
        "<PubmedArticleSet>" + "".join(articles) + "</PubmedArticleSet>", content_type="application/xml"
    )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_s2 = args.skip_openalex = True
    args.query = "catalogue"
    args.max_results = len(requested)
    path = run_literature_search(
        args, project_root=tmp_path, pubmed_esearch_url=httpserver.url_for("/esearch"),
        pubmed_efetch_url=httpserver.url_for("/efetch"),
    )
    assert {p.pmid for p in Corpus.load(path).papers} == set(kept)
    row = _matching_receipts(path)["PubMed"]
    assert row["attempts"] == 2 and row["returned_count"] == row["new_records"] == len(kept)
    if received == ["2", "1"]:
        assert row["outcome"] == "complete" and not row["truncated"]
    else:
        assert row["outcome"] == "degraded" and row["truncated_reason"] == "incomplete_batch"


def test_invalid_cursor_preserves_valid_unicode_in_both_receipts(httpserver: HTTPServer, tmp_path: Path) -> None:
    query = "catalogue \U0001f52d"
    httpserver.expect_ordered_request("/works").respond_with_json(
        {"results": [{"title": query}], "meta": {"count": 2, "next_cursor": "private\udfff"}}
    )
    args = _base_args(tmp_path / "output")
    args.query = query
    args.skip_arxiv = args.skip_s2 = True
    path = run_literature_search(args, project_root=tmp_path, openalex_base_url=httpserver.url_for(""))
    assert [p.title for p in Corpus.load(path).papers] == [query]
    row = _matching_receipts(path)["OpenAlex"]
    assert (row["status"], row["truncated_reason"], row["attempts"]) == ("partial", "invalid_cursor", 1)
    for filename in ("retrieval_report.json", "retrieval_run_manifest.json"):
        receipt = (path.parent / filename).read_text(encoding="utf-8")
        assert json.loads(receipt)["query"] == query and "private" not in receipt


def test_pubmed_skips_unencodable_id_before_fetching_neighbors(httpserver: HTTPServer, tmp_path: Path) -> None:
    httpserver.expect_ordered_request("/esearch").respond_with_json(
        {"esearchresult": {"idlist": ["1", "\ud800", "2"]}}
    )
    httpserver.expect_ordered_request(
        "/efetch", query_string={"db": "pubmed", "id": "1,2", "retmode": "xml"}
    ).respond_with_data(
        "<PubmedArticleSet>"
        "<PubmedArticle><MedlineCitation><PMID>1</PMID>"
        "<Article><ArticleTitle>Catalogue one</ArticleTitle></Article></MedlineCitation></PubmedArticle>"
        "<PubmedArticle><MedlineCitation><Article><ArticleTitle>Catalogue two</ArticleTitle></Article>"
        '</MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="pubmed">2</ArticleId>'
        "</ArticleIdList></PubmedData></PubmedArticle></PubmedArticleSet>",
        content_type="application/xml",
    )
    args = _base_args(tmp_path / "output")
    args.query = "catalogue"
    args.skip_arxiv = args.skip_s2 = args.skip_openalex = True
    path = run_literature_search(
        args, project_root=tmp_path, pubmed_esearch_url=httpserver.url_for("/esearch"),
        pubmed_efetch_url=httpserver.url_for("/efetch"),
    )
    assert {p.pmid for p in Corpus.load(path).papers} == {"1", "2"}
    row = _matching_receipts(path)["PubMed"]
    assert (row["outcome"], row["truncated_reason"], row["returned_count"]) == ("degraded", "invalid_record", 2)
    assert row["attempts"] == 2 and row["http_status"] == 200


@pytest.mark.parametrize(
    ("case", "expected", "reason"),
    [
        ("reference-only", [("Catalogue sparse", None)], "incomplete_batch"),
        ("primary", [("Catalogue primary", "7")], None),
        ("sparse-first", [("Catalogue genuine", "7")], "incomplete_batch"),
        ("conflicting-primary", [], "invalid_record"),
        ("conflicting-secondary", [], "invalid_record"),
        ("matching-ids", [("Catalogue match", "7")], None),
    ],
)
def test_pubmed_distinguishes_article_ids_from_references(
    httpserver: HTTPServer, tmp_path: Path, case: str, expected: list, reason: str | None
) -> None:
    def article(title: str, primary: str = "", secondary: str = "", cited: str = "7") -> str:
        return (
            f"<PubmedArticle><MedlineCitation>{primary}<Article><ArticleTitle>Catalogue {title}</ArticleTitle>"
            f"</Article></MedlineCitation><PubmedData><ArticleIdList>{secondary}</ArticleIdList>"
            "<ReferenceList><Reference><ArticleIdList>"
            f'<ArticleId IdType="pubmed">{cited}</ArticleId><ArticleId IdType="doi">10.1000/cited</ArticleId>'
            "</ArticleIdList></Reference></ReferenceList></PubmedData></PubmedArticle>"
        )

    primary = "<PMID>7</PMID>"
    secondary = '<ArticleId IdType="pubmed">7</ArticleId>'
    articles = {
        "reference-only": article("sparse"),
        "primary": article("primary", primary, cited="99"),
        "sparse-first": article("sparse") + article("genuine", primary),
        "conflicting-primary": article("bad", primary + "<PMID>99</PMID>"),
        "conflicting-secondary": article("bad", primary, secondary + '<ArticleId IdType="pubmed">99</ArticleId>'),
        "matching-ids": article("match", primary, secondary + secondary, cited="99"),
    }
    httpserver.expect_ordered_request("/esearch").respond_with_json({"esearchresult": {"idlist": ["7"]}})
    httpserver.expect_ordered_request("/efetch").respond_with_data(
        f"<PubmedArticleSet>{articles[case]}</PubmedArticleSet>", content_type="application/xml"
    )
    args = _base_args(tmp_path / "output")
    args.skip_arxiv = args.skip_s2 = args.skip_openalex = True
    args.max_results = 1
    args.query = "catalogue"
    path = run_literature_search(
        args, project_root=tmp_path, pubmed_esearch_url=httpserver.url_for("/esearch"),
        pubmed_efetch_url=httpserver.url_for("/efetch"),
    )
    papers = Corpus.load(path).papers
    assert [(paper.title, paper.pmid) for paper in papers] == expected
    assert all(paper.doi is None for paper in papers)
    row = _matching_receipts(path)["PubMed"]
    assert (row["attempts"], row["http_status"], row["returned_count"]) == (2, 200, len(expected))
    assert row["outcome"] == ("degraded" if reason else "complete")
    assert row["status"] == ("partial" if reason else "ok")
    assert row["truncated"] is (reason is not None)
    assert row["truncated_reason"] == reason


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("repeated", "invalid_offset"),
        ("malformed", "invalid_offset"),
        ("unknown-codec", "parse_error"),
        ("missing", None),
        ("correct", None),
    ],
)
def test_arxiv_reconciles_offsets_and_keeps_previous_pages(
    httpserver: HTTPServer, tmp_path: Path, case: str, reason: str | None
) -> None:
    prefix = (
        '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:os="http://a9.com/-/spec/opensearch/1.1/">'
        "<os:totalResults>101</os:totalResults>"
    )
    entries = "".join(f"<entry><title>Catalogue {i}</title></entry>" for i in range(100))
    first = f"{prefix}<os:startIndex>0</os:startIndex>{entries}</feed>"
    position = {"correct": "00100", "malformed": "1e2", "repeated": "0"}.get(case)
    echo = f"<os:startIndex>{position}</os:startIndex>" if position is not None else ""
    declaration = '<?xml version="1.0" encoding="x-no-such-feed-encoding"?>' if case == "unknown-codec" else ""
    last = f"{declaration}{prefix}{echo}<entry><title>Catalogue last</title></entry></feed>"
    for xml in (first, last):
        httpserver.expect_ordered_request("/atom").respond_with_data(
            xml.encode("utf-8"), content_type="application/atom+xml"
        )
    args = _base_args(tmp_path / "output")
    args.skip_s2 = args.skip_openalex = True
    args.query = "catalogue"
    args.max_results = 101
    path = run_literature_search(args, project_root=tmp_path, arxiv_base_url=httpserver.url_for("/atom"))
    titles = {f"Catalogue {i}" for i in range(100)}
    if reason is None:
        titles.add("Catalogue last")
    assert {p.title for p in Corpus.load(path).papers} == titles
    row = _matching_receipts(path)["arXiv[1]"]
    assert (row["attempts"], row["http_status"], row["returned_count"]) == (2, 200, len(titles))
    assert row["outcome"] == ("degraded" if reason else "complete")
    assert row["status"] == ("partial" if reason else "ok")
    assert row["truncated"] is (reason is not None)
    assert row["truncated_reason"] == reason
    assert [req.args["start"] for req, _ in httpserver.log] == ["0", "100"]


@pytest.mark.parametrize("total", [1, 2])
def test_excess_provider_rows_do_not_disappear_at_the_request_cap(
    httpserver: HTTPServer, tmp_path: Path, total: int
) -> None:
    def rows(source: str) -> list[dict]:
        return [{"title": f"Catalogue {source}"}, {"title": f"Catalogue extra {source}"}]

    # Only the first raw ID is in scope. An invalid first ID must not
    # pull its replacement from beyond retmax.
    ids = ["bad", "7"] if total == 1 else ["7", "8"]
    httpserver.expect_request(
        "/esearch", query_string={"db": "pubmed", "term": "catalogue", "retmax": "1", "retmode": "json"}
    ).respond_with_json({"esearchresult": {"count": total, "idlist": ids}})
    if total == 2:
        httpserver.expect_request(
            "/efetch", query_string={"db": "pubmed", "id": "7", "retmode": "xml"}
        ).respond_with_data(
            "<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>7</PMID>"
            "<Article><ArticleTitle>Catalogue PubMed</ArticleTitle></Article>"
            "</MedlineCitation></PubmedArticle></PubmedArticleSet>",
            content_type="application/xml",
        )
    # The only preprint match is outside the fixed 100-slot window.
    interval = "2013-01-01/2099-12-31"
    httpserver.expect_request(f"/details/biorxiv/{interval}/0/json").respond_with_json(
        {
            "messages": [{"status": "ok", "total": 99 + total}],
            "collection": [{"title": "Unrelated"}] * 100 + [{"title": "Catalogue extra bioRxiv"}],
        }
    )
    httpserver.expect_request(f"/details/medrxiv/{interval}/0/json").respond_with_json(
        {"messages": [{"status": "ok", "total": 0}], "collection": []}
    )
    httpserver.expect_request("/works").respond_with_json({"results": rows("OpenAlex"), "meta": {"count": total}})
    httpserver.expect_request("/api/v1/papers").respond_with_json({"data": rows("Soviet"), "total": total})
    httpserver.expect_request("/search").respond_with_json(
        {"hitCount": total, "resultList": {"result": rows("Europe")}}
    )
    httpserver.expect_request("/paper/search").respond_with_json({"total": total, "data": rows("Scholar")})
    httpserver.expect_request("/cr/works").respond_with_json(
        {"message": {"total-results": total, "items": [{"title": [p["title"]]} for p in rows("Crossref")]}}
    )
    httpserver.expect_request("/atom").respond_with_data(
        f'<feed xmlns="http://www.w3.org/2005/Atom"><totalResults>{total}</totalResults>'
        "<entry><title>Catalogue arXiv</title></entry><entry><title>Catalogue extra arXiv</title></entry></feed>",
        content_type="application/atom+xml",
    )
    args = _base_args(tmp_path / "output")
    args.max_results = 1
    args.query = "catalogue"
    base = httpserver.url_for("")
    path = run_literature_search(
        args, project_root=tmp_path, arxiv_base_url=httpserver.url_for("/atom"), openalex_base_url=base,
        crossref_base_url=httpserver.url_for("/cr"), sovietrxiv_base_url=base, europepmc_base_url=base,
        semantic_scholar_base_url=base, biorxiv_base_url=base,
        pubmed_esearch_url=httpserver.url_for("/esearch"), pubmed_efetch_url=httpserver.url_for("/efetch"),
    )
    expected = {f"Catalogue {name}" for name in ("arXiv", "OpenAlex", "Crossref", "Soviet", "Europe", "Scholar")}
    if total == 2:
        expected.add("Catalogue PubMed")
    assert {paper.title for paper in Corpus.load(path).papers} == expected
    receipts = _matching_receipts(path)
    empty = receipts["medRxiv"]
    assert (empty["status"], empty["outcome"], empty["returned_count"], empty["attempts"]) == ("ok", "empty", 0, 1)
    assert not empty["truncated"] and empty["truncated_reason"] is empty["error_kind"] is None
    pubmed = receipts["PubMed"]
    assert (pubmed["status"], pubmed["outcome"], pubmed["http_status"]) == ("partial", "degraded", 200)
    assert (pubmed["attempts"], pubmed["returned_count"]) == ((1, 0) if total == 1 else (2, 1))
    assert pubmed["truncated"] and pubmed["truncated_reason"] == ("invalid_record" if total == 1 else "overfull_page")
    assert [req.args["id"] for req, _ in httpserver.log if req.path == "/efetch"] == ([] if total == 1 else ["7"])
    for name in ("arXiv[1]", "OpenAlex", "Crossref", "SovietRxiv", "Europe PMC", "Semantic Scholar", "bioRxiv"):
        row = receipts[name]
        assert row["attempts"] == 1 and row["returned_count"] == (0 if name == "bioRxiv" else 1)
        assert row["status"] == "partial" and row["outcome"] == "degraded" and row["truncated"]
        assert row["truncated_reason"] == ("inconsistent_total" if total == 1 else "overfull_page")
