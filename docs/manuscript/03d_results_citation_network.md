# Citation Network

## RQ4 — Recorded links

{{REFERENCE_COVERAGE}} Repeated links between the same ordered pair count
once in the graph. An unmatched identifier can reflect missing metadata or
a work outside the analysis. The match rate cannot establish which
explanation applies or how complete the search was.

The directed graph [@hagberg2008exploring] has {{CITATION_NODES}} nodes,
{{CITATION_EDGES}} edges and {{CITATION_COMPONENTS}} weakly connected
components. Density is {{CITATION_DENSITY_PCT}}\%. Greedy modularity optimization [@clauset2004finding]
on the undirected projection yields {{CITATION_COMMUNITIES}} communities,
including {{SINGLETON_COMMUNITIES}} singletons. Communities describe this
graph and do not establish distinct research specialties.

## Centrality

PageRank [@page1999pagerank] and HITS summarize link patterns within this
graph. The rankings depend on which records have reference lists.
The tables omit the `doi:` prefix for DOI keys and retain other prefixes.

{{TOP_PAGERANK_TABLE}}

: Leading records by PageRank. {#tbl:pagerank}

{{TOP_AUTHORITIES_TABLE}}

: Leading records by HITS authority score. {#tbl:authorities}

{{TOP_HUBS_TABLE}}

: Leading records by HITS hub score. {#tbl:hubs}

The network view selects records by incoming links in the full graph.
Ties at the cutoff follow the input order. Only links between selected
records appear. Node size and the numbered key use incoming links within
this smaller graph, with ties in the key ordered by record ID. The
community assignments come from the full graph.

<!-- FIGURE: citation_network.png -->
![Arrows connect up to 100 records with the highest full-graph in-degrees. Larger nodes receive more links in this subset. The numbered key identifies up to five leaders by internal in-degree. The title gives both graph sizes. Colours distinguish communities when a complete key fits.](../figures/citation_network.png "Citation Network Subset"){#fig:citation_network}

{{IN_DEGREE_SUMMARY}} These are counts of links in this graph. The separate
metadata distribution has {{METADATA_ZERO_CITATIONS}} records with a
reported citation count of zero.

<!-- FIGURE: degree_distribution.png -->
![Full-graph in-degree. When the maximum exceeds 20, only positive degrees enter log-spaced bins and both axes are logarithmic. Otherwise the bins include zero on linear axes. Title statistics include all nodes.](../figures/degree_distribution.png "In-degree Distribution"){#fig:degree_distribution}

The undirected projection has degree assortativity {{DEGREE_ASSORTATIVITY}}
and mean clustering coefficient {{AVG_CLUSTERING}}. Assortativity here
compares the degrees of adjacent nodes after dropping direction. It cannot
distinguish citing from cited records.

For graphs above 500 nodes, directed betweenness uses 200 sampled source
nodes with seed 42. Smaller graphs use all sources. Sampled ranks can
differ from exact ranks. A high value alone does not show that removing a
record would disconnect the graph.

{{TOP_BETWEENNESS_TABLE}}

: Leading records by estimated betweenness. {#tbl:betweenness}
