# Appendix B: Technical Notes

## Determinism

Fixed seeds support comparisons in a recorded software environment.
Iterative solvers and matrix operations can produce small floating-point
differences. Compare numerical results with explicit tolerances and check
row identities and assignments separately.

## Data Model

A `Paper` can have several identifiers or none. De-duplication chooses one
canonical key using the following order.

$$
\text{canonical\_id} = \begin{cases}
\texttt{doi:} + \text{normalize}(\text{DOI}) & \text{if DOI present} \\
\texttt{pmid:} + \text{PMID} & \text{if PMID present} \\
\texttt{arxiv:} + \text{arXiv\_id} & \text{if arXiv ID present} \\
\texttt{s2:} + \text{S2\_id} & \text{if S2 ID present} \\
\texttt{openalex:} + \text{OpenAlex\_id} & \text{if OpenAlex ID present} \\
\texttt{title:} + \text{SHA1}(\text{normalized title})[:16] & \text{otherwise}
\end{cases}
$$

DOI normalization lowercases the identifier and removes resolver prefixes.
The fallback uses the first 16 hexadecimal digits of the SHA-1 digest of
the lowercased, trimmed title encoded as UTF-8. The analyzed records include
{{PMID_KEYS}} PMID keys and {{TITLE_KEYS}} title keys. Reference matching
uses a separate index of DOI, arXiv, Semantic Scholar and OpenAlex values.

## NMF Mathematics

Non-negative matrix factorization decomposes the TF-IDF document-term matrix
$\mathbf{V} \in \mathbb{R}^{m \times n}$ (where $m$ is the number of documents and $n$ is the
vocabulary size) into $\mathbf{W} \in \mathbb{R}^{m \times k}$ and $\mathbf{H} \in \mathbb{R}^{k \times n}$,
where $k$ is the number of topics (here {{NUM_TOPICS}}). The objective is

$$
\min_{\mathbf{W}, \mathbf{H} \geq 0} \|\mathbf{V} - \mathbf{W} \mathbf{H}\|_F^2
$$

using multiplicative update rules [@lee1999learning] with a fixed random seed for
reproducibility. The topic-term matrix $\mathbf{H}$ gives the top terms per topic. The
document-topic matrix $\mathbf{W}$ gives each document's topic loadings.

## Growth Rate Estimation

For a series with distinct endpoint years, we calculate the compound annual growth rate as follows.

$$
\text{CAGR} = \left(\frac{N_{\text{end}}}{N_{\text{start}}}\right)^{1/(T_{\text{end}} - T_{\text{start}})} - 1
$$

where $N_{\text{start}}$ and $N_{\text{end}}$ are the publication counts in the first and
last years of the analysis, respectively. The compound annual growth rate is
{{CAGR_PCT}}\%. To estimate doubling time, the pipeline uses the arithmetic
mean of annual growth rates $\bar{g}$. For a positive mean, the estimate is
$t_d = \ln(2) / \ln(1 + \bar{g})$, or {{DOUBLING_TIME}} years in this run.

## Configuration Surface

A single `docs/manuscript/config.yaml` controls the search term, per-engine query and keyword
sets, engine enable toggles, subfield taxonomy, hypotheses, full-text and embedding
options, and paper metadata. It specifies {{N_ENGINES}} enabled adapters, a
taxonomy of {{N_SUBFIELDS}} named groups and {{N_HYPOTHESES}} hypotheses. Actual engine
attempts come from the retrieval report when available.

## Artifacts

| File | Stage | Description |
| --- | --- | --- |
| `retrieval_report.json` | 01 | Retained adapter attempts and pre-filter returns |
| `corpus.jsonl` | 01 | De-duplicated corpus ({{CORPUS_SIZE}} records) |
| `temporal_analysis.json` | 02 | Year counts, CAGR, doubling time, peak year |
| `subfield_classification.json` | 02 | Per-bucket paper counts |
| `subfield_timeline.json` | 02 | Per-subfield annual breakdown |
| `tfidf_data.json` | 02 | TF-IDF matrix, feature names, doc tokens |
| `topics.json` | 02 | Leading terms and weights per NMF topic |
| `descriptive_stats.json` | 02 | Selection, identifiers, label counts and metadata citations |
| `entities.json` | 02 | Candidate strings and their mention counts |
| `keyphrases.json` | 02 | Maximum within-field phrase frequencies |
| `embedding_analysis.json` | 02 | Cluster labels and directed neighbor matches |
| `citation_network.json` | 02 | Network metrics, PageRank, HITS, communities |
| `citation_graph.gml` | 02 | Directed citation graph in GML |
| `nanopublications.jsonl` | 03 | Historical assertion rows, outside the offline analysis inputs |
| `assertion_summary.json` | 03 | Retained assertion counts, separate from the analyzed records |
| `hypothesis_scores.json` | 03 | Retained values withheld from reporting |
| `fulltext_assessment.json` | 06 | Retained metadata fields and flags |
| `reproducibility_scores.json` | 10 | Retained workflow diagnostics |
| `reproducibility_summary.json` | 10 | Historical workflow summary with its own scope |

: Analysis files and historical inputs by producing stage. {#tbl:analysis_files}
