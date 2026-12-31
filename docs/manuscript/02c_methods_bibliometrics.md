# Bibliometric and Temporal Analysis

Descriptive statistics use {{ANALYZED_CORPUS_SIZE}} analyzed records from the
{{CORPUS_SIZE}} retained records. Annual counts use {{TEMPORAL_TOTAL_PAPERS}}
dated records from {{YEAR_START}} through {{YEAR_END}}. The series contains
{{YEAR_BINS}} annual bins and {{YEAR_SPAN}} year-to-year intervals.
The endpoint counts can reflect incomplete indexing or partial years.

## Growth Metrics

We compute the compound annual growth rate (CAGR) from the endpoint counts.

$$
\text{CAGR} = \left(\frac{N_{\text{end}}}{N_{\text{start}}}\right)^{1/(T_{\text{end}}-T_{\text{start}})} - 1
$$

where $N_{\text{start}}$ is the publication count in the first year ({{YEAR_START}}) and $N_{\text{end}}$
is the count in the last year ({{YEAR_END}}). The exponent uses the elapsed
years between those endpoints. The mean year-over-year growth rate
$\bar{g}$ averages the relative changes between successive annual counts
where the earlier count is positive. The centred moving average includes
the adjacent years where available.
When this mean is positive, the estimated doubling time is
$t_d = \ln(2) / \ln(1 + \bar{g})$. These metrics are stored in `temporal_analysis.json`
and injected into the manuscript at render time.

## Subfield Classification

The classifier checks titles and available abstracts for whole keyword
matches in {{N_SUBFIELDS}} configured subfields ({{SUBFIELD_LIST}}).
The lowest rank in `project_config.subfield_priorities` wins overlaps. Equal
ranks use the number of matched keywords and then the name. Unmatched records
are counted as unclassified. The largest named subfield is
**{{TOP_SUBFIELD}}** at {{TOP_SUBFIELD_PCT}}\% of all analyzed records.
The subfield timeline counts dated records by assignment and year.

## Topic Modeling

The abstract TF-IDF matrix [@salton1988term] feeds non-negative matrix
factorization (NMF) [@lee1999learning]. With seed 42, the implementation
approximates the matrix $\mathbf{V}$ by $\mathbf{W}\mathbf{H}$, where
$\mathbf{W}$ contains document weights and $\mathbf{H}$ contains term
weights for {{NUM_TOPICS}} topics. A topic is a pattern of term weights.
No subject labels were validated against these patterns.
