# Manuscript Source

*A Configurable Living Meta-Analysis of a Literature (default search term: modafinil) — multi-engine retrieval, de-duplication, bibliometrics, embeddings, and optional hypothesis scoring*

Author: Daniel Ari Friedman (Active Inference Institute)
License: CC-BY-4.0

---

## Section Map

Stage 05 injects the numbered chapters in lexical order. These chapters
describe an offline analysis of retained records. The synthetic fixture
demonstrates the software and cannot reproduce this analysis.

| Chapters | Reporting inputs |
| --- | --- |
| `00`–`02a` | `RETRIEVAL_SUMMARY` describes recorded attempts. `N_ENGINES` is a configuration count. |
| `02b`–`02c` | `ABSTRACT_COUNT` describes the retained corpus. `ANALYZED_ABSTRACT_COUNT` refers to selected text rows. |
| `02d`–`03` | `TOTAL_ASSERTIONS` is a historical row count. `HYPOTHESIS_TABLE` shows status by declared ID. A matching ID cannot verify a score. |
| `03a`–`03b` | `SUBFIELD_TABLE` includes unmatched records. `OTHER_SLICE_DETAIL` names the groups combined in the donut. |
| `03c` | Topics, PCA and group means use abstract TF-IDF rows. Directed neighbors use separate SVD embeddings. |
| `03d` | `REFERENCE_COVERAGE` counts entries. `IN_DEGREE_SUMMARY` describes the full directed graph. |
| `03e` | `WORKFLOW_COVERAGE` reports missing and zero quote checks separately. |
| `04`–`99` | Discussion, conclusion, appendices, glossary and references. |

All 17 report figures are referenced once. Image paths are relative to
the hydrated chapters under `output/manuscript/`. Keep the sibling
`output/figures/` directory with them and verify asset resolution in
each delivery format. See the [chart inventory](../../src/visualization/README.md).

---

## Running Stage 5 (Variable Injection)

Follow the [retained report procedure](../rendering_pipeline.md#rebuild-the-retained-report)
in a fresh project with the reviewed files listed in [retained_inputs.json](retained_inputs.json).
The `RETAINED_PROVENANCE` token requires these digests and matching analysis and search
metadata. Stage 05 verifies chart digests and registry membership before writing.
Keep the full variable map private. The [synthetic demonstration](../quickstart.md#execute-the-offline-demonstration)
uses its own output directory and ends at figure generation.

---

## Adding New Citations

1. Add a BibTeX entry to `references.bib` with a `title`, an `author` or `editor`,
   and a `year`. Prefer a DOI when both a DOI and a URL are available.
2. Cite the key in the relevant Markdown section using `\citep{key}` or `\citet{key}`.
3. After each addition, run the citation integrity check. Verify that every cited
   key has exactly one bibliography entry and every entry is cited. Render the
   PDF and check that citations resolve.

---

## Configuration

All paper metadata, hypothesis definitions, subfield keywords, and pipeline parameters live in `config.yaml`. Editing `config.yaml` is the primary way to customize the pipeline without touching Python source code.

Key sections:
- `paper` — title, version
- `authors` — name, ORCID, affiliation
- `publication` — DOI, journal, year, license
- `hypothesis_definitions` — questions with declared IDs and scopes. Reassess provenance when definitions change.
- `subfield_keywords` — per-bucket keyword lists (controls domain classification)
- `project_config.search` — arXiv queries, max results, resume behavior
- `project_config.knowledge_graph` — checkpointing, LLM model, temperature
