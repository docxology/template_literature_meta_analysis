"""Descriptive statistics visualizations: citation distribution, top venues, author productivity."""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from template_literature_meta_analysis.visualization.style import VIZ_CONFIG, apply_visual_style

logger = logging.getLogger(__name__)

_FIG_SIZE = (12, 7)


def plot_citation_distribution(
    citation_dist: dict,
    output_path: Path,
) -> Path:
    """Plot citation count distribution as a bar chart with Gini annotation.

    Args:
        citation_dist: The ``citation_distribution`` dict from
            ``descriptive_stats.json`` — must contain ``histogram``, ``gini``,
            ``n``, and ``total_citations``.
        output_path: Destination PNG path.

    Returns:
        The output path.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    apply_visual_style()

    histogram = citation_dist.get("histogram", {})
    gini = citation_dist.get("gini", 0.0)
    n = citation_dist.get("n", 0)
    total = citation_dist.get("total_citations", 0)

    fig, ax = plt.subplots(figsize=_FIG_SIZE, dpi=VIZ_CONFIG["dpi"])

    if not histogram:
        ax.text(
            0.5,
            0.5,
            "No citation data available",
            ha="center",
            va="center",
            fontsize=VIZ_CONFIG["font_size"],
        )
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    labels = list(histogram.keys())
    counts = list(histogram.values())
    colors = VIZ_CONFIG["palette"] * (len(labels) // len(VIZ_CONFIG["palette"]) + 1)

    bars = ax.bar(labels, counts, color=colors[: len(labels)], edgecolor="white", linewidth=0.5)

    ax.set_xlabel("Citation Count Bucket", fontsize=VIZ_CONFIG["font_size"])
    ax.set_ylabel("Analyzed records", fontsize=VIZ_CONFIG["font_size"])
    ax.set_title(
        f"Recorded citation counts\nGini = {gini:.3f}   ·   N = {n:,}   ·   Total = {total:,}",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
        pad=12,
    )
    ax.tick_params(axis="x", labelsize=max(16, VIZ_CONFIG["font_size"] - 2))
    ax.tick_params(axis="y", labelsize=VIZ_CONFIG["tick_size"])
    fig.tight_layout()
    # Reserve the measured ink height plus point gaps above the bar and below the spine.
    labels_above = ax.bar_label(
        bars, labels=[str(count) if count else "" for count in counts],
        padding=5, fontsize=max(VIZ_CONFIG["font_size"] - 2, 16), fontweight="bold",
    )
    fig.draw_without_rendering()
    renderer = fig.canvas.get_renderer()
    reserve = max(text.get_window_extent(renderer).height for text in labels_above) + renderer.points_to_pixels(12)
    if 2 * reserve > ax.bbox.height:
        fig.set_figheight(fig.get_figheight() * 2 * reserve / ax.bbox.height)
    ax.set_ylim(0, (max(counts) or 1) / (1 - reserve / ax.bbox.height))
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)
    logger.info("Citation distribution saved: %s", output_path)
    return output_path


def plot_top_venues(
    stats: dict,
    output_path: Path,
    top_n: int = 15,
) -> Path:
    """Plot top publication venues as a horizontal bar chart.

    Args:
        stats: The ``descriptive_stats`` dict from ``descriptive_stats.json`` —
            must contain ``counts_by_venue``.
        output_path: Destination PNG path.
        top_n: Maximum number of venues to display.

    Returns:
        The output path.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    apply_visual_style()

    venues = {
        name: count
        for name, count in stats.get("counts_by_venue", {}).items()
        if isinstance(name, str) and name.strip() not in ("", "&NA;")
    }
    fig, ax = plt.subplots(figsize=_FIG_SIZE, dpi=VIZ_CONFIG["dpi"])

    if not venues:
        ax.text(
            0.5,
            0.5,
            "No venue data available",
            ha="center",
            va="center",
            fontsize=VIZ_CONFIG["font_size"],
        )
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    sorted_venues = sorted(venues.items(), key=lambda x: -x[1])[:top_n]
    labels = [v[0][:40] for v in sorted_venues]  # Truncate long venue names
    counts = [v[1] for v in sorted_venues]

    y_pos = np.arange(len(labels))
    colors = VIZ_CONFIG["palette"] * (len(labels) // len(VIZ_CONFIG["palette"]) + 1)

    ax.barh(y_pos, counts, color=colors[: len(labels)], edgecolor="white", linewidth=0.5)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=max(VIZ_CONFIG["font_size"] - 2, 16))
    ax.invert_yaxis()
    ax.set_xlabel("Analyzed records", fontsize=VIZ_CONFIG["font_size"])
    ax.set_title(
        f"Recorded venue strings (n = {len(labels)})",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
        pad=12,
    )
    ax.tick_params(axis="x", labelsize=VIZ_CONFIG["tick_size"])
    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)
    logger.info("Top venues chart saved: %s", output_path)
    return output_path


def plot_author_productivity(
    author_data: list,
    output_path: Path,
    top_n: int = 20,
) -> Path:
    """Show records per name string in the supplied ranking, after missing labels are omitted.

    Args:
        author_data: List of ``[name, count]`` pairs from
            ``descriptive_stats.json``.
        output_path: Destination PNG path.
        top_n: Maximum number of authors to display.

    Returns:
        The output path.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    apply_visual_style()

    fig, ax = plt.subplots(figsize=_FIG_SIZE, dpi=VIZ_CONFIG["dpi"])

    # Use the same exclusions as the name table, without consolidating aliases.
    author_data = [
        row for row in author_data
        if isinstance(row, (list, tuple)) and len(row) >= 2
        and isinstance(row[0], str) and row[0].strip() not in ("", "&NA;")
    ]
    if not author_data:
        ax.text(
            0.5,
            0.5,
            "No author data available",
            ha="center",
            va="center",
            fontsize=VIZ_CONFIG["font_size"],
        )
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    top_authors = author_data[:top_n]
    labels = [row[0][:30] for row in top_authors]
    counts = [a[1] for a in top_authors]

    y_pos = np.arange(len(labels))
    colors = VIZ_CONFIG["palette"] * (len(labels) // len(VIZ_CONFIG["palette"]) + 1)

    ax.barh(y_pos, counts, color=colors[: len(labels)], edgecolor="white", linewidth=0.5)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=max(VIZ_CONFIG["font_size"] - 2, 16))
    ax.invert_yaxis()
    ax.set_xlabel("Analyzed records", fontsize=VIZ_CONFIG["font_size"])
    ax.set_title(
        f"Recorded author strings (n = {len(labels)})",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
        pad=12,
    )
    ax.tick_params(axis="x", labelsize=VIZ_CONFIG["tick_size"])
    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)
    logger.info("Author productivity chart saved: %s", output_path)
    return output_path


def plot_similarity_heatmap(
    similar_pairs: list,
    output_path: Path,
) -> Path:
    """Plot the supplied directed query-to-neighbor rows with a full identifier key.

    Args:
        similar_pairs: List of ``{"paper_a", "paper_b", "similarity"}`` dicts
            from ``embedding_analysis.json``.
        output_path: Destination PNG path.

    Returns:
        The output path.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    apply_visual_style()

    fig, ax = plt.subplots(figsize=_FIG_SIZE, dpi=VIZ_CONFIG["dpi"])

    if not similar_pairs:
        ax.text(
            0.5,
            0.5,
            "No similarity data available",
            ha="center",
            va="center",
            fontsize=VIZ_CONFIG["font_size"],
        )
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    # The analysis supplies a bounded, directed ranking, not an all-pairs matrix.
    pairs = similar_pairs[:15]
    # Keep reverse directions and the upstream order. Prefixes need not be unique.
    identifiers = sorted({p[key] for p in pairs for key in ("paper_a", "paper_b")})
    codes = {paper: f"{i:02d}" for i, paper in enumerate(identifiers, 1)}
    labels = [f"{codes[p['paper_a']]} → {codes[p['paper_b']]}" for p in pairs]
    scores = [p["similarity"] for p in pairs]

    y_pos = np.arange(len(labels))
    colors = VIZ_CONFIG["palette"] * (len(labels) // len(VIZ_CONFIG["palette"]) + 1)

    ax.barh(y_pos, scores, color=colors[: len(labels)], edgecolor="white", linewidth=0.5)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=max(VIZ_CONFIG["font_size"] - 2, 16))
    ax.invert_yaxis()
    ax.set_xlabel("Cosine Similarity", fontsize=VIZ_CONFIG["font_size"])
    ax.set_title(
        f"Directed matches · first {len(labels)} query → neighbor rows",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
        pad=12,
    )
    ax.set_xlim(-1 if min(scores) < 0 else 0, 1.0)
    fig.text(
        0.04, 0, "\n".join(f"{code}   {paper}" for paper, code in codes.items()),
        va="top", fontsize=max(VIZ_CONFIG["font_size"] - 2, 16), parse_math=False,
    )
    ax.tick_params(axis="x", labelsize=VIZ_CONFIG["tick_size"])
    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)
    logger.info("Neighbor ranking saved: %s", output_path)
    return output_path


def plot_entity_bar_chart(
    entities: dict,
    output_path: Path,
    top_n: int = 20,
) -> Path:
    """Plot mention counts for extracted candidate strings, including headings.

    Args:
        entities: Dict mapping entity name to count from ``entities.json``.
        output_path: Destination PNG path.
        top_n: Maximum number of entities to display.

    Returns:
        The output path.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    apply_visual_style()

    fig, ax = plt.subplots(figsize=_FIG_SIZE, dpi=VIZ_CONFIG["dpi"])

    if not entities:
        ax.text(
            0.5,
            0.5,
            "No entity data available",
            ha="center",
            va="center",
            fontsize=VIZ_CONFIG["font_size"],
        )
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    sorted_entities = sorted(entities.items(), key=lambda x: -x[1])[:top_n]
    labels = [e[0][:30] for e in sorted_entities]
    counts = [e[1] for e in sorted_entities]

    y_pos = np.arange(len(labels))
    colors = VIZ_CONFIG["palette"] * (len(labels) // len(VIZ_CONFIG["palette"]) + 1)

    ax.barh(y_pos, counts, color=colors[: len(labels)], edgecolor="white", linewidth=0.5)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=max(VIZ_CONFIG["font_size"] - 2, 16))
    ax.invert_yaxis()
    ax.set_xlabel("Mentions", fontsize=VIZ_CONFIG["font_size"])
    ax.set_title(
        f"Top {len(labels)} candidate strings in abstracts",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
        pad=12,
    )
    ax.tick_params(axis="x", labelsize=VIZ_CONFIG["tick_size"])
    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)
    logger.info("Entity bar chart saved: %s", output_path)
    return output_path
