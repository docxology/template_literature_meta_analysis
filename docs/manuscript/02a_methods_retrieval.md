# Retrieval and De-duplication

{{RETRIEVAL_SUMMARY}}

The configuration lists {{N_ENGINES}} enabled adapters ({{ENGINE_LIST}}).
Available adapters include OpenAlex [@priem2022openalex], Crossref [@hendricks2020crossref],
PubMed/Entrez [@sayers2022entrez] and Semantic Scholar [@kinney2023semantic].
SovietRxiv [@sovietrxiv] and ChinaRxiv share a translated-preprint API.
The bioRxiv and medRxiv adapters filter titles and abstracts locally.
A separate optional step can query Unpaywall [@piwowar2018state] for
open-access locations. Enabling an adapter or a lookup does not show that
it ran on any particular record.

## Engine Details

The settings below describe how the adapters are intended to operate.
The recorded search cannot establish current service availability,
rate limits or credential requirements.

| Engine | Rate limit | Pagination | Auth |
| --- | --- | --- | --- |
| arXiv | 3s between requests | 100/page, offset | Keyless |
| Semantic Scholar | 1 req/s (unauth.) | 100/page, offset | Optional key |
| OpenAlex | Polite pool (mailto) | 200/page, cursor | Keyless |
| Crossref | Polite pool (mailto) | 1,000/page, offset | Keyless |
| PubMed | NCBI usage policy | retstart/retmax | Keyless |
| SovietRxiv | 30/min (300/min polite) | 1–100/page, cursor | `X-API-Email` |
| ChinaRxiv | 30/min (300/min polite) | 1–100/page, cursor | `X-API-Email` |
| Europe PMC | ~10 req/s (undocumented hard limit) | Up to 1,000/page | Keyless |
| bioRxiv/medRxiv | No documented limit | 100/page fixed, cursor | Keyless |

: Adapter settings and access conventions. Inclusion here does not establish a recorded attempt. {#tbl:adapter_settings}

New searches record fetched, new-record and duplicate counts in
`output/data/retrieval_report.json`. A completed search may return zero
records. Failed searches report an error or a partial result, and a page
limit can leave a search incomplete even when no records match. Earlier
reports may conflate failures and empty responses. An engine returning
records need not contribute a unique record to the final corpus.

## Canonical Identifier Hierarchy

The pipeline ranks identifiers as DOI $>$ PMID $>$ arXiv ID $>$ Semantic Scholar
ID $>$ OpenAlex ID, with a stable digest of the normalized title as a fallback.
It strips DOI resolver prefixes and ignores case. For duplicate keys it keeps
the record with the largest number of populated optional fields. Identifier
counts were {{DOI_COUNT}} for DOI, {{OPENALEX_ID_COUNT}} for OpenAlex and
{{ARXIV_ID_COUNT}} for arXiv. The retained file has $N = {{CORPUS_SIZE}}$ record keys. Of the
{{ANALYZED_CORPUS_SIZE}} records in the analysis subset, {{TEMPORAL_TOTAL_PAPERS}}
date from {{YEAR_START}} to {{YEAR_END}}.

## Relevance Filtering

The retrieval stage can match any keyword ({{KEYWORDS_RELEVANCE}})
in titles or abstracts, ignoring case. An empty keyword list falls back to
the original query, including its quoted phrases and `OR` alternatives.
The runner then applies the configured year cutoff and merges metadata
duplicates. Stage 02 separately excludes dated records before
{{ANALYSIS_MIN_YEAR}} and retains undated records for non-temporal analyses.
