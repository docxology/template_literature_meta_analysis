"""PubMed E-utilities search client.

Provides a keyless adapter for PubMed's E-utilities search and fetch
endpoints. PMID identifiers are retrieved from ``esearch.fcgi`` and then
resolved to article metadata via ``efetch.fcgi``. All search errors are
recorded on the returned list, retaining earlier successful batches.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET  # noqa: S405 — used only for type hints / ParseError
from typing import Callable, Optional

from defusedxml.ElementTree import fromstring as _safe_fromstring

import requests

from template_literature_meta_analysis.literature.http import request_with_retry

from .models import Author, Paper
from .search_result import SearchResult, page_total, response_json, response_object

logger = logging.getLogger(__name__)

PUBMED_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

# Max PMIDs per efetch GET request — keeps the ``id`` query string under the
# server URI length limit (large idlists otherwise return HTTP 414).
EFETCH_BATCH_SIZE = 200


def _normalized_element_text(element: Optional[ET.Element]) -> str:
    if element is None:
        return ""
    text = "".join(element.itertext())
    return " ".join(text.split())


def _parse_pubmed_article(xml_element: ET.Element) -> Paper:
    # Reference lists carry identifiers for other papers. Only identifiers
    # attached directly to this article may satisfy an efetch request.
    identifiers = {
        text
        for path in ("./MedlineCitation/PMID", "./PubmedData/ArticleIdList/ArticleId[@IdType='pubmed']")
        for element in xml_element.findall(path)
        if (text := _normalized_element_text(element))
    }
    if len(identifiers) > 1:
        raise ValueError("Conflicting PubMed identifiers")
    pmid = next(iter(identifiers), None)

    title = _normalized_element_text(xml_element.find(".//Article/ArticleTitle"))

    abstract_segments = []
    for abstract_text in xml_element.findall(".//Article/Abstract/AbstractText"):
        segment = _normalized_element_text(abstract_text)
        if segment:
            abstract_segments.append(segment)
    abstract = " ".join(abstract_segments)

    authors: list[Author] = []
    for author_element in xml_element.findall(".//Article/AuthorList/Author"):
        collective_name = _normalized_element_text(author_element.find("CollectiveName"))
        if collective_name:
            authors.append(Author(name=collective_name))
            continue

        fore_name = _normalized_element_text(author_element.find("ForeName"))
        last_name = _normalized_element_text(author_element.find("LastName"))
        author_name = " ".join(part for part in (fore_name, last_name) if part)
        if author_name:
            authors.append(Author(name=author_name))

    year: Optional[int] = None
    year_text = _normalized_element_text(xml_element.find(".//Article/Journal/JournalIssue/PubDate/Year"))
    if year_text:
        try:
            year = int(year_text)
        except ValueError:
            year = None

    venue_text = _normalized_element_text(xml_element.find(".//Article/Journal/Title"))
    venue = venue_text or None

    doi_text = _normalized_element_text(xml_element.find("./PubmedData/ArticleIdList/ArticleId[@IdType='doi']"))
    doi = doi_text or None

    return Paper(
        title=title,
        abstract=abstract,
        authors=authors,
        year=year,
        doi=doi,
        pmid=pmid,
        venue=venue,
    )


def search_pubmed(
    query: str,
    *,
    esearch_url: str = PUBMED_ESEARCH_URL,
    efetch_url: str = PUBMED_EFETCH_URL,
    max_results: int = 100,
    session: Optional[requests.Session] = None,
    delay_override: Optional[Callable[[float], None]] = None,
    efetch_batch_size: int = EFETCH_BATCH_SIZE,
) -> SearchResult:
    """Fetch metadata in bounded batches and preserve partial results."""
    http = session or requests.Session()
    papers = SearchResult()

    try:
        esearch_response = request_with_retry(
            http,
            "GET",
            esearch_url,
            params={
                "db": "pubmed",
                "term": query,
                "retmax": max_results,
                "retmode": "json",
            },
            delay_override=delay_override,
            stats=papers.http,
        )

        try:
            esearch_payload = response_json(esearch_response)
        except ValueError as exc:
            raise ValueError("PubMed esearch returned invalid JSON") from exc

        result = response_object(esearch_payload).get("esearchresult")
        esearch_result = response_object(result)
        errors = esearch_result.get("errorlist")
        if esearch_result.get("ERROR") or (any(errors.values()) if isinstance(errors, dict) else errors):
            raise ValueError("PubMed esearch returned an error")
        idlist = esearch_result.get("idlist")
        if not isinstance(idlist, list):
            raise ValueError("PubMed esearch payload missing idlist")

        unique: dict[str, None] = {}
        # retmax limits raw slots. A rejected ID cannot admit a later
        # unrequested record from an oversized search response.
        for raw_id in idlist[:max_results]:
            pmid = raw_id.strip() if isinstance(raw_id, str) else ""
            if not pmid.isascii() or not pmid.isdecimal() or pmid in unique:
                papers.truncate("invalid_record")
                continue
            unique[pmid] = None
        pmids = list(unique)
        total = page_total(esearch_result.get("count"))
        if total is not None and len(idlist) > total:
            papers.truncate("inconsistent_total")
        elif len(idlist) > max_results:
            papers.truncate("overfull_page")
        elif total is not None and len(pmids) < min(total, max_results):
            papers.truncate("short_page")
        if not pmids:
            return papers

        # efetch is a GET; passing hundreds of PMIDs in one ``id`` query string
        # overruns the server URI limit (HTTP 414). Fetch in bounded batches and
        # concatenate the parsed articles.
        for start in range(0, len(pmids), efetch_batch_size):
            batch = pmids[start : start + efetch_batch_size]
            efetch_response = request_with_retry(
                http,
                "GET",
                efetch_url,
                params={
                    "db": "pubmed",
                    "id": ",".join(batch),
                    "retmode": "xml",
                },
                delay_override=delay_override,
                stats=papers.http,
            )
            try:
                root = _safe_fromstring(efetch_response.content)
            except ET.ParseError as exc:
                raise ValueError("PubMed efetch returned invalid XML") from exc
            if root.tag != "PubmedArticleSet" or root.find(".//ERROR") is not None:
                raise ValueError("PubMed efetch returned an error")
            articles = root.findall("./PubmedArticle")
            records = SearchResult()
            records.collect(articles, _parse_pubmed_article)
            if records.truncated_reason:
                papers.truncate("invalid_record")
            missing = set(batch)
            for paper in records:
                if paper.pmid in missing:
                    missing.remove(paper.pmid)
                    papers.append(paper)
                elif paper.pmid is None and len(articles) == len(batch) == 1:
                    # Retain a sparse singleton as before. Its identity remains
                    # unverified, so the missing PMID still degrades the batch.
                    papers.append(paper)
                else:
                    papers.truncate("incomplete_batch")
            if missing or len(articles) != len(batch):
                papers.truncate("incomplete_batch")
        return papers
    except Exception as exc:  # noqa: BLE001 -- preserve the client's non-raising API
        papers.fail(exc)
        logger.warning("PubMed search stopped early: %s", papers.detail)
        return papers
    finally:
        if session is None:
            http.close()
