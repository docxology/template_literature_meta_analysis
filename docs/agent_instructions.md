# AI Agent Instructions - Literature Meta-Analysis Exemplar

Read this before modifying `template_literature_meta_analysis`.

## Rule 1: Config Owns Domain Policy

`docs/manuscript/config.yaml` is the control surface for the review topic, query strings, enabled engines, relevance keywords, subfield taxonomy, and hypotheses. For a new topic, review the configuration, inputs and domain wording together.

## Rule 2: Scripts Stay Thin

Scripts under `scripts/` orchestrate stage inputs, outputs, logging, and CLI flags. Retrieval, de-duplication, bibliometrics, embeddings, hypothesis scoring, figure generation, and token computation live under `src/`.

## Rule 3: No Mocks

Tests use real objects, real temporary files, and local HTTP servers through `pytest-httpserver`. Do not add `unittest.mock`, `MagicMock`, `mocker.patch`, or call-count assertions.

## Rule 4: Synthetic Fixture Honesty

The committed `data/fixtures/modafinil_corpus.jsonl` is a synthetic offline fixture. It demonstrates the pipeline; it is not evidence about modafinil. Real claims require a live retrieval run and regenerated artifacts.

## Rule 5. Preserve historical output

Use the [synthetic demonstration](quickstart.md#execute-the-offline-demonstration)
to test the software. Follow the [retained procedure](rendering_pipeline.md#rebuild-the-retained-report)
in a separate prepared project for manuscript work. Never hand-edit generated output.
Keep the complete variable map private.

## Rule 6: Use Generated Facts

Live counts and coverage snapshots belong in `../../../../docs/_generated/COUNTS.md`. Public exemplar membership belongs in `../../../../docs/_generated/active_projects.md` and `../../../../docs/_generated/exemplar_roster.md`.

## Rule 7: Verify The Touched Surface

```bash
uv run pytest projects/templates/template_literature_meta_analysis/tests/   --cov=projects/templates/template_literature_meta_analysis/src --cov-fail-under=90 -q
```

For a demonstration, use the single project-local command in the quickstart.

For docs/manifest changes, also run:

```bash
uv run python scripts/audit/check_template_drift.py --strict --project templates/template_literature_meta_analysis
uv run python scripts/docgen/exemplar_roster.py --check
```
