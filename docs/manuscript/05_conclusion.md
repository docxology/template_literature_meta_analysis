# Conclusion

We have presented a configurable, reproducible meta-analysis template that turns a single
search term into a complete, evidence-bound portrait of its literature. Applied to
**{{SEARCH_TERM_TITLE}}**, it started with {{CORPUS_SIZE}} supplied records,
classified the analyzed records into {{N_SUBFIELDS}} configurable
subfields (with **{{TOP_SUBFIELD}}** dominant at {{TOP_SUBFIELD_PCT}}\%), extracted
{{NUM_TOPICS}} topics over a {{NUM_VOCAB_FEATURES}}-feature vocabulary, computed
reproducible document embeddings, mapped the citation network ({{CITATION_NODES}} nodes,
{{CITATION_EDGES}} edges, {{CITATION_COMMUNITIES}} communities), and framed
{{N_HYPOTHESES}} hypotheses for optional evidence scoring.

## Key Findings

The analysis answers the four research questions posed in the introduction:

1. **RQ1 (Growth)**: The {{SEARCH_TERM}} literature spans {{YEAR_SPAN}} years
   ({{YEAR_START}}--{{YEAR_END}}) and grows at a CAGR of {{CAGR_PCT}}\%, doubling every
   {{DOUBLING_TIME}} years. The peak year {{PEAK_YEAR}} produced {{PEAK_YEAR_PUBS}}
   publications, indicating sustained and active research interest.

2. **RQ2 (Subfields)**: The {{N_SUBFIELDS}}-bucket taxonomy assigns the largest
   share of analyzed records to **{{TOP_SUBFIELD}}** ({{TOP_SUBFIELD_PCT}}\%).

3. **RQ3 (Topics)**: NMF extracted {{NUM_TOPICS}} latent topics. The topic table
   lists the highest-weighted terms for each component in the analyzed corpus.

4. **RQ4 (Citations)**: The citation network of {{CITATION_NODES}} nodes and
   {{CITATION_EDGES}} edges has a resolution rate of {{CITATION_RESOLUTION_PCT}}\%,
   {{CITATION_COMMUNITIES}} communities, and a maximum in-degree of
   {{CITATION_MAX_IN_DEGREE}}. The heavy-tailed degree distribution is characteristic of
   citation networks, with a small number of foundational works anchoring the structure.

## Architectural Contribution

The contribution is architectural rather than topical: every domain-specific value flows
from one configuration file and the pipeline's own outputs into a generated manuscript,
so the same machinery re-targets to any topic by editing configuration alone. Combined
with an offline, deterministic default run, this yields a *living literature review* — a
synthesis that can be re-executed on demand as a field evolves, with every number
traceable to a regenerable artifact.

## Reproducibility

The offline build starts from the bundled synthetic records. Live editions depend on
the retained corpus and the corresponding retrieval report. The reported metrics,
tables, and {{NUM_FIGURES}} figures come from the data and figure artifacts under
`output/`.
