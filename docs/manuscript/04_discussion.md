# Discussion

## What the Template Is, and Is Not

The pipeline measures the *shape* of a literature — its size, growth, subfield
composition, topical structure, citation geometry, and the hypotheses a field frames. It
does not adjudicate scientific truth. The optional hypothesis scores summarize how the
retrieved corpus *talks about* each claim, weighted by citation influence; they are an
evidence-landscape instrument, not a verdict.

The {{NUM_TOPICS}} topics extracted by NMF provide a data-driven complement to the
keyword-based subfield taxonomy. Where the taxonomy assigns each paper to a single bucket,
the topics reveal overlapping thematic structure: a paper on {{SEARCH_TERM}}'s cognitive effects
in ADHD patients belongs to the "Psychiatry" subfield but also loads on the "Cognitive
Enhancement" and "ADHD Treatment" topics. This multi-resolution view is more informative
than either approach alone.

## Engine Coverage and Bias

The tracked publication includes a bounded retrieval snapshot and its per-engine
report in `output/data/retrieval_report.json`. New live runs write their own reports.
A legacy snapshot resumed without a prior report is marked
`resume_without_prior_retrieval_report`. The offline fixture workflow starts from
bundled records and has no engine outcomes.

The configured result cap bounds engine retrieval. For the input used here,
{{CITATION_RESOLUTION_PCT}}\% of references resolve to another corpus record.
For a live review, a broader query, a higher cap, or more sources may improve
coverage and increase runtime and API load.

## Honest Defaults

The corpus under `data/fixtures/` uses reserved test DOIs and generated authors.
Its analysis tables and figures demonstrate the workflow. A live review requires
its own corpus, retrieval report, and regenerated artifacts to support findings
about {{SEARCH_TERM}}.

## Limitations and Extensions

Several limitations bound the interpretation of results:

- **Coverage is bounded by the enabled engines and the query.** The max-results cap
  caps each engine's contribution. Use the retrieval report to distinguish
  returned counts, skipped engines, and rate limits in a live run.

- **Subfield classification is keyword-based** and only as good as the configured
  taxonomy. Ambiguous papers may be misclassified; a classifier based on embeddings or
  supervised learning could improve accuracy.

- **Similarity uses lexical features** (TF-IDF/SVD). Nearest-neighbour scores and
  clusters depend on shared terms in the analyzed abstracts.

- **Hypothesis scoring depends on an external language model.** Without Ollama running,
  or precomputed assertions, scores may read *pending*. This run used
  {{TOTAL_ASSERTIONS}} extracted assertions. Scoring is sensitive to prompt
  design and model choice; the default `gemma3:4b` is a lightweight model suitable for
  demonstration but may miss nuanced assertions.

- **Abstract coverage is {{ABSTRACT_COVERAGE_PCT}}\%.** Text analytics operate only on
  the subset of records with abstracts, biasing topic models and embeddings toward
  well-indexed sources.

Each limitation is a configuration or dependency choice rather than a change to the core
architecture.
