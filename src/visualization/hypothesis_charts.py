"""Hypothesis scoring visualizations.

Provides dashboard bar charts and evidence timeline plots for
tracking hypothesis support/contradiction across the
literature.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.ticker import MaxNLocator

from template_literature_meta_analysis.visualization.style import VIZ_CONFIG, HYPOTHESIS_NAMES


def _format_hypothesis_label(key: str) -> str:
    """Convert hypothesis key to readable label using HYPOTHESIS_NAMES."""
    # Scorer IDs can contain underscores; consult the full configured ID first.
    upper = key.upper()
    for candidate in (key, upper, upper.split("_", 1)[0]):
        if candidate in HYPOTHESIS_NAMES:
            name = HYPOTHESIS_NAMES[candidate]
            return f"{candidate}: {name}" if candidate.startswith("H") and candidate[1:].isdigit() else name
    # Fallback to title-casing the raw key
    return key.replace("_", " ").title()


def _value_column(ax: Axes, labels: list[str]) -> None:
    """Keep one row per bar, with the entire text column beyond the grid and frame."""
    for row, label in enumerate(labels):
        ax.annotate(
            label, (1, row), xycoords=ax.get_yaxis_transform(),
            xytext=(8, 0), textcoords="offset points", annotation_clip=False,
            ha="left", va="center", color="black", fontsize=max(16, VIZ_CONFIG["font_size"] - 2),
        )


def plot_hypothesis_dashboard(
    scores: dict[str, float],
    output_path: Path,
) -> Path:
    """Horizontal bar chart of hypothesis scores in the range [-1, 1].

    Bars are colored green for positive scores (evidence supports
    the hypothesis) and red for negative scores (evidence contradicts).
    A vertical line at x=0 marks the neutral boundary.

    Args:
        scores: Mapping of hypothesis name/id to score in [-1, 1].
        output_path: File path to save the figure.

    Returns:
        The output_path after saving.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not scores:
        fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])
        ax.text(0.5, 0.5, "No hypothesis scores available", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    # Sort hypotheses by score so the highest is at the top of the chart
    sorted_pairs = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    hypotheses = [p[0] for p in sorted_pairs]
    values = [p[1] for p in sorted_pairs]

    # Color: green for positive, red for negative
    colors = ["#009E73" if v >= 0 else "#D55E00" for v in values]

    fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])

    y_positions = range(len(hypotheses))
    ax.barh(y_positions, values, color=colors, edgecolor="white", linewidth=0.5, height=0.6)

    ax.set_yticks(list(y_positions))
    ax.set_yticklabels(
        [_format_hypothesis_label(h) for h in hypotheses],
        fontsize=max(VIZ_CONFIG["font_size"] - 1, 16),
    )

    _value_column(ax, [f"{value:+.2f}" for value in values])

    # Neutral line
    ax.axvline(x=0, color="black", linewidth=1.0, linestyle="-")

    ax.set_xticks([-1, -0.5, 0, 0.5, 1])
    ax.set_xlim(-1.04, 1.04)
    ax.set_xlabel("Evidence Score", fontsize=VIZ_CONFIG["font_size"])
    ax.set_title(
        f"Evidence scores · hypotheses shown = {len(scores)}",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
    )
    ax.set_axisbelow(True)
    ax.grid(axis="x", alpha=VIZ_CONFIG["grid_alpha"])
    ax.invert_yaxis()

    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)

    return output_path


def plot_evidence_timeline(
    yearly_scores: dict[str, dict[int, float]],
    output_path: Path,
) -> Path:
    """Line chart showing hypothesis score evolution over time.

    Separate rows keep coincident and single observations visible.
    A horizontal dashed line at y=0 marks the neutral boundary.

    Args:
        yearly_scores: Mapping of hypothesis name/id to a dict
            of year -> score.
        output_path: File path to save the figure.

    Returns:
        The output_path after saving.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    series = [(key, data) for key, data in yearly_scores.items() if data]
    if not series:
        fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])
        ax.text(0.5, 0.5, "No temporal evidence data", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    width, height = VIZ_CONFIG["figure_size"]
    fig, axes = plt.subplots(
        len(series), 1, sharex=True, squeeze=False,
        figsize=(width, max(height, 2.1 * len(series))), dpi=VIZ_CONFIG["dpi"],
    )
    for ax, (hypothesis, year_data) in zip(axes[:, 0], series, strict=True):
        years = sorted(year_data)
        ax.plot(
            years, [year_data[y] for y in years], color=VIZ_CONFIG["palette"][0],
            linewidth=2, marker="o", markersize=7, zorder=3,
        )
        ax.axhline(0, color="black", linewidth=1, linestyle="--")
        ax.set_yticks([-1, 0, 1])
        ax.set_ylim(-1.3, 1.3)
        ax.set_title(_format_hypothesis_label(hypothesis), loc="left", fontsize=16)
    axes[-1, 0].xaxis.set_major_locator(MaxNLocator(integer=True))
    axes[-1, 0].set_xlabel("Publication year", fontsize=VIZ_CONFIG["font_size"])
    fig.suptitle("Cumulative evidence scores", fontsize=VIZ_CONFIG["title_size"], fontweight="bold")

    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)

    return output_path


def plot_assertion_type_breakdown(
    assertion_counts: dict[str, dict[str, int]],
    output_path: Path,
) -> Path:
    """Stacked bar chart of assertion types (supports/contradicts/neutral) per hypothesis.

    Args:
        assertion_counts: Mapping of hypothesis_id to a dict with keys
            'supports', 'contradicts', 'neutral' and integer count values.
        output_path: File path to save the figure.

    Returns:
        The output_path after saving.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])

    if not assertion_counts:
        ax.text(0.5, 0.5, "No assertion data", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    hypotheses = list(assertion_counts.keys())
    supports = [assertion_counts[h].get("supports", 0) for h in hypotheses]
    contradicts = [assertion_counts[h].get("contradicts", 0) for h in hypotheses]
    neutrals = [assertion_counts[h].get("neutral", 0) for h in hypotheses]

    y_pos = range(len(hypotheses))
    bar_height = 0.6

    # Stacked horizontal bars
    ax.barh(y_pos, supports, height=bar_height, color="#009E73", label="Supports", edgecolor="white", linewidth=0.5)
    ax.barh(
        y_pos,
        contradicts,
        height=bar_height,
        left=supports,
        color="#D55E00",
        label="Contradicts",
        edgecolor="white",
        linewidth=0.5,
    )
    left_offset = [s + c for s, c in zip(supports, contradicts)]
    ax.barh(
        y_pos,
        neutrals,
        height=bar_height,
        left=left_offset,
        color="#56B4E9",
        label="Neutral",
        edgecolor="white",
        linewidth=0.5,
    )

    ax.set_yticks(list(y_pos))
    ax.set_yticklabels(
        [_format_hypothesis_label(h) for h in hypotheses],
        fontsize=max(VIZ_CONFIG["font_size"] - 2, 16),
    )

    ax.set_xlabel("Number of Assertions", fontsize=VIZ_CONFIG["font_size"])
    ax.set_title(
        "Assertion Type Breakdown by Hypothesis",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
    )
    fig.legend(
        loc="upper center", bbox_to_anchor=(0.5, 0), ncol=3, frameon=False,
        fontsize=max(VIZ_CONFIG["font_size"] - 2, 16),
    )
    ax.set_axisbelow(True)
    ax.grid(axis="x", alpha=VIZ_CONFIG["grid_alpha"])
    ax.invert_yaxis()

    labels = []
    for sup, con, neutral in zip(supports, contradicts, neutrals, strict=True):
        total = sup + con + neutral
        labels.append(f"{total} ({sup / total:.0%} support)" if total else "0")
    _value_column(ax, labels)

    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)

    return output_path


def plot_assertion_summary(
    total_assertions: int,
    type_counts: dict[str, int],
    hypothesis_counts: dict[str, int],
    output_path: Path,
) -> Path:
    """Show assertion type counts and shares above per-hypothesis counts.

    Args:
        total_assertions: Total number of assertions extracted.
        type_counts: Mapping of assertion_type ('supports', 'contradicts',
            'neutral') to count.
        hypothesis_counts: Mapping of hypothesis_id to total assertion count.
        output_path: File path to save the figure.

    Returns:
        The output_path after saving.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(11, 9), height_ratios=(3, max(3, len(hypothesis_counts))), dpi=VIZ_CONFIG["dpi"],
    )
    if type_counts and total_assertions > 0:
        types = ("supports", "contradicts", "neutral")
        sizes = [type_counts.get(key, 0) for key in types]
        ax1.barh([key.title() for key in types], sizes, height=0.6, color=["#009E73", "#D55E00", "#56B4E9"])
        _value_column(ax1, [f"{count} ({count / total_assertions:.1%})" for count in sizes])
        ax1.invert_yaxis()
        ax1.set_title(
            f"Assertion Types (N={total_assertions:,})",
            fontsize=VIZ_CONFIG["title_size"], fontweight="bold",
        )
    else:
        ax1.text(0.5, 0.5, "No assertions", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        ax1.set_axis_off()

    if hypothesis_counts:
        hyps = list(hypothesis_counts.keys())
        counts = list(hypothesis_counts.values())
        colors_bar = [VIZ_CONFIG["palette"][i % len(VIZ_CONFIG["palette"])] for i in range(len(hyps))]

        y_pos = range(len(hyps))
        ax2.barh(y_pos, counts, color=colors_bar, edgecolor="white", linewidth=0.5, height=0.6)
        _value_column(ax2, [str(count) for count in counts])

        ax2.set_yticks(list(y_pos))
        ax2.set_yticklabels(
            [_format_hypothesis_label(h) for h in hyps],
            fontsize=max(VIZ_CONFIG["font_size"] - 2, 16),
        )
        ax2.set_xlabel("Assertions", fontsize=VIZ_CONFIG["font_size"])
        ax2.set_title(
            "Assertions per Hypothesis",
            fontsize=VIZ_CONFIG["title_size"],
            fontweight="bold",
        )
        ax2.grid(axis="x", alpha=VIZ_CONFIG["grid_alpha"])
        ax2.invert_yaxis()
    else:
        ax2.text(0.5, 0.5, "No hypothesis data", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        ax2.set_axis_off()

    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)

    return output_path
