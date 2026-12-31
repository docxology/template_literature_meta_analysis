# FAQ

## Is the default modafinil corpus empirical evidence?

The [fixture workflow](quickstart.md#execute-the-offline-demonstration) generates
synthetic records and labeled demonstration charts. The historical paper uses
[separate retained inputs](rendering_pipeline.md#rebuild-the-retained-report).
Neither a demonstration nor the mere presence of a file establishes a scientific finding.

## Where do I change the topic?

Edit `docs/manuscript/config.yaml`: `project_config.search.term`, query strings, relevance keywords, subfield keywords, and hypothesis definitions.

## Why are mocks forbidden?

The important behavior is data transformation: parsing records, de-duplicating papers, computing metrics, producing figures, and hydrating manuscript variables. Real fixtures and local HTTP servers test that behavior directly.

## How do I add a retrieval source?

Add a client under `src/literature/`, make its base URL injectable, test it with `pytest-httpserver`, then wire it through `src/literature/search_runner.py` and config toggles.

## How do I add a manuscript variable?

Add the value in `src/manuscript/variables/compute.py` (or the relevant extractor under `src/manuscript/variables/extractors/`), add or update a test in `tests/test_variables.py`, then reference `{{TOKEN}}` in manuscript source and rerun `scripts/05_inject_variables.py`.

## Which generated files can be committed?

Only the canonical public exemplar's latest publication-evidence snapshot is tracked under `output/` (within the public file-size ceiling; see [`output_conventions.md`](output_conventions.md)). Otherwise commit source, config, fixtures, tests, and docs: generated output is disposable and must be regenerated, never hand-edited. Historical tracked output does not prove publication of the intended new version.
