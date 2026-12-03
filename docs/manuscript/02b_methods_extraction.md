# Full Text, Language, and Embeddings

Beyond bibliographic metadata, the pipeline mines the textual content of each record.
This stage bridges the gap between a bibliographic inventory and a semantic
understanding of the literature.

## Full-Text Availability

An open-access resolver maps each record to a downloadable PDF where one exists (a known
`pdf_url`, or an Unpaywall lookup by DOI), and an opt-in, network-gated downloader fetches
it to a deterministic path. Full-text availability is summarized without requiring any
download, so the offline default still reports coverage. For this run:

- **Abstract coverage**: {{ABSTRACT_COVERAGE_PCT}}\% of records ({{ABSTRACT_COUNT}} of
  {{CORPUS_SIZE}}) carry an abstract; {{NO_ABSTRACT_COUNT}} records lack one.
- **Open-access status**: {{OA_PCT}}\% of records are open access ({{OA_COUNT}} records);
  the remainder are closed or unknown.
- **PDF availability**: {{PDF_AVAIL_PCT}}\% of records ({{PDF_AVAIL_COUNT}}) have a direct
  PDF link; {{PUBLISHER_PDF_COUNT}} have a publisher PDF, and {{NO_FULLTEXT_COUNT}} have
  no full-text source available.

The identifier coverage for this corpus is: {{DOI_COUNT}} DOIs, {{OPENALEX_ID_COUNT}}
OpenAlex IDs, and {{ARXIV_ID_COUNT}} arXiv IDs. DOI coverage dominates, enabling robust
cross-engine de-duplication.

## Language and Entity Extraction

The quantitative text analysis uses abstracts from the filtered records. Offline
extractors identify keyphrases and named entities, and the term TF-IDF matrix has
{{NUM_VOCAB_FEATURES}} columns. Vocabulary entries include {{TOP_VOCAB_TERMS}}.
The matrix feeds NMF topic modeling, a two-component PCA of abstracts
((Figure pca embeddings)), and Ward clustering of subfield centroids
((Figure dendrogram)).

## Embeddings

For document similarity, the pipeline separately represents the same abstracts
using TF-IDF followed by truncated SVD, also called latent semantic analysis
[@deerwester1990indexing]. This step requests 50 components and uses fewer when the
input matrix is too small. It normalizes the resulting vectors for cosine
similarity and uses them for K-means clustering. The analysis script's
`--max-features` flag caps the TF-IDF vocabulary in both paths.
