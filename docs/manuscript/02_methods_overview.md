# Methods Overview

{{RETAINED_PROVENANCE}} We ran the analysis and figure stages (02 and 04),
then substituted values into the source chapters (05). Retrieval, full-text assessment, assertion extraction and
workflow extraction were outside this sequence. The stage descriptions below
distinguish available functions from the work performed here.

## Pipeline Stages

1. **Retrieval** (`01_literature_search.py`) can query the configured adapters,
   merge records and de-duplicate them into `corpus.jsonl`. The retrieval report
   records which adapters were actually attempted.

2. **Meta-analysis** (`02_meta_analysis_pipeline.py`) — subfield classification, temporal
   metrics, TF-IDF, non-negative matrix factorization topics, and the citation network.
   This stage reads `corpus.jsonl` and emits `subfield_classification.json`,
   `temporal_analysis.json`, `tfidf_data.json`, `topics.json`, `citation_network.json`,
   and `citation_graph.gml`.

3. **Knowledge graph** (`03_build_knowledge_graph.py`) can produce assertion
   rows and scores. The retained summaries have separate provenance.

4. **Figures** (`04_generate_figures.py`) plots the analysis results.
   It excludes charts that would attribute historical assertions to current
   hypotheses.

5. **Injection** (`05_inject_variables.py`) substitutes values from
   configuration and data files into the manuscript templates.

6. **Full-text assessment** (`06_fulltext_assessment.py`) can summarize
   metadata fields. The retained assessment describes the retrieved corpus.

## Reproducibility Model

The synthetic fixture serves offline tests. The recorded analysis instead
uses the retained inputs. A new search or a change in the meaning of a
configured label requires a separate review of provenance and interpretation.

## Configuration Surface

The file `docs/manuscript/config.yaml` defines the search term, queries,
relevance keywords and enabled adapters. It also specifies the
{{N_HYPOTHESES}} hypotheses and the {{N_SUBFIELDS}} keyword lists with their
priority ranks. Stage 02 uses its own command-line limits for year and
vocabulary size. The configuration also holds metadata and settings for
optional full-text and model stages.
