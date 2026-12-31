"""Topic and co-occurrence visualizations."""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np

from template_literature_meta_analysis.visualization.style import VIZ_CONFIG

logger = logging.getLogger(__name__)


def plot_topic_term_bars(topics: list[dict], output_path: Path) -> Path:
    """Process plot topic term bars."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    n_topics = len(topics)
    if n_topics == 0:
        fig, ax = plt.subplots(figsize=VIZ_CONFIG["figure_size"], dpi=VIZ_CONFIG["dpi"])
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    ncols = min(n_topics, 2)
    nrows = (n_topics + ncols - 1) // ncols
    fig, axes = plt.subplots(
        nrows, ncols, squeeze=False, sharex=True, figsize=(5.5 * ncols, 4.4 * nrows), dpi=VIZ_CONFIG["dpi"],
    )
    axes[0, 0].xaxis.set_major_locator(MaxNLocator(nbins=3))
    palette = VIZ_CONFIG["palette"]

    for idx, topic in enumerate(topics):
        row, col = divmod(idx, ncols)
        ax = axes[row, col]
        words = topic.get("top_words", [])[:10][::-1]
        weights = topic.get("weights", [])[:10][::-1]
        if not words:
            ax.set_axis_off()
            continue
        ax.barh(
            range(len(words)),
            weights,
            color=palette[idx % len(palette)],
            edgecolor="white",
            linewidth=0.3,
        )
        ax.set_yticks(range(len(words)))
        ax.set_yticklabels(words, fontsize=max(VIZ_CONFIG["font_size"] - 2, 16))
        ax.set_title(
            f"Topic {topic.get('topic_id', idx)}",
            fontsize=VIZ_CONFIG["font_size"],
            fontweight="bold",
        )
        ax.tick_params(axis="x", labelbottom=True, labelsize=max(16, VIZ_CONFIG["tick_size"]))
        ax.set_axisbelow(True)
        ax.grid(axis="x", alpha=VIZ_CONFIG["grid_alpha"])

    for idx in range(n_topics, nrows * ncols):
        row, col = divmod(idx, ncols)
        axes[row, col].set_axis_off()

    fig.suptitle(
        "NMF terms · shared weight scale",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
    )
    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)
    return output_path


def plot_cooccurrence_matrix(
    documents: list[list[str]],
    output_path: Path,
    *,
    n_terms: int = 30,
) -> Path:
    """Process plot cooccurrence matrix."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 10), dpi=VIZ_CONFIG["dpi"])
    if not documents:
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    term_doc_freq: dict[str, int] = {}
    for tokens in documents:
        for token in sorted(set(tokens)):
            term_doc_freq[token] = term_doc_freq.get(token, 0) + 1

    top_terms = sorted(term_doc_freq, key=lambda t: (-term_doc_freq[t], t))[:n_terms]
    term_idx = {t: i for i, t in enumerate(top_terms)}
    n = len(top_terms)
    if n < 2:
        ax.set_axis_off()
        fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
        plt.close(fig)
        return output_path

    cooc = np.zeros((n, n), dtype=np.float64)
    for tokens in documents:
        present = sorted((t for t in set(tokens) if t in term_idx), key=term_idx.__getitem__)
        for i_term in range(len(present)):
            for j_term in range(i_term + 1, len(present)):
                a, b = term_idx[present[i_term]], term_idx[present[j_term]]
                cooc[a, b] += 1
                cooc[b, a] += 1

    np.fill_diagonal(cooc, 0.0)
    max_val = cooc.max()
    if max_val > 0:
        cooc /= max_val

    im = ax.imshow(cooc, cmap="Blues", interpolation="nearest", vmin=0, vmax=1)
    # Index the columns by the matching row labels instead of repeating 30 angled terms.
    tick_size = max(VIZ_CONFIG["font_size"] - 2, 16)
    ax.set_xticks(range(n), labels=range(1, n + 1), fontsize=tick_size, rotation=90)
    ax.set_yticks(range(n), labels=[f"{i}  {term}" for i, term in enumerate(top_terms, 1)], fontsize=tick_size)
    ax.set_title(
        "Term Co-occurrence Matrix",
        fontsize=VIZ_CONFIG["title_size"],
        fontweight="bold",
    )
    scale = "Joint document count / largest pair count" if max_val else "No co-occurrences"
    fig.colorbar(im, ax=ax, label=scale, shrink=0.8)
    plt.tight_layout()
    fig.savefig(output_path, dpi=VIZ_CONFIG["dpi"], bbox_inches="tight")
    plt.close(fig)
    return output_path
