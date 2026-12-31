"""Tests for analysis.pipeline_runner."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from template_literature_meta_analysis.analysis.pipeline_runner import run_meta_analysis_pipeline
from template_literature_meta_analysis.literature.models import Paper


def test_run_meta_analysis_pipeline_writes_artifacts(sample_corpus_path: str) -> None:
    output_dir = Path(sample_corpus_path).parent / "analysis_out"
    args = argparse.Namespace(
        corpus=sample_corpus_path,
        output_dir=str(output_dir),
        min_year=2000,
        max_features=50,
        n_topics=2,
        seed=42,
    )
    project_root = Path(__file__).resolve().parents[2]
    run_meta_analysis_pipeline(args, project_root=project_root)

    data_dir = output_dir / "data"
    expected = [
        "subfield_classification.json",
        "subfield_timeline.json",
        "temporal_analysis.json",
        "tfidf_data.json",
        "topics.json",
        "citation_network.json",
        "citation_graph.gml",
    ]
    for name in expected:
        assert (data_dir / name).exists(), f"missing {name}"

    first = {p.name: p.read_bytes() for p in data_dir.iterdir()}
    with pytest.raises(ValueError, match="fresh output directory"):
        run_meta_analysis_pipeline(args, project_root=project_root)
    assert first == {p.name: p.read_bytes() for p in data_dir.iterdir()}


def test_run_meta_analysis_pipeline_temporal_error_on_missing_years(
    tmp_path: Path,
) -> None:
    from template_literature_meta_analysis.literature.corpus import Corpus

    corpus = Corpus()
    corpus.add(
        Paper(
            title="Undated paper",
            abstract="active inference and free energy principle",
            authors=[],
            year=None,
        )
    )
    corpus_path = tmp_path / "corpus.jsonl"
    corpus.save(corpus_path)

    output_dir = tmp_path / "analysis_out"
    args = argparse.Namespace(
        corpus=str(corpus_path),
        output_dir=str(output_dir),
        min_year=2000,
        max_features=50,
        n_topics=2,
        seed=42,
    )
    project_root = Path(__file__).resolve().parents[2]
    run_meta_analysis_pipeline(args, project_root=project_root)

    temporal_path = output_dir / "data" / "temporal_analysis.json"
    payload = json.loads(temporal_path.read_text(encoding="utf-8"))
    assert "error" in payload

    # A genuinely dated one-paper corpus has counts but cannot estimate growth.
    dated = Corpus(
        papers=[Paper(title="Dated paper", abstract="active inference and free energy principle", year=2025)]
    )
    dated_path = tmp_path / "dated-corpus.jsonl"
    dated.save(dated_path)
    args.corpus, args.output_dir, args.n_topics = str(dated_path), str(tmp_path / "dated-analysis"), 1
    run_meta_analysis_pipeline(args, project_root=project_root)
    payload = json.loads((Path(args.output_dir) / "data/temporal_analysis.json").read_text())
    assert "error" not in payload
    assert payload["year_counts"] == payload["cumulative"] == {"2025": 1}
    assert payload["first_year"] == payload["last_year"] == payload["peak_year"] == 2025
    assert payload["total_papers"] == 1 and payload["growth_status"] == "insufficient_years"
    assert all(payload[field] is None for field in ("cagr", "mean_growth_rate", "doubling_time"))


def test_unmatched_record_has_consistent_counts_timeline_and_document_label(tmp_path: Path) -> None:
    from template_literature_meta_analysis.literature.corpus import Corpus

    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    (manuscript / "config.yaml").write_text("project_config: {subfield_keywords: {maps: [atlas]}}\n")
    corpus = Corpus(papers=[Paper(title="Catalogue", abstract="Library archive index and guide", year=2024)])
    path = tmp_path / "corpus.jsonl"
    corpus.save(path)
    args = argparse.Namespace(
        corpus=str(path), output_dir=str(tmp_path / "output"), min_year=2000, max_features=50, n_topics=1, seed=42
    )
    run_meta_analysis_pipeline(args, project_root=tmp_path)
    data = tmp_path / "output/data"
    assert json.loads((data / "subfield_classification.json").read_text()) == {"maps": 0, "unclassified": 1}
    assert json.loads((data / "subfield_timeline.json").read_text()) == {"unclassified": {"2024": 1}}
    assert json.loads((data / "tfidf_data.json").read_text())["labels"] == ["unclassified"]


def test_reporting_populations_and_reference_entries(tmp_path: Path) -> None:
    from template_literature_meta_analysis.literature.corpus import Corpus
    from template_literature_meta_analysis.manuscript.variables import compute_variables

    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    (manuscript / "config.yaml").write_text(
        "project_config:\n  subfield_keywords: {maps: [atlas]}\n  embeddings: {max_features: 999}\n"
    )
    papers = [
        Paper(title="Earlier", abstract="Excluded from analysis", year=1999),
        Paper(
            title="Atlas", year=2020, abstract="River atlas channel", doi="10.1234/atlas",
            references=["openalex:W2", "openalex:W2", "openalex:absent"],
        ),
        Paper(title="Index", year=2022, pmid="42", openalex_id="W2", abstract=" \t\n "),
        Paper(title="Catalogue", year=2022, arxiv_id="2401.00001"),
        Paper(title="Undated", abstract="[No abstract available]"),
    ]
    output = tmp_path / "output"
    data = output / "data"
    path = data / "corpus.jsonl"
    Corpus(papers=papers).save(path)
    args = argparse.Namespace(corpus=str(path), output_dir=str(output), min_year=2020, max_features=8, n_topics=1)
    run_meta_analysis_pipeline(args, project_root=tmp_path)
    graph = json.loads((data / "citation_network.json").read_text())
    assert graph["records_with_references"] == 1
    assert graph["total_references"] == 3 and graph["matched_references"] == 2 and graph["num_edges"] == 1
    assert graph["singleton_communities"] == 2
    assert graph["zero_in_degree_nodes"] == 3 and graph["median_in_degree"] == 0
    variables = compute_variables(output)
    assert variables["CORPUS_SIZE"] == "5" and variables["ANALYZED_CORPUS_SIZE"] == "4"
    assert variables["TEMPORAL_TOTAL_PAPERS"] == "3"
    assert variables["YEAR_BINS"] == "3" and variables["YEAR_SPAN"] == "2"
    assert json.loads((data / "temporal_analysis.json").read_text())["year_counts"] == {
        "2020": 1, "2021": 0, "2022": 2,
    }
    scope = json.loads((data / "descriptive_stats.json").read_text())["analysis_scope"]
    assert scope["nonempty_abstracts"] == 2
    assert "descriptive_stats.json" not in scope["artifact_sha256"]
    assert variables["ANALYSIS_MIN_YEAR"] == "2020" and variables["TEXT_FEATURE_LIMIT"] == "8"
    assert variables["ANALYZED_ABSTRACT_COUNT"] == "2" and variables["ANALYZED_ABSTRACT_PCT"] == "50.0"
    assert variables["PMID_KEYS"] == variables["TITLE_KEYS"] == "1"
    assert variables["NO_ABSTRACT_MARKERS"] == "1"
    assert variables["UNCLASSIFIED_ABSTRACTS"] == "1"
    assert variables["METADATA_ZERO_CITATIONS"] == "4"
    assert "mean in-degree is 0.25" in variables["IN_DEGREE_SUMMARY"]
    assert "| abstract available | 0.3333 |" in variables["TOP_KEYPHRASES_TABLE"]
    assert variables["SINGLETON_COMMUNITIES"] == "2"
    assert variables["CITATION_RESOLUTION_PCT"] == "66.7"
    assert "1 of 4" in variables["REFERENCE_COVERAGE"] and r"66.7\%" in variables["REFERENCE_COVERAGE"]
    assert json.loads((data / "tfidf_data.json").read_text())["labels"] == ["maps", "unclassified"]


def test_retained_preflight_and_recheck_cover_every_input_and_stage_option(tmp_path: Path) -> None:
    import hashlib

    from template_literature_meta_analysis.retained_inputs import (
        RETAINED_FILES, RETAINED_OPTIONS, recheck_inputs, reviewed_inputs,
    )

    project = tmp_path.resolve()
    source = project / "docs/manuscript"
    source.mkdir(parents=True)
    (source / "00_section.md").write_text("Generated section\n")
    config = source / "config.yaml"
    config.write_text("project_config: {}\n")
    output = project / "output"
    data = output / "data"
    data.mkdir(parents=True)
    for name in RETAINED_FILES:
        (data / name).write_text(json.dumps({"title": "Generated sentinel", "file": name}) + "\n")
    original = {p.name: p.read_bytes() for p in data.iterdir()}
    manifest = source / "retained_inputs.json"
    manifest.write_text(json.dumps({
        "schema": "retained-analysis/v2",
        "data_sha256": {name: hashlib.sha256(raw).hexdigest() for name, raw in original.items()},
        "config_sha256": hashlib.sha256(config.read_bytes()).hexdigest(),
        "analysis_options": RETAINED_OPTIONS,
    }))
    reviewed = reviewed_inputs(project, output)
    assert reviewed is not None
    args = argparse.Namespace(output_dir=output, corpus=data / "corpus.jsonl", **RETAINED_OPTIONS)
    for path in [config, *(data / name for name in RETAINED_FILES)]:
        before = path.read_bytes()
        path.write_bytes(before + b" ")
        with pytest.raises(ValueError, match="Reviewed inputs"):
            run_meta_analysis_pipeline(args, project_root=project)
        with pytest.raises(ValueError, match="Reviewed inputs"):
            recheck_inputs(project, output, reviewed)
        assert path.read_bytes() == before + b" "
        path.write_bytes(before)
    for name, value in RETAINED_OPTIONS.items():
        setattr(args, name, value + 1)
        with pytest.raises(ValueError, match="options differ"):
            run_meta_analysis_pipeline(args, project_root=project)
        setattr(args, name, value)
    with pytest.raises(ValueError, match="inputs or options"):
        run_meta_analysis_pipeline(args, project_root=project, config_source_bytes=b"project_config: {changed: true}")
    recheck_inputs(project, output, reviewed)
    manifest.write_bytes(manifest.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="manifest changed"):
        recheck_inputs(project, output, reviewed)
    manifest.rename(source / "moved.json")
    with pytest.raises(ValueError, match="manifest changed"):
        recheck_inputs(project, output, reviewed)
    assert original == {p.name: p.read_bytes() for p in data.iterdir()}
    assert set(output.iterdir()) == {data}
