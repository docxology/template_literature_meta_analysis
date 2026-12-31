# Quick Start Guide

Run a deterministic synthetic literature corpus through the single-topic
analysis pipeline before choosing live retrieval. The default topic is
`modafinil`; the configured search adapters are a separate explicit network
path. Fixture rows, generated identifiers and bibliometric plots are not
retrieved studies or evidence of a clinical effect.

## Prerequisites

- Python 3.14 (3.14 and 3.15 are the supported minors)
- [`uv`](https://github.com/astral-sh/uv) package manager (repo invariant — see the root `AGENTS.md`)
- Git
- Cloning and dependency setup may require network access. The fixture workflow
  runs locally after preparation. Live retrieval and enrichment are separate.
- Optional local-model work requires its separately prepared, authorized provider;
  the first offline route does not acquire or call a model.

## Setup (One-Time)

For an independent checkout, follow the [standalone setup](../STANDALONE.md#validation-commands)
and [local verification commands](verification.md). The setup below starts in
the template monorepo.

```bash
# 1. Clone the template repository (if you haven't already)
git clone https://github.com/docxology/template.git
cd template

# 2. Prepare Root and this project's declared own development environment
uv sync --locked
uv sync --locked --project projects/templates/template_literature_meta_analysis --extra dev \
  --python "$PWD/.venv/bin/python"

# 3. Enter the project directory; subsequent local commands use its own interpreter
cd projects/templates/template_literature_meta_analysis
.venv/bin/python --version
```

## Run the Test Suite

For whole own-suite coverage, use the prepared project interpreter and enable
the declared 90% gate explicitly. This is not complete installed/native or
live-provider acceptance; retain any declared missing capabilities rather than
promoting skips to a pass.

```bash
.venv/bin/python -I -m pytest tests/ -v --tb=short --cov=src --cov-fail-under=90
```

Actual retained collection facts are in the monorepo's
`docs/_generated/COUNTS.md` (generated in the parent template monorepo); this guide does not assert a run result.

## The Single Control Surface

Everything is driven by [`docs/manuscript/config.yaml`](manuscript/config.yaml) →
`project_config.search`. The bundled defaults:

```yaml
project_config:
  search:
    term: "modafinil"                                    # <- change THIS to re-target
    query: '"modafinil" OR "provigil" OR "armodafinil"'
    start_year: 1990
    max_results: 1000
    engines: { arxiv: true, openalex: true, semantic_scholar: true, crossref: true, pubmed: true, sovietrxiv: true, chinarxiv: true, europepmc: true, biorxiv: true, medrxiv: true }
```

Changing the search settings does not change the generator's example text.
A new research topic needs its own inputs, terminology and review.

## Execute the offline demonstration

From the prepared project root, run

```bash
.venv/bin/python -IB scripts/generate_fixture_corpus.py --demo
```

The command prints a fresh `synthetic-litmeta-*` directory under the system
temporary directory. To select the parent, append `--parent /path/to/existing-directory`
using a directory outside the project. Each invocation creates a new child.
Leave the tracked `output/` directory and any previous demonstration intact.

## Outputs

Under the printed directory, `synthetic_demo.json` identifies the generated
input and corpus digest. `data/` holds the synthetic corpus, its metadata
assessment and the analysis products. `figures/` holds the labeled PNGs and
their registry. Look for the completion message before using the output.

This is the end of the demonstration. It makes no network or model calls.
It does not inject fixture results into the retained chapters or render a
publication. To reproduce the retained analysis, follow the
[separate input and verification procedure](rendering_pipeline.md#rebuild-the-retained-report)
in an isolated project. Do not replace any retained data with example records.

## Common Next Steps

- **Re-target the topic**: edit `docs/manuscript/config.yaml` → `project_config.search.term` (and the
  query/keyword/subfield/hypothesis blocks), then review the evidence and chapters for that topic.
- **Add a search engine**: implement a client in `src/literature/`, register it in
  `src/literature/search_runner.py`, and add a toggle under `project_config.search.engines`.
- **Tune embeddings**: `project_config.embeddings` (default offline `tfidf_svd`; set
  `method: transformer` + install the `embeddings` extra to upgrade).

## Getting Help

- **Full documentation**: [`docs/README.md`](README.md) — navigation hub
- **Architecture**: [`docs/architecture.md`](architecture.md)
- **Agent rules**: [`docs/agent_instructions.md`](agent_instructions.md)
- **Troubleshooting**: [`docs/troubleshooting.md`](troubleshooting.md)
- **FAQ**: [`docs/faq.md`](faq.md)

## Quick Command Reference

Project-local producer commands above run from the prepared project directory;
`scripts/pipeline/` commands run from the monorepo root. Use the
[shared run surface](https://github.com/docxology/template/blob/main/README.md#run-surface) for preparation and the
[standalone guide](../STANDALONE.md) for independent exports. A live retrieval,
model operation, corpus replacement or cleanup is an explicit separate action,
not a hidden quickstart step.
