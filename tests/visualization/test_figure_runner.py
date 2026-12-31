"""Tests for visualization.figure_runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import sys
from pathlib import Path

import networkx as nx
import pytest

from template_literature_meta_analysis.reporting import graph_sha256
from template_literature_meta_analysis.visualization.figure_runner import (
    FIGURE_ALT_TEXT,
    FIGURE_CAPTIONS,
    _draw_figures,
    _figure_workspace,
    generate_all_figures,
)

TEMPLATE_ROOT = Path(__file__).resolve().parents[4]
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _ensure_template_on_path() -> bool:
    root = str(TEMPLATE_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        import infrastructure.documentation.figure_manager  # noqa: F401
    except ImportError:
        return False
    return True


def _write_full_analysis_inputs(input_dir: Path) -> None:
    input_dir.mkdir(parents=True, exist_ok=True)
    with open(input_dir / "subfield_classification.json", "w", encoding="utf-8") as handle:
        json.dump({"A1_formal": 5, "B_tools": 3}, handle)
    with open(input_dir / "temporal_analysis.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "year_counts": {"2020": 3, "2021": 5},
                "cumulative": {"2020": 3, "2021": 8},
                "smoothed_annual": {"2020": 3.0, "2021": 4.0},
            },
            handle,
        )
    with open(input_dir / "subfield_timeline.json", "w", encoding="utf-8") as handle:
        json.dump({"A1_formal": {"2020": 2, "2021": 3}, "B_tools": {"2020": 1, "2021": 2}}, handle)
    with open(input_dir / "hypothesis_scores.json", "w", encoding="utf-8") as handle:
        json.dump({"PRIMARY_EFFICACY": 0.5, "SCALABILITY": 0.3}, handle)
    with open(input_dir / "hypothesis_trends.json", "w", encoding="utf-8") as handle:
        json.dump({"PRIMARY_EFFICACY": {"2019": 0.1, "2020": 0.4}}, handle)
    with open(input_dir / "topics.json", "w", encoding="utf-8") as handle:
        json.dump(
            [
                {
                    "top_words": ["inference", "energy"],
                    "weights": [0.8, 0.6],
                }
            ],
            handle,
        )
    with open(input_dir / "tfidf_data.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "matrix": [[0.5, 0.2], [0.1, 0.9], [0.8, 0.3]],
                "feature_names": ["inference", "energy"],
                "labels": ["A1_formal", "B_tools", "unclassified"],
                "doc_tokens": [["inference", "energy"], ["energy", "model"], ["inference", "energy"]],
            },
            handle,
        )
    with open(input_dir / "assertion_summary.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "total_assertions": 4,
                "type_counts": {"supports": 3, "contradicts": 1},
                "per_hypothesis": {
                    "PRIMARY_EFFICACY": {"supports": 2, "contradicts": 1},
                    "SCALABILITY": {"supports": 1},
                },
            },
            handle,
        )
    graph = nx.DiGraph()
    graph.add_edge("paper_a", "paper_b")
    nx.write_gml(graph, input_dir / "citation_graph.gml")
    with open(input_dir / "citation_network.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "num_nodes": 2,
                "num_edges": 1,
                "graph_sha256": graph_sha256(graph),
                "top_pagerank": {"paper_a": 0.6, "paper_b": 0.4},
            },
            handle,
        )
    stats = {
        "citation_distribution": {"histogram": {"0": 1, "1-9": 1}, "n": 2, "total_citations": 1, "gini": 0.5},
        "descriptive_stats": {"counts_by_venue": {"Journal": 2}},
        "author_productivity": [["&NA;", 2], ["Alex", 1]],
    }
    (input_dir / "descriptive_stats.json").write_text(json.dumps(stats), encoding="utf-8")
    (input_dir / "entities.json").write_text(json.dumps({"RESULTS": 2}), encoding="utf-8")
    pair = {"paper_a": "paper_a", "paper_b": "paper_b", "similarity": 0.85}
    (input_dir / "embedding_analysis.json").write_text(json.dumps({"top_similar_pairs": [pair]}), encoding="utf-8")


def test_generate_all_figures_minimal(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()
    with open(input_dir / "subfield_classification.json", "w", encoding="utf-8") as handle:
        json.dump({"A1_formal": 5, "B_tools": 3}, handle)
    with open(input_dir / "temporal_analysis.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "year_counts": {"2020": 3, "2021": 5},
                "cumulative": {"2020": 3, "2021": 8},
                "smoothed_annual": {"2020": 3.0, "2021": 4.0},
            },
            handle,
        )
    with open(input_dir / "hypothesis_scores.json", "w", encoding="utf-8") as handle:
        json.dump({"PRIMARY_EFFICACY": 0.5}, handle)

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    (manuscript / "config.yaml").write_text(
        "project_config:\n  hypothesis_definitions:\n    H1:\n      id: PRIMARY_EFFICACY\n      name: Selected Project Claim\n",
        encoding="utf-8",
    )
    args.project_root = tmp_path
    from template_literature_meta_analysis.visualization import style

    old_hypotheses = dict(style.HYPOTHESIS_NAMES)
    try:
        paths = generate_all_figures(args)
        assert style.HYPOTHESIS_NAMES["PRIMARY_EFFICACY"] == "Selected Project Claim"
        assert json.loads((input_dir / "hypothesis_scores.json").read_text()) == {"PRIMARY_EFFICACY": 0.5}
    finally:
        style.HYPOTHESIS_NAMES.clear()
        style.HYPOTHESIS_NAMES.update(old_hypotheses)
    assert len(paths) >= 2
    registry = json.loads((output_dir / "figure_registry.json").read_bytes())
    for path in paths:
        record = registry[f"fig:{Path(path).stem}"]
        assert record["metadata"]["input_kind"] == "unverified_diagnostic"
        assert record["metadata"]["complete"] is False
        assert record["caption"].startswith("Unverified diagnostic. ")
        assert record["metadata"]["alt_text"].startswith("Unverified diagnostic. ")


def test_generate_all_figures_full_fixture(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    _write_full_analysis_inputs(input_dir)

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)

    assert len(paths) == len(FIGURE_CAPTIONS) == 17
    assert {Path(p).name for p in paths} == set(FIGURE_CAPTIONS) == set(FIGURE_ALT_TEXT)
    excluded = {"hypothesis_dashboard.png", "evidence_timeline.png", "assertion_summary.png", "assertion_breakdown.png"}
    assert excluded.isdisjoint(p.name for p in output_dir.glob("*.png"))
    assert excluded.isdisjoint(FIGURE_CAPTIONS)
    registry = output_dir / "figure_registry.json"
    entries = list(json.loads(registry.read_text(encoding="utf-8")).values())
    assert len(entries) == 17
    assert {entry["label"] for entry in entries} == {f"fig:{Path(n).stem}" for n in FIGURE_CAPTIONS}
    for entry in entries:
        name = entry["label"].removeprefix("fig:") + ".png"
        assert entry["filename"] == name
        assert entry["caption"] == "Unverified diagnostic. " + FIGURE_CAPTIONS[name]
        assert entry["metadata"]["alt_text"] == "Unverified diagnostic. " + FIGURE_ALT_TEXT[name]
        assert entry["metadata"]["input_kind"] == "unverified_diagnostic"
        assert entry["metadata"]["sha256"] == hashlib.sha256((output_dir / name).read_bytes()).hexdigest()
        assert entry["metadata"]["complete"] is False
    assert all(name not in registry.read_text(encoding="utf-8") for name in excluded)
    for path_str in paths:
        assert Path(path_str).exists()

    from infrastructure.validation.content.figure_validator import validate_figure_registry
    from template_literature_meta_analysis.config import resolve_manuscript_dir

    manuscript = resolve_manuscript_dir(PROJECT_ROOT)
    valid, issues = validate_figure_registry(
        registry, manuscript, require_accessibility=True, manuscript_files=sorted(manuscript.glob("[0-9][0-9]*.md")),
    )
    assert valid, "\n".join(issues)


def _make_graph(input_dir: Path) -> nx.DiGraph:
    input_dir.mkdir(exist_ok=True)
    graph = nx.DiGraph()
    graph.add_node("A", title="Atlas", community=0)
    graph.add_node("B", title="Index", community=0)
    graph.add_node("C", title="Archive", community=1)
    graph.add_edge("A", "B")
    nx.write_gml(graph, input_dir / "citation_graph.gml")
    summary = {"num_nodes": 3, "num_edges": 1, "graph_sha256": graph_sha256(graph)}
    (input_dir / "citation_network.json").write_text(json.dumps(summary))
    return graph


@pytest.mark.parametrize("case", ["redirect", "order", "attribute", "community", "no_digest"])
def test_same_graph_counts_do_not_establish_identity(tmp_path: Path, case: str) -> None:
    data = tmp_path / "data"
    graph = _make_graph(data)
    if case == "redirect":
        graph.remove_edge("A", "B")
        graph.add_edge("A", "C")
    elif case == "order":
        reordered = nx.DiGraph()
        reordered.add_nodes_from(reversed(list(graph.nodes(data=True))))
        reordered.add_edges_from(graph.edges)
        graph = reordered
    elif case == "attribute":
        graph.nodes["A"]["title"] = "Changed"
    elif case == "community":
        graph.nodes["A"]["community"] = 1
    else:
        (data / "citation_network.json").write_text(json.dumps({"num_nodes": 3, "num_edges": 1}))
    assert (len(graph), graph.number_of_edges()) == (3, 1)
    nx.write_gml(graph, data / "citation_graph.gml")
    output = tmp_path / "figures"
    assert generate_all_figures(argparse.Namespace(input_dir=data, output_dir=output, dpi=72)) == []
    assert list(output.iterdir()) == []


def test_retry_with_allowed_names_and_registry_refuses_a_stale_pair(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _make_graph(data)
    output = tmp_path / "figures"
    args = argparse.Namespace(input_dir=data, output_dir=output, dpi=72)
    assert {Path(p).name for p in generate_all_figures(args)} == {"citation_network.png", "degree_distribution.png"}
    original = {p.name: p.read_bytes() for p in output.iterdir()}
    assert set(original) == {"citation_network.png", "degree_distribution.png", "figure_registry.json"}
    (data / "citation_graph.gml").rename(data / "missing.gml")
    with pytest.raises(ValueError, match="fresh output directory"):
        generate_all_figures(args)
    assert original == {p.name: p.read_bytes() for p in output.iterdir()}


@pytest.mark.parametrize("stale", ["citation_network.png", "figure_registry.json", ".figure_registry.build.json"])
def test_stale_products_survive_even_when_there_is_no_new_chart(tmp_path: Path, stale: str) -> None:
    figures = tmp_path / "figures"
    figures.mkdir()
    (figures / stale).write_bytes(b"prior run")
    with pytest.raises(ValueError, match="fresh output directory"):
        generate_all_figures(argparse.Namespace(input_dir=tmp_path, output_dir=figures, dpi=72))
    assert (figures / stale).read_bytes() == b"prior run"


def test_failure_on_second_graph_plot_never_releases_the_first(tmp_path: Path) -> None:
    data = tmp_path / "data"
    _make_graph(data)
    output = tmp_path / "figures"
    output.mkdir()
    with pytest.raises(IsADirectoryError):
        with _figure_workspace(output) as build:
            (build / "degree_distribution.png").mkdir()
            try:
                _draw_figures(data, build, logging.getLogger(__name__))
            finally:
                assert (build / "citation_network.png").is_file()
    assert not build.exists() and list(output.iterdir()) == []


def test_sparse_calendar_bins_match_the_annual_series_and_missing_year_has_no_band(tmp_path: Path) -> None:
    from template_literature_meta_analysis.visualization.temporal_plots import timeline_counts

    groups = {"maps": {2020: 1}, "unclassified": {2022: 2}}
    annual = {2020: 1, 2021: 0, 2022: 2}
    years, rows = timeline_counts(groups, annual)
    assert years == [2020, 2021, 2022] and rows.tolist() == [[1, 0, 0], [0, 0, 2]]
    assert rows.sum(axis=0).tolist() == list(annual.values())
    with pytest.raises(ValueError, match="annual counts"):
        timeline_counts(groups, {2020: 1, 2022: 2})
    with pytest.raises(ValueError, match="annual counts"):
        timeline_counts(groups, {2020: 1, 2021: False, 2022: 2})
    data = tmp_path / "data"
    data.mkdir()
    (data / "subfield_timeline.json").write_text(json.dumps(groups))
    temporal = {"year_counts": annual, "cumulative": {2020: 1, 2021: 1, 2022: 3}}
    (data / "temporal_analysis.json").write_text(json.dumps(temporal))
    args = argparse.Namespace(input_dir=data, output_dir=tmp_path / "plots", dpi=72)
    assert {Path(path).name for path in generate_all_figures(args)} == {"growth_curve.png", "subfield_timeline.png"}
    groups["maps"][2021] = 1
    (data / "subfield_timeline.json").write_text(json.dumps(groups))
    args.output_dir = tmp_path / "invalid"
    with pytest.raises(ValueError, match="annual counts"):
        generate_all_figures(args)
    assert not args.output_dir.exists()


@pytest.mark.parametrize("case", ["absent", "empty", "disagreement", "invalid_timeline"])
def test_partial_timeline_distinguishes_missing_annual_input(tmp_path: Path, case: str) -> None:
    data = tmp_path / "data"
    data.mkdir()
    (data / "subfield_classification.json").write_text('{"maps": 3}')
    groups = {"maps": {"2020": 1, "2022": -1 if case == "invalid_timeline" else 2}}
    (data / "subfield_timeline.json").write_text(json.dumps(groups))
    if case == "empty":
        (data / "temporal_analysis.json").write_text('{"year_counts": {}}')
    elif case == "disagreement":
        (data / "temporal_analysis.json").write_text(json.dumps({
            "year_counts": {"2020": 1, "2021": 0, "2022": 3},
            "cumulative": {"2020": 1, "2021": 1, "2022": 4},
        }))
    partial = tmp_path / "external" / case
    args = argparse.Namespace(input_dir=data, output_dir=partial, dpi=72, require_complete=False)
    if case != "absent":
        reason = "integer annual counts" if case == "invalid_timeline" else "differs from annual counts"
        with pytest.raises(ValueError, match=reason):
            generate_all_figures(args)
        assert not partial.exists()
        return
    assert {Path(path).name for path in generate_all_figures(args)} == {
        "field_summary.png", "subfield_distribution.png", "subfield_timeline.png",
    }
    entries = json.loads((partial / "figure_registry.json").read_bytes())
    record = entries["fig:subfield_timeline"]
    assert record["metadata"]["complete"] is False
    assert record["metadata"]["input_kind"] == "unverified_diagnostic"
    assert record["caption"].startswith("Unverified diagnostic.")
    args.require_complete = True
    args.output_dir = tmp_path / "complete"
    with pytest.raises(ValueError, match="Incomplete stage 02 analysis"):
        generate_all_figures(args)
    assert not args.output_dir.exists()


def test_refuse_stale_charts_without_modifying_them(tmp_path: Path) -> None:
    figures = tmp_path / "figures"
    figures.mkdir()
    old = figures / "hypothesis_dashboard.png"
    old.write_bytes(b"historical")
    args = argparse.Namespace(input_dir=str(tmp_path), output_dir=str(figures), dpi=72)
    with pytest.raises(ValueError, match="fresh output directory"):
        generate_all_figures(args)
    assert old.read_bytes() == b"historical"


@pytest.mark.parametrize("case", ["missing", "wrong_nodes", "wrong_edges", "undirected", "parallel"])
def test_skip_unverified_graph_instead_of_plotting_pagerank_ids(tmp_path: Path, case: str) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()
    with open(input_dir / "citation_network.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "num_nodes": 2,
                "num_edges": 1,
                "top_pagerank": {"node_a": 0.7, "node_b": 0.3},
            },
            handle,
        )

    if case != "missing":
        graph = nx.Graph() if case == "undirected" else nx.MultiDiGraph() if case == "parallel" else nx.DiGraph()
        graph.add_nodes_from(["node_a", "node_b"])
        if case == "wrong_nodes":
            graph.add_node("node_c")
        if case != "wrong_edges":
            graph.add_edge("node_a", "node_b")
        nx.write_gml(graph, input_dir / "citation_graph.gml")

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)
    assert paths == []
    assert not list(output_dir.glob("*.png"))


def test_generate_all_figures_missing_inputs(tmp_path: Path) -> None:
    input_dir = tmp_path / "empty_input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)
    assert paths == []
    assert output_dir.exists() and not list(output_dir.glob("*.png"))


def test_generate_all_figures_skips_invalid_gml(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()
    with open(input_dir / "citation_network.json", "w", encoding="utf-8") as handle:
        json.dump({"num_nodes": 2, "num_edges": 1, "top_pagerank": {"n1": 1.0}}, handle)
    (input_dir / "citation_graph.gml").write_text("{{not-valid-gml", encoding="utf-8")

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)
    assert paths == []


def test_generate_all_figures_tfidf_single_row_skips_pca(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()
    with open(input_dir / "tfidf_data.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "matrix": [[0.5, 0.5]],
                "feature_names": ["inference", "energy"],
                "labels": ["only_doc"],
                "doc_tokens": [["inference", "energy"]],
            },
            handle,
        )

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)
    names = {Path(p).name for p in paths}
    assert "cooccurrence_matrix.png" in names
    assert "pca_embeddings.png" not in names


def test_generate_all_figures_topics_without_word_weights(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()
    with open(input_dir / "topics.json", "w", encoding="utf-8") as handle:
        json.dump([{"top_words": [], "weights": []}], handle)

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)
    names = {Path(p).name for p in paths}
    assert "topic_term_bars.png" in names
    assert "word_cloud.png" not in names


def test_generate_all_figures_tfidf_without_doc_tokens(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()
    with open(input_dir / "tfidf_data.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "matrix": [[0.5, 0.2], [0.1, 0.9]],
                "feature_names": ["inference", "energy"],
                "labels": ["A1_formal", "B_tools"],
            },
            handle,
        )

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)
    names = {Path(p).name for p in paths}
    assert "pca_embeddings.png" in names
    assert "cooccurrence_matrix.png" not in names


def test_generate_all_figures_assertion_summary_without_per_hypothesis(
    tmp_path: Path,
) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()
    with open(input_dir / "assertion_summary.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "total_assertions": 3,
                "type_counts": {"supports": 2, "neutral": 1},
                "per_hypothesis": {},
            },
            handle,
        )

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)
    assert paths == []
    assert not list(output_dir.glob("*.png"))


def test_generate_all_figures_skips_zero_node_citation_network(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()
    with open(input_dir / "citation_network.json", "w", encoding="utf-8") as handle:
        json.dump({"num_nodes": 0, "num_edges": 0, "top_pagerank": {}}, handle)

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)
    assert paths == []


def test_generate_all_figures_assertion_summary_zero_total(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()
    with open(input_dir / "assertion_summary.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "total_assertions": 0,
                "type_counts": {},
                "per_hypothesis": {"PRIMARY_EFFICACY": {"supports": 0}},
            },
            handle,
        )

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)
    assert paths == []
    assert not list(output_dir.glob("*.png"))


def test_generate_all_figures_descriptive_stats_entities_embedding(tmp_path: Path) -> None:
    """Covers the descriptive_stats, entity bar chart, and embedding similarity heatmap paths."""
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()

    # descriptive_stats.json
    with open(input_dir / "descriptive_stats.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "citation_distribution": {
                    "histogram": {"0": 2, "1-9": 5, "10+": 3},
                    "gini": 0.45,
                    "n": 10,
                    "total_citations": 100,
                },
                "descriptive_stats": {
                    "counts_by_venue": {"Nature": 5, "Science": 3},
                    "unique_authors": 8,
                },
                "author_productivity": [["&NA;", 7], ["Alice", 3], ["Bob", 2]],
            },
            handle,
        )

    # entities.json
    with open(input_dir / "entities.json", "w", encoding="utf-8") as handle:
        json.dump({"modafinil": 42, "wakefulness": 20}, handle)

    # embedding_analysis.json with non-empty similar pairs
    with open(input_dir / "embedding_analysis.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "num_clusters": 3,
                "top_similar_pairs": [
                    {"paper_a": "doi:10.1/a", "paper_b": "doi:10.1/b", "similarity": 0.91},
                    {"paper_a": "doi:10.1/a", "paper_b": "doi:10.1/c", "similarity": 0.85},
                ],
            },
            handle,
        )

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=72)
    paths = generate_all_figures(args)
    names = {Path(p).name for p in paths}

    # All three new figure types must be generated.
    assert "citation_distribution.png" in names
    assert "top_venues.png" in names
    assert "author_productivity.png" in names
    assert "entity_bar_chart.png" in names
    assert "similarity_heatmap.png" in names


@pytest.mark.skipif(not _ensure_template_on_path(), reason="template infrastructure not importable")
def test_generate_all_figures_writes_figure_registry(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    output_dir = tmp_path / "figures"
    input_dir.mkdir()
    with open(input_dir / "subfield_classification.json", "w", encoding="utf-8") as handle:
        json.dump({"A1_formal": 2}, handle)
    with open(input_dir / "temporal_analysis.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "year_counts": {"2020": 2},
                "cumulative": {"2020": 2},
                "smoothed_annual": {"2020": 2.0},
            },
            handle,
        )

    args = argparse.Namespace(input_dir=str(input_dir), output_dir=str(output_dir), dpi=100)
    paths = generate_all_figures(args)
    assert paths

    registry_path = output_dir / "figure_registry.json"
    assert registry_path.exists()
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    assert registry
    first_label = next(iter(registry.values()))["label"]
    assert first_label.startswith("fig:")
    assert first_label.replace("fig:", "") + ".png" in FIGURE_CAPTIONS
    assert all(record["metadata"]["alt_text"].strip() for record in registry.values())

    # Refuse the previous registry without replacing it, even if the inputs agree.
    with pytest.raises(ValueError, match="fresh output directory"):
        generate_all_figures(args)
    registry_again = json.loads(registry_path.read_text(encoding="utf-8"))
    assert registry_again == registry


def test_figure_alt_text_specs_are_complete_specific_and_nonredundant() -> None:
    assert set(FIGURE_ALT_TEXT) == set(FIGURE_CAPTIONS)
    alt_texts = list(FIGURE_ALT_TEXT.values())
    assert len(set(alt_texts)) == len(alt_texts)
    assert all(len(alt_text.split()) >= 20 for alt_text in alt_texts)
    assert all(FIGURE_ALT_TEXT[filename] != caption for filename, caption in FIGURE_CAPTIONS.items())


def test_manuscript_table_anchors_and_report_figures_agree() -> None:
    source = PROJECT_ROOT / "docs/manuscript"
    chapters = sorted(source.glob("[0-9][0-9]*.md"))
    text = "\n".join(path.read_text(encoding="utf-8") for path in chapters)
    figures = re.findall(r"<!-- FIGURE: ([\w-]+\.png) -->", text)
    links = re.findall(r'\]\(\.\./figures/([\w-]+\.png) "[^"]+"\)\{#fig:([\w-]+)\}', text)
    assert len(figures) == len(links) == 17
    assert links == [(name, Path(name).stem) for name in figures]
    assert sorted(figures) == sorted(FIGURE_CAPTIONS)
    anchors = re.findall(r"^: .+ \{#tbl:([\w-]+)\}$", text, re.MULTILINE)
    assert len(anchors) == len(set(anchors)) == 17
    references = set(re.findall(r"\[@tbl:([\w-]+)\]", text))
    assert references == {"assignments", "topic_terms"} and references <= set(anchors)
    assert not re.search(r"\bTable \d+", text)
    analytics = (source / "03c_results_text_analytics.md").read_text(encoding="utf-8")
    assert "{{ANALYZED_ABSTRACT_COUNT}}" in analytics and "{{ABSTRACT_COUNT}}" not in analytics
    assert "{{NO_ABSTRACT_MARKERS}}" in analytics
    assert "maximum within-field relative frequency" in analytics
    assert "first 200 abstract fields" in analytics and "reciprocal match" in analytics
    assert "{{UNCLASSIFIED_ABSTRACTS}}" in analytics and "{{H4_TOKEN_COUNT}}" in analytics
    assert "{{OTHER_SLICE_DETAIL}}" in text and "{{IN_DEGREE_SUMMARY}}" in text
    assert "{{METADATA_ZERO_CITATIONS}}" in text


def test_registry_describes_the_actual_encodings() -> None:
    expected = {
        "subfield_timeline": ("title", "dated"),
        "growth_curve": ("median year", "legend", "right scale"),
        "citation_network": ("full-graph", "displayed", "internal", "communities"),
        "degree_distribution": ("positive", "log-spaced", "both axes", "zero"),
        "word_cloud": ("blue", "white", "maximum"),
        "topic_term_bars": ("same horizontal scale",),
        "pca_embeddings": ("principal components", "loadings", "unclassified"),
        "cooccurrence_matrix": ("numbered", "maximum", "diagonal"),
        "similarity_heatmap": ("directed", "reciprocal", "full ids"),
        "author_productivity": ("name string", "missing"),
        "entity_bar_chart": ("mentions", "headings"),
    }
    for stem, phrases in expected.items():
        alt = FIGURE_ALT_TEXT[stem + ".png"].casefold()
        for phrase in phrases:
            assert phrase in alt, (stem, phrase)
