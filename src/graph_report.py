"""Admission rules for the citation graph measurements used in the report."""

from __future__ import annotations

import math
import sys
from typing import Any, TypeGuard

RANKINGS = {
    "pagerank": "PageRank",
    "authorities": "Authority",
    "hubs": "Hub",
    "betweenness": "Betweenness",
}


def finite(value: object) -> TypeGuard[int | float]:
    """JSON booleans and nonfinite numbers cannot represent measured scores."""
    if type(value) is int:
        return abs(value) <= sys.float_info.max
    return type(value) is float and math.isfinite(value)


def _computed(record: dict[str, Any], key: str) -> bool:
    status = record.get("metric_status")
    return isinstance(status, dict) and status.get(key) == "computed"


def ranking(record: dict[str, Any], name: str) -> dict[str, float]:
    """A malformed cell invalidates the ranking, including rows below the display limit."""
    rows = record.get(f"top_{name}")
    if not _computed(record, name) or not isinstance(rows, dict) or not rows:
        return {}
    for identifier, score in rows.items():
        if (
            not isinstance(identifier, str)
            or identifier.removeprefix("doi:").strip().casefold() in {"", "n/a", "pending", "unavailable", "null"}
            or any(char in identifier for char in "|\r\n")
            or not finite(score)
        ):
            return {}
    return rows


def coefficient(record: dict[str, Any], name: str) -> float | None:
    value = record.get(name)
    lower = -1 if name == "degree_assortativity" else 0
    if _computed(record, name) and finite(value) and lower <= value <= 1:
        return value
    return None


def require_graph_report(record: object) -> None:
    """A complete report requires the actual measured fields, including legitimate zeros."""
    if not isinstance(record, dict):
        raise ValueError("Missing citation graph results")
    for name in RANKINGS:
        if not ranking(record, name):
            raise ValueError(f"Unavailable citation ranking: {name}")
    for name in ("avg_clustering", "degree_assortativity"):
        if coefficient(record, name) is None:
            raise ValueError(f"Unavailable citation measurement: {name}")
    for name in (
        "num_nodes", "num_edges", "connected_components", "num_communities", "singleton_communities",
        "zero_in_degree_nodes", "records_with_references", "matched_references", "total_references",
    ):
        if type(record.get(name)) is not int or record[name] < 0:
            raise ValueError(f"Unavailable citation count: {name}")
    nodes = record["num_nodes"]
    if (
        nodes < 2 or record["num_edges"] == 0
        or not 1 <= record["connected_components"] <= nodes
        or not 1 <= record["num_communities"] <= nodes
        or record["singleton_communities"] > record["num_communities"]
        or not 0 <= record["zero_in_degree_nodes"] < nodes
        or nodes - record["zero_in_degree_nodes"] > record["num_edges"]
        or not 0 < record["records_with_references"] <= min(nodes, record["total_references"])
        or not record["num_edges"] <= record["matched_references"] <= record["total_references"]
        or not finite(record.get("density")) or not 0 <= record["density"] <= 1
        or not finite(record.get("median_in_degree")) or not 0 <= record["median_in_degree"] < nodes
    ):
        raise ValueError("Missing or inconsistent citation graph measurements")
