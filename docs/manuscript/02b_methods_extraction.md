# Recorded Metadata and Text Inputs

## Retrieved records

In the retained assessment of {{CORPUS_SIZE}} records, {{ABSTRACT_COUNT}}
({{ABSTRACT_COVERAGE_PCT}}\%) have an abstract field with content and
{{NO_ABSTRACT_COUNT}} lack one. The open-access flag is true for {{OA_COUNT}}
records and unknown for {{OA_UNKNOWN_COUNT}}. The `pdf_url` field is populated
on {{PDF_AVAIL_COUNT}} records. {{DOI_URL_SUMMARY}}
A resolver link can lead to a landing page. These fields do not establish
whether a file was accessible, downloadable or licensed for reuse.

## Abstracts used for text analysis

Among {{ANALYZED_CORPUS_SIZE}} analyzed records, {{ANALYZED_ABSTRACT_COUNT}}
({{ANALYZED_ABSTRACT_PCT}}\%) have nonempty abstract fields. Each such field
supplies one text row. Titles also enter the separate keyword classifier.
Neither titles nor downloaded full texts enter the topic or embedding matrices.
A nonempty field can contain a placeholder or markup.

## Two representations

The topic matrix uses the project's tokenizer and stopword list. It supplies
{{NUM_VOCAB_FEATURES}} selected features for topic modeling. The embedding
step separately fits scikit-learn's TF-IDF vectorizer with English stopwords
[@pedregosa2011scikit], then applies truncated SVD with up to 50 components
[@deerwester1990indexing]. Stage 02 passes the same command-line feature
limit ({{TEXT_FEATURE_LIMIT}}) to both routines. The separate
`project_config.embeddings.max_features` setting does not determine this
limit. A common limit does not imply identical vocabularies.
