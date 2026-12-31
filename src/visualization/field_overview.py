"""Field overview visualizations for the literature meta-analysis.

Provides summary bar charts and pie charts showing the distribution
of publications across the configured subfields.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.axes import Axes

from template_literature_meta_analysis.visualization.style import VIZ_CONFIG, SUBFIELD_NAMES


def _format_subfield_label(sf: str) -> str:
    """Standardize subfield label using SUBFIELD_NAMES."""
    return str(SUBFIELD_NAMES.get(sf, sf.replace("_", " ").title()))


def _percentage_color(rgba: tuple[float, float, float, float]) -> str:
    """Choose the higher WCAG contrast ratio on each opaque wedge."""

    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue, _ = rgba
    luminance = 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)
    black_contrast = (luminance + 0.05) / 0.05
    white_contrast = 1.05 / (luminance + 0.05)
    return "black" if black_contrast >= white_contrast else "white"


def plot_field_summary(
    total_papers: int,
    subfield_counts: dict[str, int],
    output_path: Path,
) -> Path:
    """Create a summary bar chart of papers per subfield.

    Bars are colored using the subfield_colors from VIZ_CONFIG.
    The total paper count is displayed in the title.

    Args:
        total_papers: Total number of papers in the corpus.
        subfield_counts: Mapping of subfield name to paper count.
        output_path: File path to save the figure.

    Returns:
        The output_path after saving.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])
    try:
        _draw_field_summary(ax, total_papers, subfield_counts)
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    finally:
        plt.close(fig)
    return output_path


def _draw_field_summary(ax: Axes, total_papers: int, subfield_counts: dict[str, int]) -> None:
    """Lay out the bars and their count labels on a single set of axes."""
    if not subfield_counts:
        ax.text(0.5, 0.5, "No data available", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        ax.set_axis_off()
        return

    subfields = list(subfield_counts.keys())
    counts = list(subfield_counts.values())
    colors = [VIZ_CONFIG["subfield_colors"].get(sf, VIZ_CONFIG["palette"][0]) for sf in subfields]
    bars = ax.barh(
        [_format_subfield_label(sf) for sf in subfields],
        counts,
        color=colors,
        edgecolor="white",
        linewidth=0.5,
    )
    ax.set_xlabel("Number of Papers", fontsize=VIZ_CONFIG["font_size"])
    ax.set_title(
        f"Literature by Subfield (N={total_papers})",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
    )
    ax.tick_params(labelsize=max(16, VIZ_CONFIG["tick_size"]))
    ax.set_axisbelow(True)
    ax.grid(axis="x", alpha=VIZ_CONFIG["grid_alpha"])
    ax.invert_yaxis()

    # Settle the axes before measuring labels so overhang cannot shrink the plot.
    fig = ax.figure
    fig.tight_layout()
    gap = 6  # points
    labels = ax.bar_label(
        bars,
        labels=[f"{n} ({100 * n / total_papers if total_papers else 0:.1f}%)" for n in counts],
        padding=gap,
        annotation_clip=False,
        fontsize=max(16, VIZ_CONFIG["font_size"] - 1),
        color="black",
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": 1.0, "boxstyle": "square,pad=0.16"},
    )
    fig.draw_without_rendering()
    renderer = fig.canvas.get_renderer()
    # The label offset and padded box occupy a fixed number of display pixels.
    reserve = max(
        label.get_bbox_patch().get_window_extent(renderer).x1 - bar.get_window_extent(renderer).x1
        for bar, label in zip(bars, labels, strict=True)
    ) + renderer.points_to_pixels(gap)
    if 2 * reserve > ax.bbox.width:
        # Keep at least half the panel for bars, even on a narrow canvas.
        fig.set_figwidth(fig.get_figwidth() * 2 * reserve / ax.bbox.width)
    ax.set_xlim(0, (max(counts) or 1) / (1 - reserve / ax.bbox.width))


def plot_subfield_distribution(
    subfield_counts: dict[str, int],
    output_path: Path,
) -> Path:
    """Create a pie chart showing proportional distribution of subfields.

    Subfields with fewer than 2% of papers are grouped into an "Other"
    category to keep the chart readable.

    Args:
        subfield_counts: Mapping of subfield name to paper count.
        output_path: File path to save the figure.

    Returns:
        The output_path after saving.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    total = sum(subfield_counts.values())
    if total == 0:
        # Generate an empty figure if no data
        fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])
        ax.text(0.5, 0.5, "No data available", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    # Group small slices into "Other"
    threshold = 0.02 * total
    labels = []
    sizes = []
    colors = []
    other_count = 0

    for sf, count in subfield_counts.items():
        if count >= threshold:
            labels.append(_format_subfield_label(sf))
            sizes.append(count)
            colors.append(VIZ_CONFIG["subfield_colors"].get(sf, VIZ_CONFIG["palette"][0]))
        else:
            other_count += count

    if other_count > 0:
        labels.append("Other")
        sizes.append(other_count)
        colors.append("#999999")

    fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])

    pie_result = ax.pie(
        sizes,
        labels=labels,
        colors=colors,
        autopct="%1.1f%%",
        startangle=140,
        pctdistance=0.80,
        wedgeprops=dict(width=0.45, edgecolor="white", linewidth=1.5),
    )
    wedges, texts, autotexts = cast(tuple[Any, Any, Any], pie_result)

    # Center text for donut
    ax.text(
        0,
        0,
        f"N={total:,}",
        ha="center",
        va="center",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
    )

    for text in texts:
        text.set_fontsize(VIZ_CONFIG["font_size"] - 1)
    for wedge, autotext in zip(wedges, autotexts, strict=True):
        face = wedge.get_facecolor()
        autotext.set_color(_percentage_color(face))
        # A percentage can straddle adjacent wedges. Keep the chosen contrast
        # across the entire label even when Other takes only one percent.
        autotext.set_bbox(
            {"facecolor": face, "edgecolor": "none", "alpha": 1.0, "boxstyle": "square,pad=0.16"}
        )
        autotext.set_fontsize(VIZ_CONFIG["font_size"] - 2)

    ax.set_title(
        "Subfield Distribution",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
    )

    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)

    return output_path
