# AGENTS.md — `scripts/` Directory

## Purpose

Project-specific **thin orchestrator scripts** for the literature meta-analysis pipeline (modafinil literature exemplar). Each script coordinates I/O and sequencing; all computational logic resides in `../src/` modules. Script numbers identify roles; dependency order is declared separately.

## Architecture

```
scripts/
├── _bootstrap.py                 # PYTHONPATH + optional infrastructure root
├── _io.py                        # Shared JSON load/write helpers
├── 01_literature_search.py       # → literature/search_runner.py
├── 02_meta_analysis_pipeline.py  # → analysis/pipeline_runner.py
├── 03_build_knowledge_graph.py   # → knowledge_graph/kg_runner.py
├── 04_generate_figures.py        # → visualization/figure_runner.py
├── 05_inject_variables.py        # → manuscript/variables/
├── 06_fulltext_assessment.py     # → literature/fulltext_assessment.py
├── 07_literature_evaluation.py   # → literature/evaluation.py
├── 08_deep_research_dispatch.py  # → deep_research/deep_research_adapter.py
├── 09_export_bibliography.py     # → literature/bibliography.py
├── 10_reproducibility_assessment.py # → reproducibility/runner.py
├── 11_fulltext_download.py       # → literature/fulltext_download_cli.py
├── generate_fixture_corpus.py   # run an isolated demo or create a new fixture file
└── __pycache__/                  # Python bytecode cache (gitignored)
```

## Execution Order

For the synthetic example run `.venv/bin/python -IB scripts/generate_fixture_corpus.py --demo` from the prepared
project root. It creates a new directory and ends with labeled charts.
Use the [retained procedure](../docs/rendering_pipeline.md#rebuild-the-retained-report)
for 02, 04 and 05. Preserve the reviewed assessment and historical summaries.
The default `analysis.scripts` order is 02 → 04 → 05. Run any other stages in
separate projects. Stage 06 must preserve existing assessments and inventories.
The standalone fixture export carries generator metadata on each row.
Use the demo for labeled synthetic figures.

| Script | Inputs | Outputs | Dependencies |
|--------|--------|---------|--------------|
| `01` | API responses | `output/data/corpus.jsonl`, `output/data/retrieval_report.json` | Live retrieval needs network access. A populated resume preserves existing receipts and stops on a lone run manifest. |
| `02` | `corpus.jsonl` | `subfield_classification.json`, `temporal_analysis.json`, `tfidf_data.json`, `topics.json`, `citation_network.json`, `citation_graph.gml` | `01` |
| `03` | `corpus.jsonl` | `nanopublications.jsonl`, `nanopublications.trig`, `hypothesis_scores.json`, `hypothesis_trends.json`, `assertion_summary.json` | `01`, Ollama (optional) |
| `04` | Analysis products, configuration and corpus | PNGs and registry in a fresh directory | `02` |
| `06` | `corpus.jsonl` | `fulltext_assessment.json`, `output/fulltext/fulltext_inventory.json` | `01` |
| `07` | `corpus.jsonl` | `output/data/literature_evaluation.json` | `01` |
| `08` | provider config | `deep_research_replay.json` | none |
| `09` | `corpus.jsonl` | `output/data/bibliography.bib` | `01` |
| `11` | `corpus.jsonl` | `output/fulltext/`, `output/data/fulltext_extraction.json` | `01`, network (Unpaywall) |
| `10` | `corpus.jsonl`, `output/fulltext/` | `workflow_graphs.jsonl`, `reproducibility_scores.json`, `reproducibility_summary.json` | `01`, `11` (or manual fulltext), Ollama (optional) |
| `05` | Reviewed inputs, source chapters and verified chart set | `output/manuscript/` and private variable map | `02` and `04` |

## Script Details

### `01_literature_search.py`

Multi-source literature search orchestrator.

**APIs queried:** arXiv (default query list in `src/config.py` → `DEFAULT_ARXIV_QUERIES`), Semantic Scholar, OpenAlex, Crossref, PubMed, SovietRxiv, ChinaRxiv, Europe PMC, bioRxiv, and medRxiv (10 engines total). Override via `project_config.search.arxiv_queries` in `manuscript/config.yaml`.

**Key flags:**
- `--resume` / `--no-resume` — resume by default. A populated corpus with clearing disabled skips retrieval. Keep an existing report with or without its manifest. If only the manifest survives, restore its matching report before retrying. Writing a pair with empty observations requires both receipts and their `.tmp` siblings to be absent. Before clearing, dispatching or saving, both `.tmp` names must be absent; an occupied scratch name leaves the corpus and receipts unchanged.
- `--clear-corpus` — delete existing corpus and start fresh
- `--skip-arxiv` / `--skip-s2` / `--skip-openalex` / `--skip-crossref` / `--skip-pubmed` / `--skip-sovietrxiv` / `--skip-chinarxiv` / `--skip-europepmc` / `--skip-biorxiv` / `--skip-medrxiv` — skip individual sources
- `--max-results N` — cap per-source results (default: 1000)
- `--start-year YYYY` — exclude papers before this year
- `--config PATH` — load search settings from YAML

**Relevance filter:** Requires at least one core keyword in title/abstract. Configurable via `search.relevance_keywords` in YAML config.

**Imports from `src/`:** `literature.search_runner.run_literature_search`, which in turn wires
`literature.corpus.Corpus`, `literature.models.Paper`, `literature.query_router.QueryRouter`,
`literature.engine_dispatch.dispatch_ordered`, and all ten engine adapters
(`arxiv_client`, `semantic_scholar`, `openalex_client`, `crossref_client`, `pubmed_client`,
`sovietrxiv_client`, `europepmc_client`, `biorxiv_client`).

### `02_meta_analysis_pipeline.py`

Runs all quantitative analyses: subfield classification, temporal metrics, TF-IDF/NMF topic modeling, and citation network construction with reference normalization.

**Key flags:**
- `--corpus PATH` — path to corpus JSONL
- `--n-topics N` — NMF topic count (default: 5)
- `--max-features N` — TF-IDF vocabulary size (default: 500)
- `--min-year YYYY` — pre-filter (default: 2000)
- `--seed N` — fixed NMF seed (42)

**Stages:**
1. Subfield classification (keyword-based, config-driven)
2. Per-subfield temporal breakdown
3. Global temporal metrics (CAGR, doubling time, peak year)
4. TF-IDF matrix construction
5. NMF topic decomposition
6. Citation network (reference normalization → graph → metrics → communities)

**Imports from `src/`:** `analysis.text_processing`, `analysis.citation_network`, `analysis.temporal_analysis`, `analysis.subfield_classifier`, `analysis.topic_modeling`.

### `03_build_knowledge_graph.py`

LLM-based assertion extraction and hypothesis scoring via Ollama.

**Incremental by default:** Assertions are appended to `nanopublications.jsonl` at checkpoint intervals. On restart, already-processed papers are skipped automatically.

**Key flags:**
- `--llm-model MODEL` — Ollama model name (default: `gemma3:4b`)
- `--llm-url URL` — Ollama API base URL (default: `http://localhost:11434`)
- `--checkpoint-interval N` — flush every N papers (default: 50)
- `--clear-assertions` — discard previous extraction results
- `--max-papers N` — limit LLM processing (default: no limit)
- `--config PATH` — load KG settings from YAML

**Outputs:** Nanopublications (JSONL + RDF/TriG), hypothesis scores, temporal trends, assertion summary.

**Imports from `src/`:** `knowledge_graph.schema`, `knowledge_graph.nanopublication`, `knowledge_graph.extraction`, `knowledge_graph.llm_extraction`, `knowledge_graph.hypothesis`.

### `04_generate_figures.py`

Use the [report chart inventory](../src/visualization/README.md) for names,
data dependencies and exclusions. The CLI uses `--input-dir` for stage 02
products, `--output-dir` for a fresh destination and `--dpi` for the export.
A synthetic `--allow-partial` export may omit companions. The marker, corpus,
configuration and every present companion must still match the stage 02 summary.
Drift stops export. Other diagnostic charts carry the unverified warning.
The report needs the complete set and the declared registry provider.

### `05_inject_variables.py`

Template variable injection: replaces `{{VAR}}` placeholders in manuscript markdown with computed values from pipeline output.

**Key flags:**
- `--project NAME` — project name (default: `template_literature_meta_analysis`)
- `--dry-run` — check the inputs, destinations and substitutions without writing
- `--check-render-inputs` — verify current substitutions, the private replay map, manifest hashes and SDK chapters and auxiliaries immediately before rendering. This separate read-only mode requires a completed hydration.

**Process:**
1. Check both the resolved source and output paths, including the replay map.
2. Verify the retained manifest, recorded retrieval and complete figures for the bundled chapters.
3. Reject unowned SDK render inputs and differing replay maps before writing. Preserve enabled renderer bookends.
4. Prepare all chapters and variables. Dry runs stop here.
5. Write the hydrated files and manifest. Create the private map or reuse an identical map with mode `0600`. Verify the resulting SDK paper inputs and recheck the retained files.

**Imports from `src/`:** `manuscript.variables.compute_variables`, `manuscript.variables.inject_variables`.

### `06_fulltext_assessment.py`

Reports full-text and open-access availability across a separately prepared corpus.
Use a fresh data destination and a fresh inventory path. The default retained
profile reads the original assessment and never invokes this script.

**Key flags:**
- `--corpus PATH` — corpus JSONL path

**Reports:** Abstract coverage, OA status, PDF URL availability, PDF domain breakdown, identifier coverage (DOI, arXiv, S2, OpenAlex), full-text format assessment (LaTeX source vs publisher PDF vs none).

**Imports from `src/`:** `literature.corpus.Corpus`.

### `07_literature_evaluation.py`

Corpus-quality and routing coverage summary for the literature workflow.

**Key flags:**
- `--corpus PATH` — corpus JSONL path
- `--query TEXT` — optional query string for routing diagnostics
- `--output-dir PATH` — output directory for `literature_evaluation.json`
- `--fixture-honesty` — audit `manuscript/*.md` for undisclosed empirical claims on the
  synthetic fixture corpus via `literature.fixture_honesty.validate_fixture_honesty`;
  exits non-zero and logs each finding's `message`/`line_number` on violation

**Reports:** total paper count, DOI coverage, preprint coverage, metadata completeness, duplicate-title groups, source distribution, query routing choice, and optional claim-verification summary.

**Imports from `src/`:** `literature.corpus.Corpus`, `literature.evaluation.evaluate_corpus`, `literature.fixture_honesty.validate_fixture_honesty`.

### `08_deep_research_dispatch.py`

Thin wrapper around `infrastructure.search.deep_research` demonstrating the deep-research
adapter without any network call or API key. By default it replays a recorded report
fixture (deterministic, offline, CI-safe); it also exposes the real provider-neutral
request a live `submit` would dispatch.

**Key flags:**
- `--query TEXT` — query used to build the (real) provider-neutral deep-research request
- `--fixture PATH` — optional explicit recorded-report JSON to replay (defaults to the
  bundled fixture)
- `--output-dir PATH` — output directory for dispatch artifacts

**Imports from `src/`:** `deep_research.deep_research_adapter.build_offline_request`, `deep_research.deep_research_adapter.list_provider_profile`, `deep_research.deep_research_adapter.replay_recorded_report`.

### `09_export_bibliography.py`

Thin wrapper around `literature/bibliography.py`. Exports the literature corpus to a single
unified BibTeX file, deduplicating entries and normalizing citation keys across all ten
engine sources.

**Key flags:**
- `--corpus PATH` — corpus JSONL path (default: `output/data/corpus.jsonl`)
- `--output-dir PATH` — directory for the exported `.bib` file
- `--log-level {DEBUG,INFO,WARNING,ERROR}`

**Imports from `src/`:** `literature.corpus.Corpus`, `literature.bibliography.corpus_to_bibtex`.

### `11_fulltext_download.py`

Opt-in network producer for open-access PDFs and extracted text. It resolves
`project_config.fulltext.download_dir` relative to the project root unless
`--output-dir` explicitly overrides it, so script `10` consumes the same directory.

**Key flags:**
- `--corpus PATH` — corpus JSONL path
- `--output-dir PATH` — explicit full-text directory override
- `--config PATH` — configuration containing `project_config.fulltext`
- `--max-papers N` — cap download attempts

**Imports from `src/`:** `literature.fulltext_download_cli.main`, which owns
configuration resolution, download accounting, and extraction-report persistence.

### `10_reproducibility_assessment.py`

Opt-in LLM consumer for the text produced by script `11`. It extracts workflow
graphs, computes content/structural reproducibility scores, and verifies source
quotes against extracted full text.

**Key flags:**
- `--corpus PATH` — corpus JSONL path
- `--fulltext-dir PATH` — explicit full-text directory override
- `--config PATH` — sampling, full-text, LLM, and scoring configuration
- `--max-papers N` — cap papers after deterministic sampling

**Imports from `src/`:** `reproducibility.runner.run_reproducibility_pipeline`.

## Thin Orchestrator Pattern

**CRITICAL:** These scripts must NOT contain computational logic. They:
- Parse CLI arguments
- Load/save JSON and JSONL files
- Import and call `src/` functions
- Log timing and summary statistics

Violations of this pattern break the architecture and test coverage guarantees.

## Configuration

All scripts support `--log-level {DEBUG,INFO,WARNING,ERROR}` for verbosity control.

Scripts `01`, `02`, `03`, `10`, and `11` accept `--config PATH` (default `manuscript/config.yaml`), which **supplies settings** — search queries, relevance keywords, checkpoint intervals, custom hypothesis definitions, sampling, full-text paths, and scoring settings. Project *discovery* itself is by filesystem convention (a `src/` of Python modules plus `tests/`); `config.yaml` carries metadata and render/search settings, not the discovery predicate.

## Output Directory Structure

```
output/
├── data/
│   ├── corpus.jsonl                  # 01
│   ├── retrieval_report.json         # 01, timestamp-free per-engine outcomes
│   ├── subfield_classification.json  # 02
│   ├── subfield_timeline.json        # 02
│   ├── temporal_analysis.json        # 02
│   ├── tfidf_data.json               # 02
│   ├── topics.json                   # 02
│   ├── citation_network.json         # 02
│   ├── citation_graph.gml            # 02
│   ├── nanopublications.jsonl        # 03
│   ├── nanopublications.trig         # 03
│   ├── hypothesis_scores.json        # 03
│   ├── hypothesis_trends.json        # 03
│   ├── assertion_summary.json        # 03
│   ├── fulltext_assessment.json      # 06
│   ├── literature_evaluation.json    # 07
│   ├── deep_research_replay.json     # 08
│   ├── bibliography.bib              # 09
│   ├── workflow_graphs.jsonl          # 10
│   ├── reproducibility_scores.json    # 10
│   ├── reproducibility_summary.json   # 10
│   └── fulltext_extraction.json       # 11
├── fulltext/                         # 06 inventory + 11 downloads; configurable
│   ├── *.pdf
│   ├── *.txt
│   ├── fulltext_inventory.json       # declared license/provider fields + local PDF SHA-256
│   └── figures/
├── figures/                          # 04
│   ├── *.png (count computed dynamically from available inputs — see caption registry)
│   └── figure_registry.json
└── manuscript/                       # 05
    └── *.md (rendered with variables)
```
