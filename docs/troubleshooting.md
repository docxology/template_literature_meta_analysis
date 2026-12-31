# Troubleshooting

## Literal `{{TOKEN}}` Appears

Check the [retained procedure](rendering_pipeline.md#rebuild-the-retained-report).
If `RETAINED_PROVENANCE` is unavailable, verify the source manifest, original
input bytes and analysis scope. A synthetic example cannot supply this value.
A missing measurement also requires investigation before reporting it.
For a new variable, add the extractor and tests before updating the paper.

## Missing `corpus.jsonl`

For a demonstration, run the following command from the prepared project root.

```bash
.venv/bin/python -IB scripts/generate_fixture_corpus.py --demo
```

For the retained report, locate the authorized original inputs. A fresh search
creates a different run with its own provenance.

## Engine has no results

Check `output/data/retrieval_report.json`. A completed search can return
zero records. A `skipped` source was never attempted. Check the engine
toggles and skip flags. For `error` or `partial` outcomes, inspect `detail`,
`retries` and `rate_limit_hits`. Records collected before an interruption
can still enter the corpus. Older reports may conflate failure and zero hits.

## LLM Extraction Is Unavailable

The synthetic example and retained report both skip new extraction. A zero-paper
model run can create score keys without any assertions. Leave the original
evidence files intact and keep unverified scores out of the report.

## Figures Are Missing Or Low Resolution

Use the [retained procedure](rendering_pipeline.md#rebuild-the-retained-report)
in a fresh project. Check the stage 02 inventory, timeline totals, directed graph
and registry provider. Stage 04 refuses any previous chart or registry and
accepts `--dpi` to set export resolution. A diagnostic run with `--allow-partial`
cannot supply the retained paper.

## Coverage Gate Fails

```bash
uv run pytest projects/templates/template_literature_meta_analysis/tests/   --cov=projects/templates/template_literature_meta_analysis/src --cov-report=term-missing -v
```

Add real-data tests for uncovered branches; do not remove tests or introduce mocks.

## YAML Parse Error

```bash
uv run python -c "import yaml; yaml.safe_load(open('docs/manuscript/config.yaml'))"
```

Tabs, unclosed quotes, and JSON-style trailing commas are the usual causes.

## PDF Render Fails On Mermaid Or Chrome

Install the headless Chrome dependency used by Mermaid rendering, then rerun:

```bash
npx --yes puppeteer browsers install chrome-headless-shell
uv run python scripts/pipeline/stage_03_render.py --project templates/template_literature_meta_analysis
```

## Tests Collect Zero Files

Run the project suite directly from the repo root:

```bash
uv run pytest projects/templates/template_literature_meta_analysis/tests/   --cov=projects/templates/template_literature_meta_analysis/src --cov-fail-under=90
```

A green exit from a wrapper with zero collected tests is not evidence of project readiness.
