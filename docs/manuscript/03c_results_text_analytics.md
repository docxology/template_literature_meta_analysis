# Language, Topics and Embeddings

## RQ3 — Term patterns in abstract fields

The {{ANALYZED_ABSTRACT_COUNT}} nonempty abstract fields in the analyzed
subset supply the rows of a {{NUM_VOCAB_FEATURES}}-feature TF-IDF matrix.
NMF yields {{NUM_TOPICS}} topics. [@tbl:topic_terms] shows terms with high weights
within each component. Headings and reporting conventions can influence
the weights alongside subject matter.

The tokenizer can retain `h4` from HTML heading tags. The saved tokens
contain {{H4_TOKEN_COUNT}} occurrences of `h4` in {{H4_FIELD_COUNT}} abstract
fields. Markup can affect the topic weights, principal components, heatmaps
and cloud. These terms cannot be interpreted as evidence of a research topic.

{{TOPIC_TABLE}}

: Leading terms by NMF component. {#tbl:topic_terms}

<!-- FIGURE: topic_term_bars.png -->
![Each panel shows up to ten terms for one of {{NUM_TOPICS}} NMF components. Bar length represents the term weight on a shared horizontal scale. A heading tag can contribute a term.](../figures/topic_term_bars.png "Topic-Term Weights"){#fig:topic_term_bars}

## Abstract projections, term weights and co-occurrence

The PCA plot projects the TF-IDF rows used for topic modeling. The tree
and heatmap summarize these same rows by observed keyword assignment.
Of these fields, {{UNCLASSIFIED_ABSTRACTS}} have the Unclassified label.
These plots do not use the separate SVD embeddings. The cloud uses
the saved topic lists. Co-occurrence uses the token rows for the same
abstract fields, without restricting them to the selected feature set.

<!-- FIGURE: pca_embeddings.png -->
![Points project the topic model’s abstract TF-IDF inputs onto the first two principal components. Colours show keyword assignments, including Unclassified. Labels outside the scatter point to selected scaled term loadings.](../figures/pca_embeddings.png "PCA of Abstract TF-IDF Rows"){#fig:pca_embeddings}

<!-- FIGURE: dendrogram.png -->
![Ward clustering of mean abstract TF-IDF vectors for the observed keyword groups, including Unclassified. Branch heights show Ward distances.](../figures/dendrogram.png "Keyword Group Dendrogram"){#fig:dendrogram}

<!-- FIGURE: term_heatmap.png -->
![Rows show keyword groups represented among the analyzed abstracts, including Unclassified. Columns show up to twenty terms selected by variance across group means. Colour encodes mean TF-IDF weight.](../figures/term_heatmap.png "Term Heatmap"){#fig:term_heatmap}

<!-- FIGURE: word_cloud.png -->
![Blue terms on white reflect each displayed term’s largest saved weight across NMF topics. Position does not encode an additional measure.](../figures/word_cloud.png "Term Cloud"){#fig:word_cloud}

<!-- FIGURE: cooccurrence_matrix.png -->
![Up to thirty terms are selected by the number of abstract fields containing them. Column numbers match the row key. Cells count fields containing both terms, divided by the largest pair count when positive. The diagonal is zero.](../figures/cooccurrence_matrix.png "Term Co-occurrence"){#fig:cooccurrence_matrix}

## Candidate strings and keyphrases

Regular expressions identify capitalized phrases and acronyms. Repeated
mentions in one field each count, and headings can match. The saved list
contains {{NUM_ENTITIES}} candidate strings, capped at 30. This is a display
limit, so the list cannot establish how many distinct entities occur.

{{TOP_ENTITIES_TABLE}}

: Up to 15 candidate strings by mention count. {#tbl:candidate_mentions}

<!-- FIGURE: entity_bar_chart.png -->
![Bars count mentions of up to twenty candidate strings from analyzed abstracts. Repetitions count separately and headings such as RESULTS can appear among the candidates.](../figures/entity_bar_chart.png "Candidate Mentions"){#fig:entity_bar_chart}

For each abstract field the extractor counts eligible one-, two- and
three-word sequences and divides each count by the number of eligible
sequence occurrences in that field. It retains ten phrases per field at
most, takes the maximum observed fraction for each phrase and saves up
to 50. The count of selected fields equal to `[No abstract available]` is
{{NO_ABSTRACT_MARKERS}}. When present, that placeholder gives `abstract`,
`available` and `abstract available` a score of $1/3$ each. These three
phrases can therefore share a high rank on the strength of one field.
We show this ranking to diagnose text quality.

{{TOP_KEYPHRASES_TABLE}}

: Up to 15 phrases by maximum within-field relative frequency. {#tbl:keyphrases}

## Embedding Similarity and Clustering

K-means assigns the separate TF-IDF/SVD embeddings to
{{NUM_EMBEDDING_CLUSTERS}} clusters. The similarity routine queries only
the first 200 abstract fields, or all fields if fewer, and takes up to
three other records per query by cosine similarity. It sorts the resulting
directed matches and saves up to 20. A reciprocal match can appear twice.
The ranking depends on record order and does not cover every unordered pair.

{{TOP_SIMILAR_PAIRS_TABLE}}

: Up to ten directed matches from the bounded query sample. {#tbl:directed_matches}

<!-- FIGURE: similarity_heatmap.png -->
![Bars rank up to 15 directed cosine matches from at most 200 queries. The arrows point from query to neighbor. The numbered key gives full record IDs. The two directions of a pair can both appear.](../figures/similarity_heatmap.png "Directed Abstract Matches"){#fig:similarity_heatmap}
