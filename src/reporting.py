"""Content checks shared by the analysis, figure and manuscript stages."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from template_literature_meta_analysis.graph_report import require_graph_report
from template_literature_meta_analysis.literature.fixture_corpus import DEFAULT_N, DEFAULT_SEED, DEFAULT_TERM

ANALYSIS_FILES = (
    "subfield_classification.json",
    "subfield_timeline.json",
    "temporal_analysis.json",
    "tfidf_data.json",
    "topics.json",
    "citation_graph.gml",
    "citation_network.json",
    "entities.json",
    "keyphrases.json",
    "embedding_analysis.json",
    "descriptive_stats.json",
)


def file_sha256(path: Path) -> str:
    """Hash a regular input without following a final symlink."""
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file: {path}")
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate evidence field")
    return fields


def fixture_origin(term: str, records: int, seed: int) -> dict[str, Any]:
    """Embed the generator identity in every fixture record so a copied file keeps its origin."""
    if (
        type(records) is not int or records < 1 or type(seed) is not int
        or not isinstance(term, str) or not term.strip()
    ):
        raise ValueError("Invalid synthetic fixture settings")
    return {
        "input_kind": "synthetic",
        "generator": "build_synthetic_corpus",
        "purpose": "Offline demonstration only. No retrieved evidence or retained manuscript.",
        "term": term,
        "seed": seed,
        "records": records,
    }


def _legacy_fixture(record: dict[str, Any]) -> bool:
    # Prior fixture exports (and reserialized Paper objects) lack the in-band field.
    # Require the paired generated identifier and indexed title, never the DOI prefix alone.
    doi = str(record.get("doi", ""))
    title = str(record.get("title", ""))
    code = re.fullmatch(r"10\.5555/.*\.(\d{4,})", doi, flags=re.DOTALL)
    number = re.search(r" \(\d{4}\) \[(\d{3,})\]$", title)
    return bool(code and number and code[1].lstrip("0") == number[1].lstrip("0"))


def check_corpus_origin(path: Path, marker: Path, *, synthetic: bool, digest: str) -> str | None:
    """Only the fixed demo may analyze generated records or export their labeled charts."""
    if marker.is_symlink() or marker.exists() != synthetic or synthetic and not marker.is_file():
        raise ValueError("Synthetic marker and analysis disagree")
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular corpus")
    if synthetic:
        expected = fixture_origin(DEFAULT_TERM, DEFAULT_N, DEFAULT_SEED)
        origin_digest = _digest(expected)
        raw = marker.read_bytes()
        description = json.loads(raw, object_pairs_hook=unique_fields)
        if _digest(description) != _digest({**expected, "corpus_sha256": digest}):
            raise ValueError("Synthetic marker does not describe the fixed demonstration")
    count = 0
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line, object_pairs_hook=unique_fields)
            if not isinstance(row, dict):
                raise ValueError("Invalid corpus record")
            if synthetic:
                if _digest(row.get("_fixture_origin")) != origin_digest:
                    raise ValueError("Synthetic marker and fixture records disagree")
            elif "_fixture_origin" in row or _legacy_fixture(row):
                raise ValueError("Synthetic fixture detected. Use generate_fixture_corpus.py --demo")
            count += 1
    if synthetic:
        if count != expected["records"]:
            raise ValueError("Synthetic marker and record count disagree")
        return hashlib.sha256(raw).hexdigest()
    return None


def graph_sha256(graph: Any) -> str:
    """Bind graph order for tied ranks, node attributes, communities and ordered endpoints."""
    return _digest({
        "nodes": list(graph.nodes(data=True)),
        "edges": sorted(graph.edges(data=True)),
    })


def analysis_hashes(data: Path) -> dict[str, str]:
    """Include optional products only when present. A report requires the entire set."""
    return {name: file_sha256(data / name) for name in ANALYSIS_FILES if (data / name).exists()}


def figure_inputs(data: Path, config: Path, *, complete: bool) -> tuple[str, str]:
    """Identify one set of analysis files and the configuration used to label the figures."""
    hashes = analysis_hashes(data)
    config_hash = file_sha256(config) if config.exists() else None
    summary = data / "descriptive_stats.json"
    if complete and set(hashes) != set(ANALYSIS_FILES):
        raise ValueError("Incomplete stage 02 analysis")
    report = (
        json.loads(summary.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
        if summary.name in hashes else {}
    )
    scope = report.get("analysis_scope", {}) if isinstance(report, dict) else None
    if not isinstance(scope, dict):
        raise ValueError("Invalid analysis scope")
    mode = scope.get("input_kind", None if complete else "analysis")
    if mode not in ("analysis", "synthetic"):
        raise ValueError("Invalid analysis input kind")
    marker = data.parent / "synthetic_demo.json"
    corpus = data / "corpus.jsonl"
    if (
        complete or mode == "synthetic" or marker.exists() or marker.is_symlink()
        or corpus.exists() or corpus.is_symlink() or scope.get("synthetic_marker_sha256") is not None
    ):
        corpus_digest = file_sha256(corpus)
        marker_digest = check_corpus_origin(corpus, marker, synthetic=mode == "synthetic", digest=corpus_digest)
        if scope.get("synthetic_marker_sha256") != marker_digest or (
            mode == "synthetic" and scope.get("corpus_sha256") != corpus_digest
        ):
            raise ValueError("Synthetic marker and analysis disagree")
    if complete or mode == "synthetic":
        # Missing companions are allowed in a demo subset. Every file that
        # remains and the labeling configuration must still match stage 02.
        inventory = scope.get("artifact_sha256")
        companions = {name: digest for name, digest in hashes.items() if name != summary.name}
        if (
            not isinstance(inventory, dict)
            or any(inventory.get(name) != digest for name, digest in companions.items())
            or (complete and inventory != companions)
        ):
            raise ValueError("Analysis products differ from the stage 02 inventory")
        if not config_hash or scope.get("config_sha256") != config_hash:
            raise ValueError("Figure configuration differs from the stage 02 configuration")
    if complete:
        network = (data / "citation_network.json").read_text(encoding="utf-8")
        require_graph_report(json.loads(network, object_pairs_hook=unique_fields))
        if scope.get("corpus_sha256") != corpus_digest:
            raise ValueError("Analysis corpus differs from the stage 02 input")
    elif mode != "synthetic":
        # A detached summary can come from a demo. Only a complete export
        # binds the companion inventory to the ordinary analysis and corpus.
        mode = "unverified_diagnostic"
    return mode, _digest({"artifacts": hashes, "config": config_hash})
