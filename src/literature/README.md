# Literature Retrieval Module

Multi-source corpus generation for the literature meta-analysis. Retrieves papers from
ten independently toggled engines (arXiv, Semantic Scholar, OpenAlex, Crossref, PubMed,
SovietRxiv, ChinaRxiv, Europe PMC, bioRxiv, and medRxiv), deduplicates by canonical identifier, and
persists to JSONL.

## Components

### `models.py`
The core data structures are `Paper`, `Author` and `Citation`.
`Paper.canonical_id` uses the identifier order below. The corpus uses
`Paper.metadata_completeness` to select the richer version of a duplicate.

Key fields on `Paper`:
- `title, abstract, year` — searches require a nonblank title. The abstract can be empty and the year unknown.
- `doi, pmid, arxiv_id, s2_id, openalex_id` — identifier cascade
- `citation_count` — used in hypothesis scoring weight `log(1 + citations)`
- `references: list[str]` — raw reference strings for citation network resolution
- `pdf_url, is_open_access` — used by the opt-in full-text ingestion stage

### `corpus.py`
`Corpus` class: dict-backed collection keyed by `paper.canonical_id`. `add(paper)` merges
with existing by keeping the version with higher `metadata_completeness`. `deduplicate_by_metadata()`
collapses normalized title+author duplicates after a multi-source run, with optional preprint
preference. `merge(other_corpus)` incorporates all papers from another corpus. JSONL persistence:
each line is a JSON-serialized `Paper.to_dict()`.

Key methods:
- `add(paper)` — deduplication merge
- `merge(other)` — in-place corpus merge
- `filter_by_year(start, end) -> Corpus`
- `filter_by_subfield(subfield) -> Corpus` — classifies on-the-fly; expensive on large corpora
- `save(path)` / `Corpus.load(path)` — JSONL I/O

### `arxiv_client.py`
Searches arXiv Atom API (`https://export.arxiv.org/api/query`). Pagination: 100 results per page.
Rate limiting: 3s between requests. Retries: 3 attempts with exponential backoff. Parses XML
Atom format; strips version suffix from arXiv IDs for deduplication canonicalization.

- `search_arxiv(query, max_results, base_url, session, rate_limit_seconds) -> list[Paper]`

### `semantic_scholar.py`
Searches Semantic Scholar Graph API (`/paper/search`). Offset pagination: 100 per page.
Uses the shared GET retry policy below. Returns rich metadata including reference IDs for citation
network construction.

- `search_semantic_scholar(query, max_results, base_url, session) -> list[Paper]`
- `get_paper_details(paper_id, base_url, session) -> Paper`

### `openalex_client.py`
Searches OpenAlex `/works` endpoint. Cursor-based pagination: 200 per page (more robust
than offset). Reconstructs abstracts from OpenAlex inverted-index format. Parses ORCID and
DOI URL prefixes automatically.

- `search_openalex(query, max_results, base_url, session) -> list[Paper]`
- `get_work_by_doi(doi, base_url, session) -> Paper`

### `crossref_client.py`
Searches the Crossref `/works` REST endpoint (keyless, polite pool via `mailto` param).
Cursor/offset pagination depending on endpoint. Broad multidisciplinary DOI registry
covering journal articles, books, and conference proceedings.

- `search_crossref(query, max_results, base_url, session) -> list[Paper]`

### `pubmed_client.py`
The search uses NCBI Entrez `esearch` with a result limit, then `efetch` in
batches. Only IDs in the requested search prefix are eligible for fetching,
even if some of those slots are invalid. Each fetch checks the entire batch
against the requested IDs. Only the primary citation PMID and the article's
own PubMed IDs can establish its identity. All nonblank values must agree.
IDs on cited papers are ignored. Each requested PMID can contribute at most
one record. Duplicate, unexpected or missing identities make the batch
incomplete. A single article without an identifier can still be retained for
a one-ID request. Its identity remains unverified and the outcome is degraded.

- `search_pubmed(query, max_results, esearch_url, efetch_url, session) -> list[Paper]`

### `sovietrxiv_client.py`
Unified client for SovietRxiv/RussiaRxiv (translated Soviet-era preprints from Math-Net.Ru
and CyberLeninka) and ChinaRxiv (translated Chinese preprints from ChinaXiv) — same API,
different `source` parameter (`"russiarxiv"` or `"chinaxiv"`) and hostname. Keyless;
`api_email` activates the polite rate-limit pool (300/min vs 30/min anonymous).

- `search_sovietrxiv(query, max_results, base_url, session, api_email, source) -> list[Paper]`

### `europepmc_client.py`
Searches the Europe PMC `/search` endpoint (keyless biomedical aggregator covering PubMed,
PMC, patents, and preprints). Single-request pagination via `pageSize` (capped at 1000).

- `search_europepmc(query, max_results, base_url, session) -> list[Paper]`

### `biorxiv_client.py`
Queries the shared bioRxiv/medRxiv `details/{server}/{interval}/{cursor}/json` endpoint.
The client filters titles and abstracts locally. Required terms and quoted
phrases form a group. `OR` separates alternatives. If the reported archive
size exceeds the 20-page budget, the first page supplies a total and the
remaining requests walk backward from the newest page. Missing totals require
forward pagination. The engines share this policy and retain separate labels.

- `search_biorxiv(query, max_results, base_url, session, server) -> list[Paper]`

### `query_router.py`
Heuristic query router for the multi-backend search runner. Detects academic, industry, and mixed
queries; prefers preprint engines for preprint-heavy queries; and returns the engine dispatch order
across all ten engines.

- `QueryRouter.route(query, available_sources) -> QueryRoute`

### `engine_dispatch.py`
`ENGINE_SPECS` lists the ten engines, their CLI skip flags and config keys.
The standalone `engine_enabled()` helper exempts arXiv, Semantic Scholar and
OpenAlex from its injection check. The runner uses `dispatch_ordered()`
to invoke registered engines in the query router's chosen order. Each of the
ten engines checks its own supplied endpoints.

- `EngineSpec(name, skip_flag, config_key).enabled(args, engines, *, fast_api, injected) -> bool`
- `engine_enabled(spec, args, engines, *, fast_api, url_injected) -> bool`
- `dispatch_ordered(route_order, runners) -> None`

### `bibliography.py`
Unified BibTeX export: normalizes every `Paper` (regardless of source engine) into a `BibEntry`,
generates collision-free citation keys (`author+year+title-word`, disambiguated on collision),
escapes LaTeX-special characters, and renders the whole corpus to a single `.bib` file. Backs
`scripts/09_export_bibliography.py`.

- `paper_to_bibentry(paper, *, used_keys=None) -> BibEntry`
- `generate_citation_key(paper, used_keys) -> str`
- `render_entries(entries) -> str`
- `corpus_to_bibtex(corpus) -> str`

### `fulltext_download.py`
Full-text resolution, download, and extraction. Resolves open-access PDF URLs via Unpaywall
(opt-in, `unpaywall_email` config), downloads with retry, extracts plaintext and figures from
PDFs, validates response media and PDF magic bytes before persistence, and
reports coverage/extraction statistics across the corpus. Backs the opt-in
producer `scripts/11_fulltext_download.py`; script `06` performs metadata-only
availability assessment.

- `resolve_fulltext_url(paper, unpaywall_email, base_url, session) -> str | None`
- `download_fulltext(paper, dest_dir, session) -> Path | None`
- `extract_fulltext_text(pdf_path) -> str | None`
- `extract_figures(pdf_path, dest_dir, *, stem) -> list[Path]`
- `download_and_extract_fulltext(corpus, dest_dir, *, unpaywall_email, session) -> dict`
- `assess_fulltext_availability(papers) -> dict`
- `assess_fulltext_extraction(corpus, fulltext_dir) -> dict`

### `evaluation.py`
Corpus-level metrics and routing summary helper used by the stage-07 evaluation harness.

- `evaluate_corpus(corpus, query=None, claim_verdicts=None) -> dict`

## Deduplication Strategy

Across all ten sources, `Corpus.add()` keeps the record with higher
`metadata_completeness` when the canonical IDs agree. It chooses the first
available identifier in this order.

```
DOI > PMID > arXiv ID > Semantic Scholar ID > OpenAlex ID > title hash
```

The fallback uses the first 16 hexadecimal characters of SHA-1 over the
lowercased, trimmed title in UTF-8. Different titles can share a key.
SovietRxiv and ChinaRxiv records can receive a title key while another
version has a DOI. A later comparison of normalized titles and author
signatures can merge records with different keys.

## Output

`output/data/corpus.jsonl` — one JSON object per line, each representing a `Paper`.
`output/data/literature_evaluation.json` — corpus summary from the stage-07 evaluation harness.
`output/data/bibliography.bib` — unified BibTeX export from `scripts/09_export_bibliography.py`.
The runner writes `retrieval_report.json` and `retrieval_run_manifest.json`.
The original `status` field remains compatible with manuscript extraction.
New observations distinguish these outcomes.

| `status` | `outcome` | Meaning |
| --- | --- | --- |
| `ok` | `complete` | Returned records within the requested limit |
| `ok` | `empty` | Completed the requested search with zero matches |
| `partial` | `degraded` | Incomplete results, possibly zero matches |
| `error` | `degraded` | Search failed without usable records |
| `skipped` | `skipped` | No search attempted |

Only HTTP 200 can supply a result page. The helper rejects pending responses,
partial representations and redirects before reading their bodies. It never
follows a redirect. Failures on later pages leave earlier usable records
available. A wrong echoed offset in arXiv or Semantic Scholar invalidates
that page. An oversized result page degrades the search. Only the requested
prefix is eligible, or the first 100 slots for a fixed-size preprint page.
The client stops paging and can still fetch the eligible PubMed IDs.
A wrong next offset or a continuation at the declared total in Semantic
Scholar keeps the page's usable rows and marks the search incomplete.

A short page can have a valid continuation. Offsets count raw provider slots,
including rejected rows. Records must serialize to strict UTF-8, including
nested author and reference data. An escaped lone surrogate, missing title
or negative citation count degrades a scan with `invalid_record`. Other valid
rows remain available. Malformed UTF-8 on the wire invalidates the JSON page.
Preprint records are checked before local query matching. Reaching the
requested limit can complete a search even if more hits exist. An impossible
total or an exhausted scan budget can still produce a partial result.

Both files carry `returned_count` (the existing `fetched` count before merging
and filtering), `new_records`, `duplicates` and `elapsed_ms` through the merge.
If merging raises, counts cover only the merged prefix. The report also
retains `elapsed_seconds`. Durations vary between runs. A degraded row has
`truncated` set, a bounded `truncated_reason`, and an `error_kind` from
`rate_limited`, `http_error`, `auth`, `timeout`, `transport`, `parse_error`,
`page_limit` or `unexpected`. The existing `detail` field keeps the HTTP
code, exception class or pagination reason.

`attempts`, `retries` and `rate_limit_hits` count shared-helper activity
across all pages and batches of one engine query. Skips have zero attempts.
Legacy callables can leave the number unknown. `http_status` describes the
last response headers, even if the body failed. It is null when the last
attempt received no response. Counts exclude retries inside custom adapters.

Each GET has at most three helper attempts for HTTP 429, 500, 502, 503, 504
and transient transport failures. The helper checks status and `Retry-After`
before reading any body. It closes discarded responses and retries interrupted
HTTP 200 reads within the same budget. Explicit streaming callers own their
subsequent reads. Backoff includes jitter. A valid interval or HTTP date sets
a minimum wait for a retry. Above 30 seconds the helper stops instead of
retrying early. Invalid hints use normal backoff. `retry_after_seen` records
header presence. `retry_after_exceeded` records the wait cap and
`retry_exhausted` the attempt cap. A recovered request retains its counters
and can complete successfully. The retry budget applies to one GET. It
does not enforce a provider-wide cooldown across queries. Simulated waits
in local tests cannot establish the timing of live requests.

Supplying any URL to the runner restricts it to the supplied endpoints.
PubMed requires both URLs. Both receipts record `wait_mode`. The runner uses
`simulated_loopback` only when every supplied endpoint is local. Otherwise
it uses `normal` waits. A newly documented resume without retrieval uses
`not_attempted`. Historical receipts retain their original fields. A zero
without corroborating diagnostics cannot establish a rate limit or a genuine
empty result.

The manuscript uses `{{RETRIEVAL_SUMMARY}}` for observed coverage and
`{{N_ENGINES}}` for configuration. Multiple arXiv query rows count as one
engine. A positive fetched count precedes corpus filtering and de-duplication.

See [AGENTS.md](AGENTS.md) for agent constraints and extension guidance.

## Bounded live workflow identity

The generation schema retains a list of one to three source-quoted nodes and
assigns distinct identifiers by list position (`n0`, `n1`, `n2`) before generation.
The producer keeps every returned node and field; it does not relabel, deduplicate,
retry or discard malformed output. The unchanged strict parser still refuses
duplicate IDs, fabricated quotes and invalid fields. Dependency/cycle signals
remain domain observations, and these uncalibrated partial workflow annotations
do not establish scientific validity or a complete paper workflow.
