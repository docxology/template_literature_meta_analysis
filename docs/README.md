# Literature Meta-Analysis Docs

Project-local rulebook for `template_literature_meta_analysis`, a retargetable literature review and bibliometrics exemplar.

## Start Here

| Need | Read |
| --- | --- |
| Modify source or scripts | `agent_instructions.md`, then `architecture.md` |
| Add or change tests | `testing_philosophy.md` |
| Change manuscript tokens or PDF output | `rendering_pipeline.md` and `syntax_guide.md` |
| Add generated artifacts | `output_inventory.md` and `output_conventions.md` |
| Fork to a new review topic | `forking_guide.md` |
| Diagnose a failure | `troubleshooting.md` |

## Verification

For a standalone checkout, [prepare the environment](../STANDALONE.md#validation-commands)
and run the [local verification commands](verification.md). The commands below
use paths in the template monorepo.

## Monorepo commands

```bash
uv sync --group scientific --group llm
uv run pytest projects/templates/template_literature_meta_analysis/tests/   --cov=projects/templates/template_literature_meta_analysis/src --cov-fail-under=90 -q
```

For an [offline demonstration](quickstart.md#execute-the-offline-demonstration)
use the prepared project interpreter. Keep the [retained report](rendering_pipeline.md#rebuild-the-retained-report)
and its source inputs separate.

Live test counts and coverage snapshots belong in `../../../../docs/_generated/COUNTS.md`; do not duplicate them here.

## Boundary Summary

- `docs/manuscript/config.yaml` owns the review topic, search engines, relevance keywords, hypotheses, and subfield taxonomy.
- `src/literature/` owns retrieval, canonical records, corpus persistence, and de-duplication.
- `src/analysis/` owns bibliometrics, TF-IDF, topics, embeddings, entities, and temporal metrics.
- `src/knowledge_graph/` owns optional LLM extraction, hypothesis scoring, and nanopublications.
- `src/visualization/` owns headless matplotlib figure generation.
- `src/manuscript/variables/` owns `{{TOKEN}}` values.
- `scripts/` are thin stage orchestrators.

Preserve the historical output snapshot. Keep demonstrations, partial runs and
the full variable map private. Regenerate approved outputs from source.
