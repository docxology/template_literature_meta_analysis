# Visualization module

The stage 04 command requires the complete [analysis inventory](../../docs/output_inventory.md)
and a fresh figure directory. It builds the PNGs at the selected DPI (default 300)
and checks the registry, labels, captions, alternatives, input digest and image
digests before moving the set into place. Any prior entry, including an allowed
PNG or an old registry, stops the run. A failed plot or unavailable registry
provider leaves the previous directory untouched.

Use `--allow-partial` only for diagnostics. Programmatic callers request the
complete set with `require_complete=True`. A partial registry, even one with
every filename, cannot supply the retained report. A detached summary cannot
prove where its counts came from. Such exports carry “Unverified diagnostic”
on each PNG, caption and text alternative, with kind `unverified_diagnostic`.
A [demo](../../docs/quickstart.md#execute-the-offline-demonstration) subset
keeps its synthetic label only if the marker, corpus, labeling configuration
and every present analysis companion match the stage 02 summary. Drift stops
the build. Omission is allowed only for partial exports. The registry records
`input_kind` separately from `generated_by`. Running stage 04 on a verified
subset records `04_generate_figures.py` as the producer.

## Report figures

| File | Source | Reading the plot |
| --- | --- | --- |
| `field_summary.png` | `subfield_classification.json` | Count and share of all analyzed records by assignment |
| `subfield_distribution.png` | `subfield_classification.json` | Groups under two percent form Other |
| `growth_curve.png` | `temporal_analysis.json` | Annual counts and moving average on the left, cumulative total on the right |
| `subfield_timeline.png` | `subfield_timeline.json` | Calendar bins include zero years. Counts must match any supplied annual series. Partial exports can validate the timeline alone |
| `citation_distribution.png` | `descriptive_stats.json` | Metadata counts with the Gini coefficient |
| `top_venues.png` | `descriptive_stats.json` | Counts by recorded venue string |
| `author_productivity.png` | `descriptive_stats.json` | Counts by recorded name string, once per record |
| `topic_term_bars.png` | `topics.json` | Shared weight scale across NMF panels |
| `word_cloud.png` | `topics.json` | Maximum saved topic weight per term, blue on white in either backend |
| `pca_embeddings.png` | `tfidf_data.json` | PCA of topic inputs with labelled term loadings |
| `term_heatmap.png` | `tfidf_data.json` | Mean TF-IDF by assignment, terms selected by variance across group means |
| `dendrogram.png` | `tfidf_data.json` | Ward clustering of assignment group means |
| `cooccurrence_matrix.png` | `tfidf_data.json` | Joint abstract counts divided by the largest positive pair count |
| `entity_bar_chart.png` | `entities.json` | Candidate mentions, including possible headings |
| `similarity_heatmap.png` | `embedding_analysis.json` | Ranked directed cosine matches with a full ID key |
| `citation_network.png` | `citation_network.json` and `citation_graph.gml` | Select by full in-degree, size and rank by displayed in-degree |
| `degree_distribution.png` | `citation_network.json` and `citation_graph.gml` | Title covers all nodes. Above degree 20, positive degrees use log-spaced bins on two logarithmic axes |

Venue and author displays omit blanks and `&NA;` without merging aliases.
Both graph plots require a directed simple GML graph with the node and edge
counts in the analysis summary. The graph digest also covers node order,
attributes, community assignments and directed endpoints. The network colours distinguish communities only when a complete
key fits the palette.

## Separate plotting functions

`hypothesis_charts.py` retains the dashboard, individual timeline panels,
stacked assertion counts and two-panel assertion summary for direct tests.
Stage 04 neither calls these four functions nor registers their charts.
Historical IDs alone cannot establish that assertions address the current
definitions. Verify the exact claims and extraction provenance before
considering any change in reporting.

Plot functions return the saved path. The registry in `figure_runner.py`
defines captions and separate text alternatives. Validate the result at
the final page width, including leaders, keys, small slices and long IDs.
