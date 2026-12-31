"""Citation network variables."""

from __future__ import annotations

from template_literature_meta_analysis.graph_report import RANKINGS, coefficient, finite, ranking
from template_literature_meta_analysis.manuscript.variables._logging import logger
from template_literature_meta_analysis.manuscript.variables.context import ExtractContext
from template_literature_meta_analysis.manuscript.variables.formatters import latex_number


def _empty_advanced() -> dict[str, str]:
    return {
        "REFERENCE_COVERAGE": "Reference coverage is unavailable.",
        "IN_DEGREE_SUMMARY": "The in-degree breakdown is unavailable.",
        "SINGLETON_COMMUNITIES": "pending",
        "DEGREE_ASSORTATIVITY": "N/A",
        "AVG_CLUSTERING": "N/A",
        "TOP_PAGERANK_DOI": "N/A",
        **{f"TOP_{name.upper()}_TABLE": "N/A" for name in RANKINGS},
    }


def _count(record: dict, field: str) -> str:
    value = record.get(field)
    return str(value) if type(value) is int and value >= 0 else "pending"


def extract_citation(ctx: ExtractContext) -> dict[str, str]:
    """Process extract citation."""
    citation = ctx.load_json("citation_network.json")
    if not citation:
        logger.warning("citation_network.json not found; citation variables empty")
        return _empty_advanced()

    variables = _empty_advanced()
    edges = citation.get("num_edges")
    nodes = citation.get("num_nodes")
    if type(nodes) is not int or type(edges) is not int or min(nodes, edges) < 0:
        logger.warning("Graph counts are missing or invalid")
        return _empty_advanced()
    variables["CITATION_EDGES"] = latex_number(edges)
    variables["CITATION_EDGES_RAW"] = str(edges)
    variables["CITATION_NODES"] = str(nodes)
    variables["CITATION_COMPONENTS"] = _count(citation, "connected_components")
    density = citation.get("density")
    variables["CITATION_DENSITY_PCT"] = f"{density * 100:.2f}" if finite(density) and 0 <= density <= 1 else "N/A"
    variables["MEAN_IN_DEGREE"] = f"{edges / nodes:.1f}" if nodes else "N/A"
    # A graph with zero recorded references must not inherit the retrieved corpus denominator.
    total_refs = citation.get("total_references")
    known_total = type(total_refs) is int and total_refs >= 0
    variables["CITATION_TOTAL_REFS"] = latex_number(total_refs) if known_total else "pending"
    variables["CITATION_TOTAL_REFS_RAW"] = str(total_refs) if known_total else "pending"
    variables["CITATION_RESOLUTION_PCT"] = "N/A"
    variables["CITATION_COMMUNITIES"] = _count(citation, "num_communities")
    variables["CITATION_MAX_IN_DEGREE"] = _count(citation, "max_in_degree")
    variables["CITATION_MAX_OUT_DEGREE"] = _count(citation, "max_out_degree")
    avg_out = citation.get("avg_out_degree")
    variables["CITATION_AVG_OUT_DEGREE"] = f"{avg_out:.1f}" if finite(avg_out) and avg_out >= 0 else "N/A"
    for name, label in RANKINGS.items():
        top = ranking(citation, name)
        if top:
            items = sorted(top.items(), key=lambda x: -x[1])[:5]
            rows = [f"| Rank | Record ID | {label} |", "| --- | --- | --- |"]
            for i, (identifier, score) in enumerate(items, 1):
                rows.append(f"| {i} | {identifier.removeprefix('doi:')} | {score:.6f} |")
            variables[f"TOP_{name.upper()}_TABLE"] = "\n".join(rows)
            if name == "pagerank":
                variables["TOP_PAGERANK_DOI"] = items[0][0].removeprefix("doi:")
    variables["SINGLETON_COMMUNITIES"] = _count(citation, "singleton_communities")
    zeros = citation.get("zero_in_degree_nodes")
    median = citation.get("median_in_degree")
    if (
        nodes > 0
        and type(zeros) is int
        and 0 <= zeros <= nodes
        and nodes - zeros <= edges
        and type(median) in (int, float)
        and 0 <= median < nodes
    ):
        positive = nodes - zeros
        variables["IN_DEGREE_SUMMARY"] = (
            f"Of {nodes} nodes, {zeros} {'has' if zeros == 1 else 'have'} no incoming links "
            f"and {positive} {'has' if positive == 1 else 'have'} at least one. "
            f"Over all nodes the mean in-degree is {edges / nodes:.2f} and the median is {median:g}."
        )
    with_refs = citation.get("records_with_references")
    matches = citation.get("matched_references")
    if (
        known_total
        and type(with_refs) is int
        and 0 < with_refs <= min(nodes, total_refs)
        and type(matches) is int
        and 0 <= edges <= matches <= total_refs
    ):
        # Multiple reference entries can resolve to a single directed link.
        variables["CITATION_RESOLUTION_PCT"] = f"{matches / total_refs * 100:.1f}"
        variables["REFERENCE_COVERAGE"] = (
            f"{with_refs} of {nodes} analyzed records have nonempty reference lists. "
            f"Of {total_refs} recorded entries, {matches} matched another analyzed record "
            f"(a match rate of {variables['CITATION_RESOLUTION_PCT']}\\%)."
        )
    elif all(type(value) is int and value == 0 for value in (with_refs, total_refs, matches, edges)):
        variables["REFERENCE_COVERAGE"] = "No references were recorded. The match rate is undefined."
    for name in ("degree_assortativity", "avg_clustering"):
        value = coefficient(citation, name)
        if value is not None:
            variables[name.upper()] = f"{value:.4f}"
    return variables
