# Discussion

## What the data describe

The analysis describes a bounded set of records. The keyword classifier
assigns at most one named domain to each record. NMF can associate a single
abstract field with several topics. The methods use different text inputs
and answer different questions.

## Engine Coverage and Bias

The engine counts in the retrieval section describe a bounded search when
a matching report is available. Repeated arXiv queries count as a single
engine. A resumed corpus without a report has unknown engine history.

Limits on results, indexing delays
and overlapping coverage prevent an estimate of recall from these counts.
Missing reference lists and unmatched identifiers further limit what the
citation graph can show.

The synthetic records under `data/fixtures/` demonstrate the software.
They cannot establish findings about {{SEARCH_TERM}}.

## Limitations

- A legacy zero return can represent an empty result, truncation or a
  failure. It cannot establish whether a provider was available.
- Keywords and priority order determine the distribution, including the
  size of the unclassified group. The assigned labels have not been
  validated against independent subject judgments.
- Among analyzed records, {{ANALYZED_ABSTRACT_PCT}}\% have nonempty
  abstract fields. Missing text can change which sources and keyword
  groups appear in the text analysis. Placeholders and markup can affect
  the vocabulary, keyphrases and similarity rankings. Screening these
  fields would require a separate analysis.
- The directed similarity sample depends on the query order. The topic
  model and embeddings depend on vocabulary selection and preprocessing.
  Neither provides an independent test of the keyword labels.
- The historical model outputs lack sufficient provenance for attributing
  scores to the current hypotheses. Workflow and quotation diagnostics do
  not establish study quality or the reproducibility of individual papers.
