"""Temporal trend visualizations for the literature corpus.

Provides growth curve plots (annual and cumulative) and stacked area
charts showing subfield evolution over time.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MaxNLocator

from template_literature_meta_analysis.visualization.style import VIZ_CONFIG, SUBFIELD_NAMES


def _format_subfield_label(sf: str) -> str:
    """Standardize subfield label using SUBFIELD_NAMES."""
    return str(SUBFIELD_NAMES.get(sf, sf.replace("_", " ").title()))


def plot_growth_curve(
    year_counts: dict[int, int],
    cumulative: dict[int, int],
    output_path: Path,
    smoothed_annual: dict[int, float] | None = None,
) -> Path:
    """Dual-axis plot: bar chart of annual counts + line of cumulative.

    The left y-axis shows annual publication counts as bars.
    The right y-axis shows cumulative publications as a line.
    An optional smoothed trendline (e.g., moving average) can be drawn.

    Args:
        year_counts: Mapping of year to publication count.
        cumulative: Mapping of year to cumulative count.
        output_path: File path to save the figure.
        smoothed_annual: Optional mapping of year to smoothed count.

    Returns:
        The output_path after saving.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not year_counts:
        fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])
        ax.text(0.5, 0.5, "No temporal data available", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    years = sorted(year_counts.keys())
    annual = [year_counts[y] for y in years]
    cumul = [cumulative.get(y, 0) for y in years]

    fig, ax1 = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])

    # Bar chart for annual counts
    bar_color = VIZ_CONFIG["palette"][0]
    ax1.bar(years, annual, color=bar_color, alpha=0.7, label="Annual Publications")

    # Optional smoothed trendline
    if smoothed_annual:
        smooth_vals = [smoothed_annual.get(y, 0) for y in years]
        trend_color = VIZ_CONFIG["palette"][5]  # Red-orange
        ax1.plot(years, smooth_vals, color=trend_color, linewidth=2.5, linestyle="--", label="Trend (Moving Avg)")

    ax1.set_xlabel("Year", fontsize=VIZ_CONFIG["font_size"])
    ax1.set_ylabel("Annual Publications", color=bar_color, fontsize=VIZ_CONFIG["font_size"])
    ax1.tick_params(axis="y", labelcolor=bar_color)

    # Line chart for cumulative on right axis
    ax2 = ax1.twinx()
    line_color = VIZ_CONFIG["palette"][-1]  # Black on white, including the right scale.
    ax2.plot(years, cumul, color=line_color, linewidth=2.5, marker="o", markersize=5, label="Cumulative")
    ax2.set_ylabel("Cumulative Publications", color=line_color, fontsize=VIZ_CONFIG["font_size"])
    ax2.tick_params(axis="y", labelcolor=line_color)

    # Put all text outside both data layers, even when the peak is an endpoint.
    peak = int(np.argmax(annual))
    summary = f"N = {sum(annual):,}   ·   Peak {years[peak]} ({annual[peak]:,} papers)"

    # Keep the existing annual-volume CAGR in the second title line.
    # IMPORTANT: this MUST match the canonical CAGR in analysis/temporal_analysis.py
    # (annualised growth of yearly publication VOLUME, end-year vs first-year annual
    # count) so the figure and the manuscript's injected {{CAGR_PCT}} agree. Computing
    # it from CUMULATIVE counts here previously produced a different number under the
    # same "CAGR" label — an internal contradiction within the same paper.
    if len(years) >= 2 and annual[0] > 0:
        ratio = annual[-1] / annual[0]
        span = years[-1] - years[0]
        cagr = (ratio ** (1.0 / span) - 1) * 100 if span > 0 else 0
        summary += f"   ·   CAGR = {cagr:.1f}%"
    ax1.set_title(
        f"Publication growth, {years[0]}–{years[-1]}\n{summary}",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
    )

    weighted_years = []
    for year, count in zip(years, annual, strict=True):
        weighted_years.extend([year] * count)
    if weighted_years:
        median_year = float(np.median(weighted_years))
        ax1.axvline(median_year, color="black", linestyle=":", linewidth=1.5, label=f"Median year {median_year:g}")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    fig.legend(
        lines1 + lines2, labels1 + labels2, ncol=2, loc="upper center",
        bbox_to_anchor=(0.5, 0), frameon=False, fontsize=max(VIZ_CONFIG["font_size"] - 2, 16),
    )
    ax1.grid(axis="y", alpha=VIZ_CONFIG["grid_alpha"])

    fig.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)

    return output_path


def timeline_counts(
    groups: dict[str, dict[int, int]], annual: dict[int, int] | None = None
) -> tuple[list[int], np.ndarray]:
    """Fill the whole calendar and, when supplied, reconcile each dated total."""
    observed = {year for counts in groups.values() for year in counts}
    if any(type(year) is not int or not 1 <= year <= 9999 for year in observed):
        raise ValueError("Invalid calendar year")
    if any(type(count) is not int or count < 0 for counts in groups.values() for count in counts.values()):
        raise ValueError("Invalid timeline count")
    years = list(range(min(observed), max(observed) + 1)) if observed else []
    rows = [[counts.get(year, 0) for year in years] for counts in groups.values()]
    totals = dict(zip(years, map(sum, zip(*rows, strict=True)), strict=True))
    if annual is not None and (
        any(type(value) is not int or value < 0 for value in annual.values()) or annual != totals
    ):
        raise ValueError("Subfield timeline differs from annual counts")
    return years, np.array(rows, dtype=float).reshape(len(groups), len(years))


def plot_subfield_timeline(
    subfield_year_counts: dict[str, dict[int, int]],
    output_path: Path,
) -> Path:
    """Stacked area chart showing subfield growth over time.

    Each subfield is a colored band stacked on top of the others,
    so the total height at any year equals the total publication count.

    Args:
        subfield_year_counts: Mapping of subfield name to a dict
            of year -> count.
        output_path: File path to save the figure.

    Returns:
        The output_path after saving.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    years, data = timeline_counts(subfield_year_counts)
    if not years:
        fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])
        ax.text(0.5, 0.5, "No temporal data", ha="center", va="center", fontsize=VIZ_CONFIG["font_size"])
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    subfields = list(subfield_year_counts)
    colors = [
        VIZ_CONFIG["subfield_colors"].get(sf, VIZ_CONFIG["palette"][i % len(VIZ_CONFIG["palette"])])
        for i, sf in enumerate(subfields)
    ]

    fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])

    # Each band spans a whole calendar bin, including isolated single-year data.
    boundaries = np.arange(years[0], years[-1] + 2) - 0.5
    ax.stackplot(
        boundaries,
        np.column_stack((data, data[:, -1])),
        step="post",
        labels=[_format_subfield_label(sf) for sf in subfields],
        colors=colors,
        alpha=0.85,
    )

    ax.set_xlim(boundaries[0], boundaries[-1])
    if len(years) <= 8:
        ax.set_xticks(years)
    else:
        ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=8))
    ax.set_xlabel("Year", fontsize=VIZ_CONFIG["font_size"])
    ax.set_ylabel("Number of Papers", fontsize=VIZ_CONFIG["font_size"])
    ax.set_title(
        f"Subfield Growth Over Time (N = {int(data.sum()):,})",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
    )
    fig.legend(
        loc="upper center", bbox_to_anchor=(0.5, 0), ncol=3, frameon=False,
        fontsize=max(VIZ_CONFIG["font_size"] - 2, 16),
    )
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=VIZ_CONFIG["grid_alpha"])

    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)

    return output_path
