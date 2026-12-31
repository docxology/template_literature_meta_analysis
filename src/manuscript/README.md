# Manuscript Template Engine

Variable computation and injection for the literature meta-analysis manuscript.
The variable extractors read pipeline outputs and configuration. Stage 05
substitutes their values into the resolved Markdown templates and writes
the results under `output/manuscript/`.

## Module

### `variables/`
Package entry point: `compute_variables(output_dir: Path) -> dict[str, str]` (in `variables/compute.py`,
re-exported from `variables/__init__.py`). Submodules: `context.py`, `formatters.py`, `inject.py`,
`io.py`, `registry.py`, and per-source `extractors/`.

## Reporting inputs

| Source | Variables and scope |
| --- | --- |
| `retained_inputs.json` | `RETAINED_PROVENANCE` requires the reviewed input digests, matching analysis scope and recorded retrieval. |
| `corpus.jsonl` and `retrieval_report.json` | `CORPUS_SIZE` counts retained rows. `RETRIEVAL_SUMMARY` reports recorded attempts and positive returns before filtering. |
| `fulltext_assessment.json` | `ABSTRACT_COUNT`, `ABSTRACT_COVERAGE_PCT`, `OA_UNKNOWN_COUNT` and `DOI_URL_SUMMARY` describe retained metadata. Missing domains in a capped list have unknown counts. |
| `descriptive_stats.json` | `ANALYZED_CORPUS_SIZE`, `ANALYSIS_MIN_YEAR`, `TEXT_FEATURE_LIMIT`, `PMID_KEYS` and `TITLE_KEYS` describe stage 02. |
| `descriptive_stats.json` and `tfidf_data.json` | `ANALYZED_ABSTRACT_COUNT` and `ANALYZED_ABSTRACT_PCT` use nonempty fields among analyzed records, checked against matrix and label counts. `NO_ABSTRACT_MARKERS` counts the literal placeholder, `UNCLASSIFIED_ABSTRACTS` counts unmatched labels, and `H4_TOKEN_COUNT` and `H4_FIELD_COUNT` describe the saved token rows. |
| `temporal_analysis.json` | `TEMPORAL_TOTAL_PAPERS` counts dated records. `YEAR_BINS` counts annual bins. `YEAR_SPAN` counts elapsed years. |
| `subfield_classification.json` | `SUBFIELD_TABLE` includes unmatched records. `TOP_SUBFIELD` ranks only named groups by count. `OTHER_SLICE_DETAIL` lists positive groups below two percent of the total. |
| `citation_network.json` | `REFERENCE_COVERAGE` and `CITATION_RESOLUTION_PCT` use matched reference entries before edge collapse. `SINGLETON_COMMUNITIES` counts one-node groups. `IN_DEGREE_SUMMARY` includes zero degrees. `METADATA_ZERO_CITATIONS` comes separately from the descriptive histogram. |
| `hypothesis_scores.json` and configuration | `HYPOTHESIS_TABLE` reports a status by declared ID. Numeric score and direction aliases for individual hypotheses are withheld. |
| `assertion_summary.json` | `TOTAL_ASSERTIONS` counts retained rows, which can repeat a paper. |
| `reproducibility_scores.json` | `WORKFLOW_COVERAGE` separates empty graphs, zero quote verification rates and missing rates. |

The assessment must give a positive integer denominator matching the corpus.
Each coverage measure requires its recorded counts and a consistent percentage.
Absent, malformed or inconsistent measurements stay pending. The retained
report rejects missing scalars, tables without data rows and unavailable cells.
The hypothesis table uses pending and withheld as intentional status labels.
Graph rankings need a computed status and finite entries. Undefined clustering
or assortativity remains unavailable, while measured zero is valid.

Both manuscript layouts reject unowned numbered chapters before writing and
preserve enabled renderer bookends. Stage 05 checks the SDK discovery list
before and after hydration. Use `--check-render-inputs` on the existing tree
immediately before rendering. Only the hydrated source chapters and enabled
bookends may appear in the paper. Extra Markdown or TeX discovered by the
SDK stops the check without removing those files.
Stage 05 reuses a private replay map only
when its bytes match exactly and its mode is `0600`. For changed variables
start in a fresh project. Keep that map, historical aggregates and workflow
rankings outside distribution.

## Usage

Follow the [retained workflow](../../docs/rendering_pipeline.md#rebuild-the-retained-report)
to run the stage 05 checks. Direct substitution alone does not validate the
chart registry. The synthetic demonstration ends before this stage.

## Shared Logger

`variables/_logging.py` exposes a single module-level `logger = logging.getLogger(__name__)`
that every submodule imports (`from template_literature_meta_analysis.manuscript.variables._logging import logger`), so log
output is consistently namespaced across the package.

See [AGENTS.md](AGENTS.md) for agent-specific constraints.
