# Results: Language, Topics, and Embeddings

## RQ3: Topical and Linguistic Structure

Text analysis operates over abstracts from the filtered records. A TF-IDF
representation over a {{NUM_VOCAB_FEATURES}}-feature vocabulary feeds non-negative matrix
factorization, which extracts {{NUM_TOPICS}} latent topics cross-cutting the subfield
taxonomy. Vocabulary entries include {{TOP_VOCAB_TERMS}}.

**Table 3. NMF topics extracted from the corpus.**

{{TOPIC_TABLE}}

The topic rows summarize the highest-weighted terms in the current corpus.
Use the terms and their weights to interpret each topic. The topic identifiers
refer to components in this run and can change if the input corpus changes.

<!-- FIGURE: topic_term_bars.png -->
![Topic-term bar charts for {{SEARCH_TERM_TITLE}}. Each panel shows the top weighted terms for one of {{NUM_TOPICS}} NMF topics, with bar length proportional to the topic-term weight in the $\mathbf{H}$ matrix.](../../output/figures/topic_term_bars.png "Topic-Term Weights"){#fig:topic_term_bars}

## Principal Component Analysis

The PCA figure projects the abstract-based TF-IDF term matrix onto its first two
principal components. The arrows show selected term loadings and the colors
identify subfield assignments.

<!-- FIGURE: pca_embeddings.png -->
![PCA of abstract TF-IDF features for {{SEARCH_TERM_TITLE}}. Each point represents an abstract on the first two principal components of the term matrix. Colors identify subfield assignments and arrows mark selected term loadings.](../../output/figures/pca_embeddings.png "PCA of Abstract TF-IDF Features"){#fig:pca_embeddings}

<!-- FIGURE: dendrogram.png -->
![Hierarchical clustering dendrogram of subfield TF-IDF centroids. Leaves are the configured subfields; the tree shows the similarity structure between subfield centroid vectors.](../../output/figures/dendrogram.png "Document Dendrogram"){#fig:dendrogram}

## Term Analysis

The TF-IDF term heatmap reveals which terms discriminate between subfields: terms with
high between-subfield variance (rather than high global mean) are selected for display.

<!-- FIGURE: term_heatmap.png -->
![Term heatmap for {{SEARCH_TERM_TITLE}}. Each cell shows the mean TF-IDF weight of a term within a subfield. Terms are selected by between-subfield variance to highlight discriminative vocabulary rather than globally frequent terms.](../../output/figures/term_heatmap.png "Term Heatmap"){#fig:term_heatmap}

## Named Entity Analysis

Named entity extraction uses the analyzed abstracts. The frequency summary
retains {{NUM_ENTITIES}} entity labels.

**Table 4. Top named entities in abstracts.**

{{TOP_ENTITIES_TABLE}}

<!-- FIGURE: entity_bar_chart.png -->
![Top named entities for {{SEARCH_TERM_TITLE}}. The horizontal bar chart shows the 20 most frequently extracted named entities from abstracts, revealing the dominant drugs, conditions, and concepts in the literature.](../../output/figures/entity_bar_chart.png "Named Entities"){#fig:entity_bar_chart}

<!-- Flush the article's queued figures before the consecutive long tables. -->

```{=latex}
\ifdefined\FloatBarrier\FloatBarrier\fi
```

**Table 5. Top keyphrases by TF-IDF score.**

{{TOP_KEYPHRASES_TABLE}}

## Embedding Similarity and Clustering

The separate TF-IDF/SVD embeddings represent the analyzed abstracts in a shared
vector space. K-means uses $k = {{NUM_EMBEDDING_CLUSTERS}}$. The top pairs are
ranked by cosine similarity in that representation.

**Table 6. Top 10 most similar document pairs.**

{{TOP_SIMILAR_PAIRS_TABLE}}

<!-- FIGURE: similarity_heatmap.png -->
![Document similarity for {{SEARCH_TERM_TITLE}}. The horizontal bar chart shows the 15 most similar document pairs ranked by cosine similarity of their TF-IDF/SVD embeddings. High-similarity pairs share topical and lexical content.](../../output/figures/similarity_heatmap.png "Similar Document Pairs"){#fig:similarity_heatmap}

<!-- FIGURE: word_cloud.png -->
![Term cloud for {{SEARCH_TERM_TITLE}}. Term sizes are proportional to their topic-term weights from the discovered topics, providing a visual summary of the dominant vocabulary.](../../output/figures/word_cloud.png "Term Cloud"){#fig:word_cloud}

<!-- FIGURE: cooccurrence_matrix.png -->
![Term co-occurrence matrix for {{SEARCH_TERM_TITLE}}. Each cell shows the normalized co-occurrence frequency of two terms within the same document, revealing which concepts tend to appear together in the literature.](../../output/figures/cooccurrence_matrix.png "Term Co-occurrence"){#fig:cooccurrence_matrix}
