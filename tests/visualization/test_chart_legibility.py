"""Regression checks on the actual chart exports, in SVG points."""

from itertools import combinations
from math import dist
from pathlib import Path
import re

from defusedxml import ElementTree
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pytest

from template_literature_meta_analysis.visualization import (
    plot_assertion_summary,
    plot_assertion_type_breakdown,
    plot_citation_network,
    plot_cooccurrence_matrix,
    plot_degree_distribution,
    plot_evidence_timeline,
    plot_growth_curve,
    plot_hypothesis_dashboard,
    plot_pca_embeddings,
    plot_subfield_timeline,
    plot_topic_term_bars,
)
from template_literature_meta_analysis.visualization.advanced.word_cloud import _pack_terms
from template_literature_meta_analysis.visualization.descriptive_plots import (
    plot_author_productivity,
    plot_citation_distribution,
    plot_entity_bar_chart,
    plot_similarity_heatmap,
    plot_top_venues,
)
from template_literature_meta_analysis.visualization.style import apply_visual_style

_NS = "{http://www.w3.org/2000/svg}"


@pytest.fixture(autouse=True)
def _svg_text():
    with matplotlib.rc_context({"svg.fonttype": "none"}):
        apply_visual_style()
        yield


def _read(path: Path):
    root = ElementTree.parse(path)
    frames = []
    for rect in root.findall(f".//{_NS}clipPath/{_NS}rect"):
        x, y, width, height = (float(rect.attrib[k]) for k in ("x", "y", "width", "height"))
        frames.append((x + width, y, y + height))
    texts = [" ".join("".join(t.itertext()).split()) for t in root.iter(_NS + "text")]
    return root, sorted(set(frames), key=lambda frame: frame[1]), texts


def _point(root, label):
    (item,) = [t for t in root.iter(_NS + "text") if " ".join("".join(t.itertext()).split()) == label]
    if "x" in item.attrib:
        return float(item.attrib["x"]), float(item.attrib["y"])
    # Some SVG backends position individual lines of a title by translation.
    translation = re.search(r"translate\(([-\d.]+)[ ,]+([-\d.]+)\)", item.attrib["transform"])
    assert translation is not None
    return float(translation[1]), float(translation[2])


def test_peak_and_total_are_clear_of_the_data(tmp_path: Path) -> None:
    bands = {"clinical_sleep": {2024: 89, 2025: 146, 2026: 92}, "neuroscience": {2025: 1}}
    root, frames, text = _read(plot_subfield_timeline(bands, tmp_path / "timeline.svg"))
    _, top, bottom = frames[0]
    assert _point(root, next(t for t in text if "N = 328" in t))[1] < top
    assert _point(root, "Neuroscience")[1] > bottom

    annual = {2024: 89, 2025: 147, 2026: 92}
    cumulative = {2024: 89, 2025: 236, 2026: 328}
    root, frames, text = _read(plot_growth_curve(annual, cumulative, tmp_path / "growth.svg"))
    _, top, bottom = frames[0]
    assert _point(root, next(t for t in text if "Peak 2025 (147 papers)" in t))[1] < top
    assert _point(root, "Median year 2025")[1] > bottom


def test_count_ink_clears_the_top_spine(tmp_path: Path) -> None:
    counts = {"histogram": {"0": 1253, "1–5": 811, "6+": 170}, "n": 2234}
    root, frames, _ = _read(plot_citation_distribution(counts, tmp_path / "counts.svg"))
    _, top, bottom = frames[0]
    for label in ("1253", "811", "170"):
        # SVG y is the baseline. Require room for a full 16-point numeral above it.
        assert top + 16 < _point(root, label)[1] < bottom


def test_values_use_a_column_beyond_the_grid(tmp_path: Path) -> None:
    scores = {"A": 1.0, "B": -1.0, "C": 0.0}
    rows = {"A": {"supports": 8, "neutral": 24}, "B": {"supports": 17, "neutral": 26}}
    summary = plot_assertion_summary(
        127, {"supports": 85, "contradicts": 4, "neutral": 38}, {"A": 43, "B": 84}, tmp_path / "types.svg"
    )
    for path, labels in (
        (plot_hypothesis_dashboard(scores, tmp_path / "scores.svg"), ["+1.00", "-1.00", "+0.00"]),
        (plot_assertion_type_breakdown(rows, tmp_path / "rows.svg"), ["32 (25% support)", "43 (40% support)"]),
        (summary, ["4 (3.1%)", "43"]),
    ):
        root, frames, _ = _read(path)
        for label in labels:
            x, y = _point(root, label)
            (right,) = [edge for edge, top, bottom in frames if top < y < bottom]
            assert x > right + 5, label


def test_coincident_isolated_scores_have_separate_panels(tmp_path: Path) -> None:
    series = {"A": {1994: 1, 2002: 0.5}, "B": {1994: 1}, "C": {}}
    _, frames, _ = _read(plot_evidence_timeline(series, tmp_path / "series.svg"))
    assert len(frames) == 2
    assert frames[0][2] < frames[1][1]


def test_loading_labels_are_separate_from_points_and_each_other(tmp_path: Path) -> None:
    matrix = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 1]], dtype=float)
    terms = ["modafinil", "cognitive", "neurophysiology"]
    labels = ["clinical_sleep", "cognition", "unclassified", "cognition"]
    root, frames, text = _read(plot_pca_embeddings(matrix, labels, terms, tmp_path / "pca.svg"))
    right, top, bottom = frames[0]
    assert "PCA of TF-IDF vectors (N = 4)" in text
    points = [_point(root, term) for term in terms]
    assert all(x > right + 5 and top < y < bottom for x, y in points)
    assert all(abs(a[1] - b[1]) > 24 for a, b in combinations(points, 2))
    assert _point(root, "Unclassified")[1] > bottom


def test_graph_selection_and_display_use_distinct_degrees(tmp_path: Path) -> None:
    # A wins in the input. B wins in the induced graph. C precedes 00 at the cutoff tie.
    a, b, c = (f"doi:10.5555/long-shared-paper-identifier-{suffix}" for suffix in "ABC")
    graph = nx.DiGraph()
    graph.add_nodes_from([a, b, c, "00", "x", "y", "z"])
    graph.add_edges_from([("x", a), ("y", a), ("z", a), (a, b), (c, b), (b, c), ("x", "00")])
    nx.set_node_attributes(graph, 9, "community")
    nx.set_node_attributes(graph, {a: 2, b: 2, c: 7}, "community")
    original = graph.copy()
    root, _, text = _read(plot_citation_network(graph, tmp_path / "graph.svg", max_nodes=3))
    assert nx.utils.graphs_equal(graph, original)
    assert "Input graph · 7 nodes · 7 directed edges" in text
    assert "Shown · 3 nodes · 3 internal edges" in text
    assert "Community ID (nodes shown) · 2 of 3 communities shown" in text
    assert "2 (2)" in text and "7 (1)" in text
    assert {f"1 (2) {b}", f"2 (1) {c}", f"3 (0) {a}"} <= set(text)
    positions = [_point(root, str(i)) for i in range(1, 4)]
    assert all(dist(p, q) > 25 for p, q in combinations(positions, 2))
    repeat, _, _ = _read(plot_citation_network(graph, tmp_path / "repeat.svg", max_nodes=3))
    assert positions == [_point(repeat, str(i)) for i in range(1, 4)]


@pytest.mark.parametrize("sources", [1, 20, 21, 25])
def test_histogram_zero_scope_and_full_statistics(tmp_path: Path, sources: int) -> None:
    graph = nx.DiGraph((str(i), "hub") for i in range(sources))
    root, _, text = _read(plot_degree_distribution(graph, tmp_path / "degree.svg"))
    assert f"Input graph · {sources + 1} papers · {sources} zero · 1 positive" in text
    median = "0.5" if sources == 1 else "0"
    assert f"All in-degrees · mean {sources / (sources + 1):.2f} · median {median}" in text
    if sources > 20:
        assert "Positive in-degree only (log scale)" in text
        assert "Papers per log-spaced bin (log scale)" in text
    else:
        assert "In-degree including zero (linear scale)" in text
    assert not any(g.get("id", "").startswith("legend_") for g in root.iter(_NS + "g"))


def test_directed_pair_key_preserves_shared_prefixes(tmp_path: Path) -> None:
    a, b = "doi:10.5555/common-prefix-A", "doi:10.5555/common-prefix-B"
    pairs = [{"paper_a": p, "paper_b": q, "similarity": 0.95} for p, q in [(a, b), (b, a)]]
    _, _, text = _read(plot_similarity_heatmap(pairs, tmp_path / "neighbors.svg"))
    assert {f"01 {a}", f"02 {b}", "01 → 02", "02 → 01"} <= set(text)


def test_unequal_topic_weights_use_identical_ticks_across_rows(tmp_path: Path) -> None:
    topics = [{"top_words": ["high", "low"], "weights": [peak, 0.5]} for peak in (1, 5, 30)]
    root, frames, _ = _read(plot_topic_term_bars(topics, tmp_path / "topic.svg"))
    labels = []
    for group in root.iter(_NS + "g"):
        ticks = [g for g in group.findall(_NS + "g") if g.get("id", "").startswith("xtick_")]
        if ticks:
            labels.append(tuple(t.text for tick in ticks for t in tick.iter(_NS + "text")))
    assert len(frames) == len(labels) == 3
    assert len(labels[0]) >= 2 and len(set(labels)) == 1


def test_smallest_cloud_term_has_contrast_on_white() -> None:
    fig, ax = plt.subplots(figsize=(8, 5))
    try:
        _pack_terms(ax, fig, {"signal": 1, "mice": 0.1}, max_words=2)
        assert len(ax.texts) == 2
        for label in ax.texts:
            rgb = np.asarray(matplotlib.colors.to_rgb(label.get_color()))
            linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
            luminance = linear @ [0.2126, 0.7152, 0.0722]
            assert 1.05 / (luminance + 0.05) >= 4.5
    finally:
        plt.close(fig)


def test_display_labels_filter_before_limits_and_preserve_variants(tmp_path: Path) -> None:
    names = [["&NA;", 9], ["  ", 8], [" &NA; ", 7], ["Miles A", 4], ["A Miles", 3], ["Last", 2]]
    _, _, text = _read(plot_author_productivity(names, tmp_path / "names.svg", top_n=2))
    assert {"Miles A", "A Miles"} <= set(text)
    assert "Last" not in text and all("&NA;" not in label for label in text)
    venues = {"counts_by_venue": {" ": 10, "&NA;": 9, "SLEEP": 8, "Sleep": 7, "Other": 1}}
    _, _, text = _read(plot_top_venues(venues, tmp_path / "venues.svg", top_n=2))
    assert {"SLEEP", "Sleep"} <= set(text)
    assert "Other" not in text and all("&NA;" not in label for label in text)
    _, _, text = _read(plot_entity_bar_chart({"RESULTS": 3}, tmp_path / "mentions.svg"))
    assert {"RESULTS", "Mentions"} <= set(text)


def test_no_name_left_after_missing_labels_are_excluded(tmp_path: Path) -> None:
    _, _, text = _read(plot_author_productivity([["&NA;", 1]], tmp_path / "empty.svg"))
    assert "No author data available" in text
    _, _, text = _read(plot_top_venues({"counts_by_venue": {" ": 1}}, tmp_path / "blank.svg"))
    assert "No venue data available" in text


def test_cooccurrence_key_uses_document_frequency_and_ties_by_term(tmp_path: Path) -> None:
    tokens = [["zeta", "zeta", "atlas"], ["bravo", "atlas"], ["bravo"]]
    _, _, text = _read(plot_cooccurrence_matrix(tokens, tmp_path / "cooccurrence.svg"))
    assert {"1 atlas", "2 bravo", "3 zeta", "Joint document count / largest pair count"} <= set(text)


@pytest.mark.parametrize("partial", [True, False])
def test_incomplete_or_oversized_community_key_is_suppressed(tmp_path: Path, partial: bool) -> None:
    graph = nx.path_graph([f"paper-{i}" for i in range(9)], create_using=nx.DiGraph)
    groups = {"paper-0": 1} if partial else {node: i for i, node in enumerate(graph)}
    nx.set_node_attributes(graph, groups, "community")
    root, _, text = _read(plot_citation_network(graph, tmp_path / "neutral.svg"))
    assert not any("Community ID" in label for label in text)
    assert not any(group.get("id", "").startswith("legend_") for group in root.iter(_NS + "g"))


def test_even_median_keeps_fraction_and_zero_baseline_does_not_invent_growth(tmp_path: Path) -> None:
    annual = {2023: 0, 2024: 1, 2025: 1}
    cumulative = {2023: 0, 2024: 1, 2025: 2}
    _, _, text = _read(plot_growth_curve(annual, cumulative, tmp_path / "fraction.svg"))
    assert "Median year 2024.5" in text
    assert not any("CAGR" in line for line in text)
