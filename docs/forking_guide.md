# Forking & Re-targeting Guide — `template_literature_meta_analysis`

The search, taxonomy and hypotheses are configurable. The bundled chapters
describe a particular retained analysis. A new topic needs its own evidence,
source review and manuscript wording. Preserve the original configuration
and output outside the fork.

## Start with a clean project

Use the [standalone guide](../STANDALONE.md) to create and prepare the fork.
From the prepared project root, check the software with the generated example.

```bash
.venv/bin/python -IB scripts/generate_fixture_corpus.py --demo
```

This writes a new external directory and stops at synthetic charts. Changing
the example identifier stem does not change the subject of its text.
See the [two workflows](rendering_pipeline.md) before running individual
commands. A new search needs separate provider preparation and authorization.
Keep an independent record of the configuration, corpus and actual search
observations. Review any new source manifest alongside the chapter changes.

## The single control surface: `config.yaml`

In a standalone checkout (like this one) the file is `docs/manuscript/config.yaml`;
the Template monorepo fork examples below use the project-local
`manuscript/config.yaml` layout. Everything you need to re-target lives under
`project_config:`. The blocks, in the order you'll touch them:

### 1. `search` — what to fetch and how to filter

```yaml
project_config:
  search:
    term: "modafinil"                       # human-readable topic; drives titles, captions, word-cloud
    query: '"modafinil" OR "provigil" OR "armodafinil"'   # query for S2/OpenAlex/Crossref/PubMed
    start_year: 1990                        # drop anything older
    max_results: 1000                       # per-engine cap
    engines:                                # turn engines on/off independently
      arxiv: true
      openalex: true
      semantic_scholar: true
      crossref: true
      pubmed: true
    arxiv_queries:                          # arXiv uses its own field-prefixed syntax
      - 'all:"modafinil"'
      - 'all:"armodafinil"'
    relevance_keywords:                     # a paper is kept iff title+abstract contains ≥1 (case-insensitive)
      - "modafinil"
      - "wakefulness"
      - "narcolepsy"
```

**How the query is used per engine:** `query` is sent verbatim to Semantic
Scholar, OpenAlex, Crossref, and PubMed. arXiv is queried separately with each
entry in `arxiv_queries` (its API needs `all:"…"`/`ti:"…"` field prefixes).
If you leave `arxiv_queries`/`relevance_keywords` empty, the runner derives a
sensible fallback from `term`.

**Relevance filter (read this before you widen your keywords):** after retrieval,
a paper is dropped unless its title+abstract contains at least one
`relevance_keyword`. Keywords are matched **case-insensitively**, and an empty
list is treated as "no filter" (so you can't accidentally empty the corpus) —
but **over-narrow keywords silently shrink your corpus**. Start broad, inspect
`output/data/corpus.jsonl`, then tighten.

### 2. `subfield_keywords` — your taxonomy

Each top-level key is a subfield bucket; its list is the keyword set that
classifies a paper into that bucket. **Any number of buckets is supported** —
the `{{SUBFIELD_TABLE}}` and subfield figures adapt automatically.

```yaml
  subfield_keywords:
    clinical_sleep: ["narcolepsy", "shift work", "sleep apnea", "wakefulness"]
    cognition:      ["working memory", "attention", "executive function"]
    # … add/rename/remove buckets freely
```

### 3. `hypothesis_definitions`

Assign a stable `id` to each question and review its exact meaning. The
optional knowledge-graph stage can produce candidate assertions. The bundled
`{{HYPOTHESIS_TABLE}}` displays only pending or withheld status. Matching
identifiers alone cannot establish evidence for a changed question.

### 4. Front-matter & optional blocks

- `paper.{title,subtitle}`, top-level `keywords:` — shown on the title page / abstract.
- `embeddings` — offline-deterministic `tfidf_svd` by default (`n_components`,
  `max_features`, `seed`); set `method: transformer` + install the `embeddings`
  extra to upgrade.
- `fulltext` — opt-in OA full-text download (needs an Unpaywall `email`).
- `knowledge_graph` / `llm_extraction` — stage-03 LLM settings (Ollama model,
  `min_confidence`, `max_papers`).

## The pipeline, end to end

| Stage | Script | Reads | Writes | Notes |
|---|---|---|---|---|
| 1 | `01_literature_search.py` | config | `output/data/corpus.jsonl` | Ten-engine capability registry in [`ENGINE_SPECS`](../src/literature/engine_dispatch.py): arXiv, Semantic Scholar, OpenAlex, Crossref, PubMed, SovietRxiv, ChinaRxiv, Europe PMC, bioRxiv, medRxiv; enabled engines are config-owned. Cross-engine de-dup; `--clear-corpus --no-resume` for a fresh run. |
| 2 | `02_meta_analysis_pipeline.py` | corpus | subfield/temporal/tfidf/topics/citation JSON + `citation_graph.gml` | deterministic (seeded) |
| 3 | `03_build_knowledge_graph.py` | corpus | nanopublications (JSONL + RDF/TriG), hypothesis scores | **optional** — needs Ollama; `--max-papers N` to sample |
| 4 | `04_generate_figures.py` | Verified stage 02 analysis | [Report figures](../src/visualization/README.md) and registry | Use a fresh output directory. Partial diagnostics cannot supply the retained report. |
| 5 | `05_inject_variables.py` | Reviewed source, inputs and complete charts | Hydrated chapters and private variable map | Run last for a separately reviewed paper |
| 6 | `06_fulltext_assessment.py` | Corpus | Metadata assessment | Analyze a new corpus separately and preserve the original assessment |

## Reviewing the new report

The bundled `RETAINED_PROVENANCE` token binds the original input set to
specific wording. A new review must establish its own provenance before
hydration. Check the new domain vocabulary, classification priorities,
unmatched records, measurement denominators and evidence limitations.
Reassess all captions and tables, including historical assertions and
workflow coverage. Test new tokens through the [variable extractors](syntax_guide.md).

## Verify your fork

```bash
# tests (90% project gate, zero mocks)
uv run pytest projects/working/my_review/tests/ --cov=projects/working/my_review/src --cov-fail-under=90 -q

# no unresolved tokens leaked into the rendered manuscript
grep -ro '{{[A-Z_0-9]*}}' projects/working/my_review/output/manuscript/ ; echo "exit=$? (1 = none found = good)"

# drift checker (global template integrity)
uv run python scripts/audit/check_template_drift.py
```

## Common friction points (and fixes)

| Symptom | Cause | Fix |
|---|---|---|
| Corpus is tiny / empty | `relevance_keywords` too narrow, or `query` too restrictive | Broaden keywords/query; inspect `output/data/corpus.jsonl`; remember the filter is case-insensitive substring |
| `Semantic Scholar: 0 papers` | The count alone cannot distinguish an empty search from an interrupted request | Inspect the engine outcome, HTTP status, retries and rate-limit hits in `output/data/retrieval_report.json`. HTTP 429 indicates throttling. Older reports may lack this evidence. |
| Unresolved or pending measurement | Missing, changed or inconsistent inputs | Check the manifest and the extractor against the intended evidence |
| Withheld or pending score | The identifier alone cannot verify a claim | Review the definitions, assertion sources and historical extraction independently |
| `mmdc could not find Chrome` at PDF stage | Mermaid blocks need `chrome-headless-shell` | `npx --yes puppeteer browsers install chrome-headless-shell` |
| Stale `*.egg-info/` after rename | editable install under old name | `rm -rf src/*.egg-info/` (already git-ignored) |

## Sibling exemplars

If your work isn't a literature review, fork a closer sibling instead:
`template_code_project` (code-centric, algorithm + analysis),
`template_prose_project` (prose review, no algorithm),
or `template_textbook` (book-length manuscript).

## See also

- [`quickstart.md`](quickstart.md) — 5-minute run of the bundled modafinil instance
- [`architecture.md`](architecture.md) — module boundaries and data flow
- [`syntax_guide.md`](syntax_guide.md) — the `{{TOKEN}}` system in depth
- [`output_inventory.md`](output_inventory.md) — producer/consumer graph of every artifact
- [`testing_philosophy.md`](testing_philosophy.md) — the zero-mock standard
- [`troubleshooting.md`](troubleshooting.md) — symptom-driven fixes
