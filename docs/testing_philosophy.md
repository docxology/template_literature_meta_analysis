# Testing Philosophy

Use real code and data, local HTTP servers and temporary files. The
[local coverage command](verification.md) fails on zero collection or
coverage below 90% for `src/`. See [test patterns](../tests/PATTERNS.md)
for examples.

## Why no mocks

Check computed values against independently derived expectations for each
fixture. The checks support claims about those cases. Scientific conclusions
require separate assessment of the data and methods.

## What each layer tests

| Layer | Representative test classes |
| --- | --- |
| Record model & de-duplication | `TestPaperCanonicalId`, `TestPaperSerialization`, `TestCorpusAdd`, `TestCorpusMerge`, `TestCorpusPersistence` |
| Retrieval engines (real HTTP via `pytest-httpserver`) | `TestSearchArxiv`, `TestParseArxivResponse`, `TestSearchOpenalex`, `TestSearchSemanticScholar`, `TestParsePubMedArticle` |
| Multi-engine dispatch & filtering | `TestLiteratureSearchScript`, `TestClassifyCorpus`, `TestClassifyPaper` |
| Descriptive stats & meta-report | `TestDescriptiveStats`, `TestCitationDistribution`, `TestAuthorProductivity`, `TestBuildMetaReport`, `TestSaveMetaReport` |
| Language & entities | `TestExtractEntities`, `TestExtractKeyphrases`, `TestCorpusEntities`, `TestTokenize`, `TestRemoveStopwords` |
| Embeddings & topics | `TestBuildTfidfMatrix`, `TestFitNMFTopics`, `TestGetDocumentTopics` |
| Bibliometrics | `TestBuildCitationGraph`, `TestComputeNetworkMetrics`, `TestComputeTemporalMetrics`, `TestEstimateGrowthRate` |
| Knowledge graph (optional, LLM-gated) | `TestStandardHypotheses`, `TestScoreHypothesis`, `TestCreateNanopub`, `TestNanopubRDF` |
| Figures (headless matplotlib) | `TestCitationPlots`, `TestTemporalPlots`, `TestFieldOverview`, `TestHypothesisCharts` |
| Manuscript variables | `TestComputeVariables`, `TestInjectVariables`, `TestLatexNumber` |

## Determinism

Tests compare synthetic corpora built with the same seed. Fixed seeds also
help reproduce numerical analyses. Verify a full set of published artifacts
by regenerating and comparing them in the recorded environment.

## Error paths

The retrieval runner distinguishes successful empty searches, unattempted
sources, failures and partial results. Tests use local HTTP responses for
transport failures, malformed payloads, short pages and retries. They check
both the saved corpus and the two retrieval reports. See the
[runner tests](../tests/literature/test_search_runner_httpserver.py).
