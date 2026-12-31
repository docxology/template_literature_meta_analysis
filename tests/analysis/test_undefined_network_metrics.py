"""Undefined network measurements retain null semantics and finite JSON."""

import json

import networkx as nx
import pytest

from template_literature_meta_analysis.analysis.citation_network import compute_network_metrics
from template_literature_meta_analysis.manuscript.variables import compute_variables, inject_variables


@pytest.mark.parametrize(
    ("node_count", "edges", "expected_metric", "expected_text"),
    [
        pytest.param(0, [], None, "N/A", id="empty"),
        pytest.param(3, [], None, "N/A", id="edgeless"),
        pytest.param(3, [(0, 1), (1, 2), (2, 0)], None, "N/A", id="regular-cycle"),
        pytest.param(3, [(0, 1), (1, 2)], -1.0, "-1.0000", id="finite-negative"),
        pytest.param(6, [(0, 1), (1, 2), (2, 3), (4, 5)], 0.0, "0.0000", id="finite-zero"),
    ],
)
def test_assortativity_survives_json_and_hydration(tmp_path, node_count, edges, expected_metric, expected_text):
    graph = nx.DiGraph()
    graph.add_nodes_from(range(node_count))
    graph.add_edges_from(edges)
    metrics = compute_network_metrics(graph)
    serialized = json.dumps(metrics, allow_nan=False)
    assert json.loads(serialized)["degree_assortativity"] == expected_metric

    output_dir = tmp_path / "output"
    data_dir = output_dir / "data"
    data_dir.mkdir(parents=True)
    (data_dir / "citation_network.json").write_text(serialized, encoding="utf-8")
    variables = compute_variables(output_dir)
    hydrated = inject_variables("Degree assortativity: {{DEGREE_ASSORTATIVITY}}.", variables)
    assert hydrated == f"Degree assortativity: {expected_text}."


def test_empty_and_edgeless_graphs_keep_computation_status() -> None:
    empty = compute_network_metrics(nx.DiGraph())
    assert empty["avg_clustering"] is None and empty["metric_status"]["avg_clustering"] == "unavailable"
    isolated = compute_network_metrics(nx.empty_graph(3, create_using=nx.DiGraph))
    assert isolated["avg_clustering"] == 0.0 and isolated["metric_status"]["avg_clustering"] == "computed"
    assert isolated["metric_status"]["hubs"] == isolated["metric_status"]["authorities"] == "unavailable"
    assert isolated["metric_status"]["betweenness"] == "computed"
    assert set(isolated["betweenness"].values()) == {0.0}
    assert isolated["metric_status"]["degree_assortativity"] == "unavailable"


@pytest.mark.parametrize("score", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_centrality_is_rejected_even_outside_top_rows(score) -> None:
    from template_literature_meta_analysis.analysis.citation_network import _top_scores

    with pytest.raises(ValueError, match="nonfinite"):
        _top_scores({"ok": 0.5, "invalid": score}, top_n=1)


def _complete_graph():
    return {
        "num_nodes": 3, "num_edges": 2, "density": 1 / 3, "connected_components": 1,
        "num_communities": 1, "singleton_communities": 0, "zero_in_degree_nodes": 1,
        "median_in_degree": 1, "records_with_references": 2, "matched_references": 2, "total_references": 2,
        "degree_assortativity": -1.0, "avg_clustering": 0.0,
        "top_pagerank": {"paper-a": 0.5}, "top_authorities": {"paper-b": 1.0},
        "top_hubs": {"paper-c": 1.0}, "top_betweenness": {"paper-b": 0.0},
        "metric_status": {
            "pagerank": "computed", "authorities": "computed", "hubs": "computed",
            "betweenness": "computed", "avg_clustering": "computed", "degree_assortativity": "computed",
        },
    }


def _strict_value(tmp_path, record, token):
    (tmp_path / "citation_network.json").write_text(json.dumps(record))
    values = compute_variables(tmp_path)
    # Exercise strict substitution independently of historical inputs or a real evidence claim.
    values["RETAINED_PROVENANCE"] = "generated admission case"
    return inject_variables("{{" + token + "}}", values)


@pytest.mark.parametrize("metric", ["pagerank", "authorities", "hubs", "betweenness"])
def test_retained_rankings_need_status_rows_and_finite_cells(tmp_path, metric) -> None:
    from template_literature_meta_analysis.graph_report import require_graph_report

    key, token = f"top_{metric}", f"TOP_{metric.upper()}_TABLE"
    graph = _complete_graph()
    require_graph_report(graph)
    assert "| 1 | paper-" in _strict_value(tmp_path, graph, token)
    for bad in (
        None, {}, [], {"": 0}, {"doi:": 0}, {"bad|column": 0}, {"missing": None}, {"s": True},
        {"s": float("nan")}, {"s": float("inf")}, {"s": "0.5"}, {"valid": 0.3, "bad": None},
    ):
        broken = {**graph, key: bad}
        with pytest.raises(ValueError, match="ranking"):
            require_graph_report(broken)
        with pytest.raises(RuntimeError, match=token):
            _strict_value(tmp_path, broken, token)
    for bad in ({}, {metric: "unavailable"}, {metric: True}):
        broken = {**graph, "metric_status": bad}
        with pytest.raises(RuntimeError, match=token):
            _strict_value(tmp_path, broken, token)
    del graph[key]
    with pytest.raises(RuntimeError, match=token):
        _strict_value(tmp_path, graph, token)


@pytest.mark.parametrize("metric", ["avg_clustering", "degree_assortativity"])
def test_retained_coefficient_distinguishes_failed_clustering_from_measured_zero(tmp_path, metric) -> None:
    from template_literature_meta_analysis.graph_report import require_graph_report

    graph = {**_complete_graph(), metric: 0.0}
    token = metric.upper()
    assert _strict_value(tmp_path, graph, token) == "0.0000"
    for bad in (None, True, "0.0", float("inf"), float("nan"), 2):
        with pytest.raises(RuntimeError, match=token):
            _strict_value(tmp_path, {**graph, metric: bad}, token)
    graph["metric_status"][metric] = "unavailable"
    for value in (None, 0.0):
        failed = {**graph, metric: value}
        with pytest.raises(ValueError, match=metric):
            require_graph_report(failed)
        with pytest.raises(RuntimeError, match=token):
            _strict_value(tmp_path, failed, token)


@pytest.mark.parametrize("cell", ["", "pending", "N/A", "NaN", "inf", "-Infinity", "—", "null", "unavailable"])
def test_retained_tables_need_rows_and_available_cells(cell) -> None:
    strict = {"RETAINED_PROVENANCE": "generated admission case"}
    header = "| Rank | Record ID | PageRank |\n| --- | --- | --- |"
    for value in (header, header + f"\n| 1 | a | {cell} |", header + f"\n| 1 | {cell} | 0 |"):
        with pytest.raises(RuntimeError, match="TOP_PAGERANK_TABLE"):
            inject_variables("{{TOP_PAGERANK_TABLE}}", {**strict, "TOP_PAGERANK_TABLE": value})
    table = f"| Phrase | Score |\n| --- | --- |\n| word | {cell} |"
    with pytest.raises(RuntimeError, match="TOP_KEYPHRASES_TABLE"):
        inject_variables("{{TOP_KEYPHRASES_TABLE}}", {**strict, "TOP_KEYPHRASES_TABLE": table})


def test_retained_hypotheses_preserve_status_only() -> None:
    header = "| ID | Question | Scope | Score status |\n| --- | --- | --- | --- |"
    strict = {"RETAINED_PROVENANCE": "generated admission case"}
    for status in ("pending", "withheld"):
        table = header + f"\n| H3 | Example | Example scope | {status} |"
        assert inject_variables("{{HYPOTHESIS_TABLE}}", {**strict, "HYPOTHESIS_TABLE": table}) == table
    for status in ("", "0.0", "supports"):
        table = header + f"\n| H4 | Example | Example scope | {status} |"
        with pytest.raises(RuntimeError, match="HYPOTHESIS_TABLE"):
            inject_variables("{{HYPOTHESIS_TABLE}}", {**strict, "HYPOTHESIS_TABLE": table})


def test_complete_figure_admission_rejects_unavailable_graph_even_with_matching_hashes(tmp_path) -> None:
    from template_literature_meta_analysis.reporting import ANALYSIS_FILES, analysis_hashes, figure_inputs, file_sha256

    config = tmp_path / "config.yaml"
    config.write_text("project_config: {}\n")
    data = tmp_path / "data"
    data.mkdir()
    corpus = data / "corpus.jsonl"
    corpus.write_text('{"title":"Generated admission sentinel"}\n')
    for name in ANALYSIS_FILES:
        (data / name).write_text("{}")
    graph = _complete_graph()
    unavailable = {**graph["metric_status"], "avg_clustering": "unavailable"}
    for field, value in (
        ("metric_status", unavailable), ("top_hubs", {}), ("top_betweenness", {"x": None}),
        ("zero_in_degree_nodes", None), ("median_in_degree", None), ("density", float("nan")),
    ):
        (data / "citation_network.json").write_text(json.dumps({**graph, field: value}))
        hashes = analysis_hashes(data)
        hashes.pop("descriptive_stats.json")
        scope = {
            "input_kind": "analysis", "corpus_sha256": file_sha256(corpus),
            "config_sha256": file_sha256(config), "artifact_sha256": hashes,
        }
        (data / "descriptive_stats.json").write_text(json.dumps({"analysis_scope": scope}))
        with pytest.raises(ValueError, match="citation"):
            figure_inputs(data, config, complete=True)
