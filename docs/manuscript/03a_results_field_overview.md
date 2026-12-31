# Field Overview

The retained corpus for **{{SEARCH_TERM_TITLE}}** contains {{CORPUS_SIZE}}
records. Of the {{ANALYZED_CORPUS_SIZE}} analyzed records,
{{TEMPORAL_TOTAL_PAPERS}} have publication years from {{YEAR_START}} through
{{YEAR_END}}. The series covers {{YEAR_BINS}} annual bins.

<!-- FIGURE: growth_curve.png -->
![Annual counts of dated {{SEARCH_TERM_TITLE}} records use the left scale. The dashed line is a centred moving average. The black line shows the cumulative total on the right scale. The title gives the peak and the legend identifies the median year.](../figures/growth_curve.png "Publication Growth Curve"){#fig:growth_curve}

## RQ1 — Field Size and Growth

Across {{YEAR_SPAN}} intervals, counts grew at a compound annual rate of
{{CAGR_PCT}}\%. The arithmetic mean of annual changes ({{MEAN_YOY_GROWTH_PCT}}\%)
implies a doubling time of {{DOUBLING_TIME}} years if sustained. The peak
year {{PEAK_YEAR}} contains {{PEAK_YEAR_PUBS}} records. Search limits and
indexing delays can affect these counts, especially at the endpoints.

{{YEAR_COUNT_TABLE}}

: Years with the largest counts of analyzed records. {#tbl:annual_counts}

## RQ2 — Subfield Composition

[@tbl:assignments] reports the {{N_SUBFIELDS}} configured subfields and records without a
keyword match. **{{TOP_SUBFIELD}}** has the largest share among named domains
at {{TOP_SUBFIELD_PCT}}\% of all analyzed records. The distribution depends
on both keyword coverage and the precedence assigned to overlapping matches.

{{SUBFIELD_TABLE}}

: Keyword assignments among all analyzed records. {#tbl:assignments}

<!-- FIGURE: field_summary.png -->
![Horizontal bars show the count and percentage of analyzed {{SEARCH_TERM_TITLE}} records in each subfield. Records without a keyword match appear as unclassified.](../figures/field_summary.png "Field Summary"){#fig:field_summary}

<!-- FIGURE: subfield_distribution.png -->
![Shares of all analyzed records, including those without a keyword match. Groups below two percent form Other. {{OTHER_SLICE_DETAIL}}](../figures/subfield_distribution.png "Subfield Distribution"){#fig:subfield_distribution}

<!-- FIGURE: subfield_timeline.png -->
![Each band shows dated records assigned to one group, including Unclassified. Years without records have zero height. The total height peaks at {{PEAK_YEAR_PUBS}} records in {{PEAK_YEAR}}. The title counts records across all years.](../figures/subfield_timeline.png "Subfield Timeline"){#fig:subfield_timeline}

## Identifier and Abstract Fields

In the retrieved corpus, {{DOI_COUNT}} records have DOI fields and
{{OPENALEX_ID_COUNT}} have OpenAlex IDs. These fields can overlap. The
{{ABSTRACT_COUNT}} nonempty abstract fields ({{ABSTRACT_COVERAGE_PCT}}\%
of retrieved records) include records outside the analysis window.
Text analysis uses {{ANALYZED_ABSTRACT_COUNT}} such fields
({{ANALYZED_ABSTRACT_PCT}}\% of analyzed records).

## Recorded Citations and Labels

Citation counts in the analyzed metadata have a mean of {{CITATION_MEAN}},
a median of {{CITATION_MEDIAN}} and a maximum of {{CITATION_MAX}}. The sum is
{{CITATION_TOTAL}} and the Gini coefficient is {{GINI_COEFFICIENT}}.
These counts differ from the directed links reconstructed from reference lists.

\clearpage

{{CITATION_DIST_TABLE}}

: Citation count distribution. {#tbl:metadata_citations}

<!-- FIGURE: citation_distribution.png -->
![Recorded citation counts in the metadata. The bars group analyzed records by count, including {{METADATA_ZERO_CITATIONS}} records with zero recorded citations. The title reports the Gini coefficient.](../figures/citation_distribution.png "Citation Distribution"){#fig:citation_distribution}

\clearpage

The analysis counts {{UNIQUE_AUTHORS}} distinct author name strings before
filtering the displayed labels. A string can refer to
several people, and a person or venue can have several spellings. Tables
and figures omit blank labels and the `&NA;` marker. Case variants remain
separate. The saved lists are capped before missing labels are excluded.
Long labels may be shortened for display. Comparisons of people
or venues would require resolving aliases first.

{{TOP_VENUES_TABLE}}

: Frequent venue strings in analyzed records. {#tbl:venue_strings}

<!-- FIGURE: top_venues.png -->
![Bars count records per venue string among up to ten saved labels. Missing labels are omitted. Case variants remain separate.](../figures/top_venues.png "Recorded Venue Strings"){#fig:top_venues}

\clearpage

{{TOP_AUTHORS_TABLE}}

: Frequent name strings in analyzed records. {#tbl:author_strings}

<!-- FIGURE: author_productivity.png -->
![Each name string counts at most once per analyzed record. Bars draw from the first twenty saved strings and omit missing names. The table lists up to ten of the displayed strings.](../figures/author_productivity.png "Recorded Name Strings"){#fig:author_productivity}
