# Appendix A: Tooling and Reproduction

The project modules implement the analysis. Numbered scripts connect
the modules with their inputs and outputs. Shared infrastructure supports
logging, validation and rendering.

## Synthetic fixture demonstration

From the source project root with the declared dependencies installed,
run the following command.

```bash
.venv/bin/python -IB scripts/generate_fixture_corpus.py --demo
```

The generator prints a fresh temporary directory outside the project.
It records the synthetic origin, evaluates metadata and runs the analysis
and figure producers in that directory. The figures carry synthetic labels.
The demonstration stops before manuscript injection. It performs no search,
download, assertion extraction or workflow scoring.

## Inputs to the recorded analysis

The recorded analysis used stages 02, 04 and 05. Its inputs included the
retained corpus, the matching `retrieval_report.json`, the metadata
assessment and historical model summaries. A fresh search can change both
the corpus and the adapters represented in the report. An earlier summary
cannot supply provenance for a new search.

## Re-target to Another Topic

Review the search query, relevance keywords, subfield keywords, priority
ranks and hypothesis definitions together in `docs/manuscript/config.yaml`.
Review the domain language and evidence mappings separately. Synthetic
records cannot substitute for a new topic's retrieval evidence.

## Live Retrieval

Configure engines under `project_config.search.engines` and review the
resulting report for skipped, failed and partial searches. A live search
requires separate access and can produce a different corpus.

## Deep Research (Offline Fixture Replay)

The optional `08_deep_research_dispatch.py` demonstration replays a
recorded example. A replay supplies no new search results or evidence
for the configured hypotheses.

## Test Suite

The local test command requires $\geq 90\%$ coverage on `src/` with branch
measurement enabled. Tests use real computation and local `pytest-httpserver`
responses. The following areas have tests.

- Record models and serialization (deduplication, canonical ID hierarchy)
- All 10 engine paths (arXiv, Semantic Scholar, OpenAlex, Crossref, PubMed,
  SovietRxiv, ChinaRxiv, Europe PMC, bioRxiv, medRxiv) with pytest-httpserver
  integration tests
- Search runner (multi-engine dispatch, relevance filtering, resume/clear, YAML config)
- Bibliometric analysis (subfield classification, temporal metrics, TF-IDF, NMF, citation
  network)
- Knowledge graph (schema, nanopublications, hypothesis scoring, LLM extraction)
- Visualization (headless figure generation, style config)
- Manuscript variable computation and injection
