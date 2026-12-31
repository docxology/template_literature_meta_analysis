"""Citation network visualizations.

Provides network graph drawings and degree distribution histograms
for the literature citation network.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator
import networkx as nx
import numpy as np

from template_literature_meta_analysis.visualization.style import VIZ_CONFIG


def _number_hubs(ax: Axes, points: np.ndarray) -> None:
    """Place short numbered callouts in display space, clear of other hub labels."""
    ax.figure.draw_without_rendering()
    unit = ax.figure.dpi / 72
    centers = ax.transData.transform(points) / unit
    blocked = list(centers)
    angles = np.arange(12) * np.pi / 6
    directions = np.column_stack((np.cos(angles), np.sin(angles)))
    offsets = np.concatenate([radius * directions for radius in range(30, 151, 15)])
    bounds = ax.bbox.padded(-16 * unit)
    for rank, (point, center) in enumerate(zip(points, centers, strict=True), 1):
        for offset in offsets:
            here = center + offset
            if bounds.contains(*(here * unit)) and all(np.linalg.norm(here - other) >= 29 for other in blocked):
                blocked.append(here)
                break
        else:
            raise ValueError("No room for a separate network label")
        ax.annotate(
            str(rank), point, xytext=offset, textcoords="offset points",
            ha="center", va="center", color="black", fontsize=16,
            bbox=dict(boxstyle="circle,pad=0.15", fc="white", ec="black"),
            arrowprops=dict(arrowstyle="-", color="black", lw=1.2, shrinkB=5),
        )


def plot_citation_network(
    graph: nx.DiGraph,
    output_path: Path,
    max_nodes: int = 100,
) -> Path:
    """Draw citation network using spring layout.

    Select by input in-degree, preserving input order for cutoff ties.
    Node area and the numbered key use in-degree in the induced graph.
    Community labels, when available, come from the input graph.

    Args:
        graph: Directed citation graph (networkx DiGraph).
        output_path: File path to save the figure.
        max_nodes: Maximum number of nodes to draw.

    Returns:
        The output_path after saving.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Keep the previous selection rule. A subgraph view can iterate its node
    # set in hash order, which changes seeded spring positions across processes.
    ranked = sorted(graph, key=lambda node: graph.in_degree(node), reverse=True)
    view = graph.subgraph(ranked[:max(0, max_nodes)])
    subgraph = nx.DiGraph()
    subgraph.add_nodes_from(sorted(view.nodes(data=True), key=lambda item: str(item[0])))
    subgraph.add_edges_from(sorted(view.edges(data=True), key=lambda edge: (str(edge[0]), str(edge[1]))))

    fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])

    if subgraph.number_of_nodes() == 0:
        ax.text(0.5, 0.5, "No nodes in graph", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    # Compute layout
    pos = nx.spring_layout(subgraph, seed=42, k=1.5 / (subgraph.number_of_nodes() ** 0.5 + 1))

    # Show even zero-degree nodes. Area above the minimum reflects internal in-degree.
    in_degrees = dict(subgraph.in_degree())
    max_deg = max(in_degrees.values()) if in_degrees else 1
    node_sizes = [100 + 500 * (in_degrees.get(n, 0) / max(max_deg, 1)) for n in subgraph.nodes()]

    # Never assign the same key colour to different community IDs.
    palette = VIZ_CONFIG["palette"]
    node_colors = [palette[0]] * len(subgraph)
    communities = nx.get_node_attributes(graph, "community")
    counts = Counter(communities[node] for node in subgraph if node in communities)
    if counts.total() == len(subgraph) and len(counts) <= len(palette):
        title = "Community ID (nodes shown)"
        if len(communities) == len(graph):
            title += f" · {len(counts)} of {len(set(communities.values())):,} communities shown"
        colors = {key: palette[i] for i, key in enumerate(sorted(counts, key=str))}
        node_colors = [colors[communities[node]] for node in subgraph]
        handles = [Patch(facecolor=color, label=f"{key} ({counts[key]:,})") for key, color in colors.items()]
        ax.legend(
            handles=handles, title=title, title_fontsize=16, fontsize=16,
            loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=4, frameon=False,
        )

    # Draw
    nx.draw_networkx_edges(
        subgraph,
        pos,
        ax=ax,
        alpha=0.45,
        edge_color=palette[-1],
        arrows=True,
        arrowsize=11,
        node_size=node_sizes,
    )
    nx.draw_networkx_nodes(
        subgraph,
        pos,
        ax=ax,
        node_size=node_sizes,
        node_color=node_colors,
        edgecolors="white",
        linewidths=0.5,
    )

    top5 = sorted(subgraph, key=lambda node: (-in_degrees[node], str(node)))[:5]
    selection = "Highest input in-degrees" if len(subgraph) < len(graph) else "All input nodes"
    ax.set_title(
        f"Input graph · {len(graph):,} nodes · {graph.number_of_edges():,} directed edges\n"
        f"Shown · {len(subgraph):,} nodes · {subgraph.number_of_edges():,} internal edges\n"
        f"{selection} · Size and rank use shown in-degree",
        fontsize=VIZ_CONFIG["font_size"], fontweight="bold",
    )
    ax.set_axis_off()
    fig.tight_layout()
    try:
        _number_hubs(ax, np.array([pos[node] for node in top5]))
        rows = [f"{i}   ({in_degrees[node]})   {node}" for i, node in enumerate(top5, 1)]
        fig.text(
            0.5, 0, "Rank   (shown in-degree)   Paper ID\n" + "\n".join(rows),
            ha="center", multialignment="left", va="top", fontsize=16, parse_math=False,
        )
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    finally:
        plt.close(fig)

    return output_path


def plot_degree_distribution(
    graph: nx.DiGraph,
    output_path: Path,
) -> Path:
    """Histogram of in-degree distribution for the citation network.

    Above degree 20, show positive in-degrees only on two log scales.

    Args:
        graph: Directed citation graph (networkx DiGraph).
        output_path: File path to save the figure.

    Returns:
        The output_path after saving.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])

    if graph.number_of_nodes() == 0:
        ax.text(0.5, 0.5, "No nodes in graph", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    in_degrees = [d for _, d in graph.in_degree()]
    in_arr = np.array(in_degrees, dtype=float)

    max_degree = max(in_degrees) if in_degrees else 0

    # Use log-log scale if range warrants it
    use_loglog = max_degree > 20

    if use_loglog:
        # Log-spaced bins exclude zeros. Keep one-paper bins visible above the baseline.
        bins = np.logspace(0, np.log10(max_degree + 1), num=25)
        ax.hist(
            in_arr[in_arr > 0],
            bins=bins.tolist(),
            color=VIZ_CONFIG["palette"][0],
            edgecolor="white",
            alpha=0.8,
        )
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_ylim(bottom=0.7)
        xlabel = "Positive in-degree only (log scale)"
        ylabel = "Papers per log-spaced bin (log scale)"
    else:
        ax.hist(
            in_degrees,
            bins=np.arange(max_degree + 2) - 0.5,
            color=VIZ_CONFIG["palette"][0],
            edgecolor="white",
            alpha=0.8,
        )
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        xlabel = "In-degree including zero (linear scale)"
        ylabel = "Papers (linear scale)"

    # A zero median cannot be drawn on a log axis. Report both statistics
    # for the same input population, separately from the histogram domain.
    positive = int(np.count_nonzero(in_arr))
    ax.set_xlabel(xlabel, fontsize=VIZ_CONFIG["font_size"])
    ax.set_ylabel(ylabel, fontsize=VIZ_CONFIG["font_size"])
    ax.set_title(
        f"Input graph · {len(graph):,} papers · {len(graph) - positive:,} zero · {positive:,} positive\n"
        f"All in-degrees · mean {in_arr.mean():.2f} · median {np.median(in_arr):g}",
        fontsize=VIZ_CONFIG["font_size"], fontweight="bold",
    )
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=VIZ_CONFIG["grid_alpha"])

    try:
        plt.tight_layout()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    finally:
        plt.close(fig)

    return output_path
