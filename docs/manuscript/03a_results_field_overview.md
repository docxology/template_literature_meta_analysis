# Results: Field Overview

The de-duplicated corpus for **{{SEARCH_TERM_TITLE}}** contains $N = {{CORPUS_SIZE}}$
records spanning {{YEAR_START}}--{{YEAR_END}} ({{YEAR_SPAN}} years). The annual record
counts yield a CAGR of {{CAGR_PCT}}\% and mean year-over-year growth of
{{MEAN_YOY_GROWTH_PCT}}\%. The mean rate gives a doubling time of {{DOUBLING_TIME}}
years. The highest annual count is {{PEAK_YEAR_PUBS}} in {{PEAK_YEAR}}.

<!-- FIGURE: growth_curve.png -->
![Publication growth curve for {{SEARCH_TERM_TITLE}}. Annual publication counts (bars) and cumulative total (line) cover the period from {{YEAR_START}} through {{YEAR_END}}, peaking in {{PEAK_YEAR}}.](../../output/figures/growth_curve.png "Publication Growth Curve"){#fig:growth_curve}

## RQ1: Field Size and Growth

Table 1 reports the highest annual counts for the analyzed records. The counts
depend on the corpus, the date range, and the coverage of the input records.
In the offline build, seeded publication years exercise the counting and growth
calculations. Trend estimates for the literature require a sourced corpus.

**Table 1. Top publication years.**

{{YEAR_COUNT_TABLE}}

## RQ2: Subfield Composition

Records distribute across the {{N_SUBFIELDS}} configured subfields as shown in Table 2,
with **{{TOP_SUBFIELD}}** the largest bucket at {{TOP_SUBFIELD_PCT}}\% of the classified
corpus. The counts reflect the current input and the configured classification
keywords.

**Table 2. Subfield distribution.**

{{SUBFIELD_TABLE}}

<!-- FIGURE: field_summary.png -->
![Field summary dashboard for {{SEARCH_TERM_TITLE}}. The horizontal bars report the count and share of analyzed records in each subfield.](../../output/figures/field_summary.png "Field Summary"){#fig:field_summary}

<!-- FIGURE: subfield_distribution.png -->
![Subfield distribution for {{SEARCH_TERM_TITLE}}. The {{N_SUBFIELDS}}-bucket taxonomy shows the relative weight of each configured sub-area, with {{TOP_SUBFIELD}} dominant at {{TOP_SUBFIELD_PCT}}\%.](../../output/figures/subfield_distribution.png "Subfield Distribution"){#fig:subfield_distribution}

<!-- FIGURE: subfield_timeline.png -->
![Subfield timeline for {{SEARCH_TERM_TITLE}}. Stacked bars show the annual record counts by configured subfield.](../../output/figures/subfield_timeline.png "Subfield Timeline"){#fig:subfield_timeline}

## Identifier and Full-Text Coverage

The corpus has strong identifier coverage: {{DOI_COUNT}} of {{CORPUS_SIZE}} records
({{PCT_WITH_DOI}}\%) carry DOIs, enabling robust cross-engine de-duplication.
OpenAlex IDs are present for {{OPENALEX_ID_COUNT}} records. Abstract coverage stands at
{{ABSTRACT_COVERAGE_PCT}}\% ({{ABSTRACT_COUNT}} records), which limits the text analytics
to that subset. Open access is recorded for {{OA_PCT}}\% of records, and
{{PDF_AVAIL_PCT}}\% have a direct PDF link.

## Descriptive Bibliometrics

The corpus spans {{UNIQUE_AUTHORS}} unique authors across {{CORPUS_SIZE}} papers, yielding
a mean of {{PAPERS_PER_AUTHOR_MEAN}} papers per author. Citation counts range from zero to
{{CITATION_MAX}} (mean {{CITATION_MEAN}}, median {{CITATION_MEDIAN}}), with a total of
{{CITATION_TOTAL}} citations across the corpus. The Gini coefficient of citation
concentration is {{GINI_COEFFICIENT}} for these records.

**Table 3. Citation count distribution.**

{{CITATION_DIST_TABLE}}

<!-- FIGURE: citation_distribution.png -->
![Citation distribution for {{SEARCH_TERM_TITLE}}. The histogram shows the number of papers in each citation-count bucket, with the Gini coefficient annotated.](../../output/figures/citation_distribution.png "Citation Distribution"){#fig:citation_distribution}

<!-- Start the venue and author tables on a fresh article page. -->

```{=latex}
\ifdefined\FloatBarrier\clearpage\fi
```

**Table 4. Top publication venues.**

{{TOP_VENUES_TABLE}}

<!-- FIGURE: top_venues.png -->
![Top publication venues for {{SEARCH_TERM_TITLE}}. The horizontal bars rank the most frequent venues by record count.](../../output/figures/top_venues.png "Top Venues"){#fig:top_venues}

**Table 5. Top authors by publication count.**

{{TOP_AUTHORS_TABLE}}

<!-- FIGURE: author_productivity.png -->
![Author productivity for {{SEARCH_TERM_TITLE}}. The horizontal bars rank the most frequent authors by record count.](../../output/figures/author_productivity.png "Author Productivity"){#fig:author_productivity}
