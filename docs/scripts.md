# Scripts - Literature Meta-Analysis Pipeline

Project-specific stage wrappers. Each script delegates computation to `src/` and handles CLI arguments, paths, logging, and sequencing.

## Inventory

These are individual entry points for prepared projects. Use the isolated command below for a demonstration.

| Script | Purpose | Delegates to | Command |
|--------|---------|--------------|---------|
| `01_literature_search.py` | Multi-source literature retrieval | `literature.search_runner` | `uv run python scripts/01_literature_search.py` |
| `02_meta_analysis_pipeline.py` | Subfield/temporal/TF-IDF/topic/citation analysis | `analysis.pipeline_runner` | `uv run python scripts/02_meta_analysis_pipeline.py` |
| `03_build_knowledge_graph.py` | LLM assertion extraction + hypothesis scoring | `knowledge_graph.kg_runner` | `uv run python scripts/03_build_knowledge_graph.py` |
| `04_generate_figures.py` | Publication figure generation | `visualization.figure_runner` | `uv run python scripts/04_generate_figures.py` |
| `05_inject_variables.py` | Manuscript variable injection (run last) | `manuscript.variables` | `uv run python scripts/05_inject_variables.py` |
| `06_fulltext_assessment.py` | Full-text/OA availability report | `literature.fulltext_assessment` | `uv run python scripts/06_fulltext_assessment.py` |
| `07_literature_evaluation.py` | Corpus-quality and routing summary | `literature.evaluation` | `uv run python scripts/07_literature_evaluation.py` |
| `08_deep_research_dispatch.py` | Offline deep-research adapter replay | `deep_research.deep_research_adapter` | `uv run python scripts/08_deep_research_dispatch.py` |
| `09_export_bibliography.py` | Unified BibTeX export | `literature.bibliography` | `uv run python scripts/09_export_bibliography.py` |
| `10_reproducibility_assessment.py` | Reproducibility scoring (after `11`) | `reproducibility.runner` | `uv run python scripts/10_reproducibility_assessment.py` |
| `11_fulltext_download.py` | Opt-in OA PDF download/extract (before `10`) | `literature.fulltext_download_cli` | `uv run python scripts/11_fulltext_download.py` |
| `generate_fixture_corpus.py` | Isolated synthetic demonstration | `offline_demo` | `.venv/bin/python -IB scripts/generate_fixture_corpus.py --demo` |

## Stage Commands

Run the synthetic example from the prepared project root.

```bash
.venv/bin/python -IB scripts/generate_fixture_corpus.py --demo
```

`--demo` creates a private directory outside the project, assesses the generated
metadata, runs the analysis and writes labeled charts. It stops before stage 05.
Use `--parent` to select an existing external directory, or `--dpi` to change
chart resolution. The separate `--out PATH` option creates only a new JSONL
fixture. It refuses existing files and project output paths. Each generated
record carries the origin, seed, term and count. Ordinary 02 rejects these
records. Use the demo to analyze a fixture and export labeled charts.

For the bundled manuscript, follow the [retained procedure](rendering_pipeline.md#rebuild-the-retained-report)
in a separate source project. Verify all retained inputs before running 02, 04
and 05 and confirm their hashes after each step. These three stages are the
entire default allowlist. Run stage 06 separately for new inputs only. It
refuses an existing assessment or inventory. Stage 03 can emit empty score
keys at a zero cap. Preserve the original summaries.

## Pipeline Notes

- Keep the tracked snapshot and complete variable map out of the demonstration.
- Stage 02 requires a fresh analysis destination and records corpus, configuration
  and companion digests in `descriptive_stats.json`.
- Stage 04 accepts only a fresh figure directory. Use `--allow-partial` for
  diagnostics only. Missing registry support or a failed chart aborts the build.
- Stage 05 checks the complete registry for retained chapters. Redirecting 04
  alone leaves 05 looking in the original project.
- Retrieval and model-backed work require separate preparation. For optional
  full-text and reproducibility work, run 11 before 10 in its own workspace.
