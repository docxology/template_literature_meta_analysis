"""Exercise the public command with isolated synthetic data and known local sentinels."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest
from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
from PIL import Image

from template_literature_meta_analysis.manuscript.variables import compute_variables, inject_variables
from template_literature_meta_analysis.offline_demo import run_offline_demo, write_fixture
from template_literature_meta_analysis.reporting import ANALYSIS_FILES, figure_inputs
from template_literature_meta_analysis.visualization.figure_runner import (
    FIGURE_CAPTIONS,
    _verify_figures,
    generate_all_figures,
    require_report_figures,
)

PROJECT = Path(__file__).resolve().parents[1]


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _files(root: Path) -> dict[str, str]:
    return {str(path.relative_to(root)): _digest(path) for path in root.rglob("*") if path.is_file()}


@pytest.mark.parametrize("populated", [False, True])
def test_documented_command_stops_at_synthetic_charts(tmp_path: Path, populated: bool) -> None:
    project = tmp_path / "templates" / "demo_review"
    scripts = project / "scripts"
    source = project / "docs/manuscript"
    scripts.mkdir(parents=True)
    source.mkdir(parents=True)
    for name in ("_bootstrap.py", "generate_fixture_corpus.py"):
        shutil.copy2(PROJECT / "scripts" / name, scripts)
    shutil.copy2(PROJECT / "pyproject.toml", project)
    shutil.copytree(PROJECT / "src", project / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    for name in ("config.yaml", "00_abstract.md", "retained_inputs.json"):
        shutil.copy2(PROJECT / "docs/manuscript" / name, source)
    historical = project / "output"
    if populated:
        for name in (
            "data/corpus.jsonl", "data/retrieval_report.json", "data/fulltext_assessment.json",
            "data/hypothesis_scores.json", "data/descriptive_stats.json", "manuscript/00_abstract.md",
            "figures/figure_registry.json", "figures/citation_network.png", "figures/hypothesis_dashboard.png",
        ):
            path = historical / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("preserve " + name, encoding="utf-8")
    original = _files(historical)
    parent = tmp_path / "demonstrations"
    parent.mkdir()
    env = build_bounded_env()
    env.update(MPLCONFIGDIR=str(tmp_path / "mpl"), MPLBACKEND="Agg", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
    command = [sys.executable, "-IB", "scripts/generate_fixture_corpus.py", "--demo"]
    if populated:
        command.extend(["--parent", str(parent), "--dpi", "72"])
    else:
        # Exercise the literal documented command while keeping its system temporary root isolated.
        env.update(TMPDIR=str(parent), TEMP=str(parent), TMP=str(parent))
    result = run_bounded_subprocess(
        command,
        cwd=project, env=env, timeout=120,
    )
    assert not result.timed_out and not result.custody_refused and not result.command_error
    assert result.returncode == result.original_returncode == 0, result.stderr[-1600:]
    assert _files(historical) == original and historical.exists() == populated
    (demo,) = list(parent.glob("synthetic-litmeta-*"))
    assert demo.name.startswith("synthetic-litmeta-")
    assert set(p.name for p in demo.iterdir()) == {"data", "figures", "synthetic_demo.json"}
    data, charts = demo / "data", demo / "figures"
    assert set(p.name for p in data.iterdir()) == {*ANALYSIS_FILES, "corpus.jsonl", "fulltext_assessment.json"}
    marker = json.loads((demo / "synthetic_demo.json").read_text())
    assert marker["input_kind"] == "synthetic" and marker["corpus_sha256"] == _digest(data / "corpus.jsonl")
    records = [json.loads(line) for line in (data / "corpus.jsonl").read_text().splitlines()]
    assert marker["records"] == len(records)
    assert all({**row["_fixture_origin"], "corpus_sha256": marker["corpus_sha256"]} == marker for row in records)
    scope = json.loads((data / "descriptive_stats.json").read_text())["analysis_scope"]
    assert scope["synthetic_marker_sha256"] == _digest(demo / "synthetic_demo.json")
    assert json.loads((data / "fulltext_assessment.json").read_text())["total_papers"] == marker["records"]
    config = source / "config.yaml"
    mode, digest = figure_inputs(data, config, complete=True)
    assert mode == "synthetic"
    assert {p.name for p in charts.iterdir()} == {*FIGURE_CAPTIONS, "figure_registry.json"}
    registry_path = charts / "figure_registry.json"
    entries = json.loads(registry_path.read_text())
    assert len(entries) == len(FIGURE_CAPTIONS) == 17
    for name in FIGURE_CAPTIONS:
        record = entries["fig:" + Path(name).stem]
        metadata = record["metadata"]
        assert record["generated_by"] == "generate_fixture_corpus.py"
        assert record["filename"] == name and record["caption"].startswith("Synthetic demonstration.")
        assert metadata["alt_text"].startswith("Synthetic demonstration.")
        assert metadata["input_kind"] == "synthetic" and metadata["complete"] is True
        assert metadata["input_sha256"] == digest and metadata["sha256"] == _digest(charts / name)
        with Image.open(charts / name) as image:
            # The synthetic banner is outside the plot, in the first two font heights.
            assert image.crop((0, 0, image.width, 34)).convert("L").getextrema()[0] < 100

    assert figure_inputs(data, config, complete=False)[0] == "synthetic"
    omitted = data / "topics.json"
    saved_topics = tmp_path / "saved_topics.json"
    omitted.rename(saved_topics)
    subset_kind, subset_digest = figure_inputs(data, config, complete=False)
    assert subset_kind == "synthetic" and subset_digest != digest
    with pytest.raises(ValueError, match="Incomplete stage 02 analysis"):
        figure_inputs(data, config, complete=True)
    saved_topics.rename(omitted)
    if not populated:
        # Omit just the annual series from a complete, generated demo.
        timeline = json.loads((data / "subfield_timeline.json").read_bytes())
        assert any(count > 0 for group in timeline.values() for count in group.values())
        original_demo = _files(demo)
        annual = data / "temporal_analysis.json"
        parked = tmp_path / annual.name
        annual.rename(parked)
        try:
            partial = tmp_path / "without_annual"
            kind, partial_digest = figure_inputs(data, config, complete=False)
            assert kind == "synthetic" and partial_digest != digest
            generated = generate_all_figures(argparse.Namespace(
                project_root=project, input_dir=data, output_dir=partial, dpi=72, require_complete=False,
            ))
            expected = set(FIGURE_CAPTIONS) - {"growth_curve.png"}
            assert {Path(path).name for path in generated} == expected
            assert {"subfield_timeline.png", "field_summary.png"} <= expected
            _verify_figures(partial, expected, kind, partial_digest, False, "04_generate_figures.py")
            refused = tmp_path / "incomplete_report"
            with pytest.raises(ValueError, match="Incomplete stage 02 analysis"):
                generate_all_figures(argparse.Namespace(
                    project_root=project, input_dir=data, output_dir=refused, dpi=72, require_complete=True,
                ))
            assert not refused.exists()
        finally:
            parked.rename(annual)
        assert _files(demo) == original_demo

        # The copied counts carry no marker. Their charts must still warn readers
        # even when separated from the registry and the original synthetic demo.
        detached = tmp_path / "detached"
        detached.mkdir()
        shutil.copyfile(data / "subfield_classification.json", detached / "subfield_classification.json")
        diagnostics = tmp_path / "diagnostics"
        paths = generate_all_figures(argparse.Namespace(
            project_root=project, input_dir=detached, output_dir=diagnostics, dpi=72, require_complete=False,
        ))
        assert {Path(path).name for path in paths} == {"field_summary.png", "subfield_distribution.png"}
        records_by_label = json.loads((diagnostics / "figure_registry.json").read_bytes())
        for path in map(Path, paths):
            record = records_by_label[f"fig:{path.stem}"]
            assert record["metadata"]["input_kind"] == "unverified_diagnostic"
            assert record["metadata"]["complete"] is False
            assert record["caption"].startswith("Unverified diagnostic. ")
            assert record["metadata"]["alt_text"].startswith("Unverified diagnostic. ")
            assert record["metadata"]["sha256"] == _digest(path)
            with Image.open(path) as image:
                assert image.crop((0, 0, image.width, 34)).convert("L").getextrema()[0] < 100
        with pytest.raises(ValueError, match="Incomplete stage 02 analysis"):
            figure_inputs(detached, config, complete=True)

    with pytest.raises(ValueError, match="Synthetic figures"):
        require_report_figures(demo, config)
    with pytest.raises(ValueError, match="incomplete figure set"):
        _verify_figures(charts, {"growth_curve.png"}, mode, digest, True, "generate_fixture_corpus.py")
    with pytest.raises(ValueError, match="registry mismatch"):
        _verify_figures(charts, set(FIGURE_CAPTIONS), mode, digest, False, "generate_fixture_corpus.py")
    with pytest.raises(RuntimeError, match="RETAINED_PROVENANCE"):
        inject_variables("{{RETAINED_PROVENANCE}}", compute_variables(demo))
    marker_path = demo / "synthetic_demo.json"
    marker_bytes = marker_path.read_bytes()
    for changed in (
        {"corpus_sha256": "0" * 64}, {"records": marker["records"] + 1}, {"records": True},
        {"seed": marker["seed"] + 1}, {"seed": float(marker["seed"])}, {"term": "changed"},
        {"generator": "other"}, {"input_kind": "analysis"},
    ):
        marker_path.write_text(json.dumps({**marker, **changed}))
        for complete in (False, True):
            with pytest.raises(ValueError, match="Synthetic marker"):
                figure_inputs(data, config, complete=complete)
    marker_path.write_bytes(marker_bytes)
    summary = data / "descriptive_stats.json"
    saved_summary = summary.read_bytes()
    summary.write_text("{}")
    with pytest.raises(ValueError, match="Synthetic marker"):
        figure_inputs(data, config, complete=False)
    summary.write_bytes(saved_summary)
    corpus = data / "corpus.jsonl"
    original_rows = corpus.read_bytes()
    # A newly hashed marker and summary cannot make a truncated or relabeled fixture valid.
    for rows in (records[:-1], [{**records[0], "_fixture_origin": {"seed": -1}}, *records[1:]]):
        corpus.write_text("".join(json.dumps(row) + "\n" for row in rows))
        marker_path.write_text(json.dumps({**marker, "corpus_sha256": _digest(corpus)}))
        changed = json.loads(saved_summary)
        changed["analysis_scope"].update(
            corpus_sha256=_digest(corpus), synthetic_marker_sha256=_digest(marker_path),
        )
        summary.write_text(json.dumps(changed))
        with pytest.raises(ValueError, match="Synthetic marker"):
            figure_inputs(data, config, complete=True)
    corpus.write_bytes(original_rows)
    marker_path.write_bytes(marker_bytes)
    summary.write_bytes(saved_summary)

    # A real stage 02 inventory binds a partial export as well as a complete one.
    for path, replacement, message in (
        (data / "subfield_classification.json", b'{"unclassified": 1}', "inventory"),
        (config, b"project_config: {}\n", "configuration"),
    ):
        original_bytes = path.read_bytes()
        path.write_bytes(replacement)
        for complete in (False, True):
            with pytest.raises(ValueError, match=message):
                figure_inputs(data, config, complete=complete)
        assert (marker_path.read_bytes(), corpus.read_bytes(), summary.read_bytes()) == (
            marker_bytes, original_rows, saved_summary,
        )
        path.write_bytes(original_bytes)
    with pytest.raises(ValueError, match="registry mismatch"):
        _verify_figures(charts, set(FIGURE_CAPTIONS), mode, digest, True, "04_generate_figures.py")

    # Deliberate damage must fail the same checks that govern a finished chart set.
    if populated:
        entry = entries["fig:growth_curve"]
        entry["metadata"]["sha256"] = "0" * 64
        registry_path.write_text(json.dumps(entries))
    else:
        (charts / "growth_curve.png").write_bytes((charts / "top_venues.png").read_bytes())
    with pytest.raises(ValueError, match="registry mismatch"):
        _verify_figures(charts, set(FIGURE_CAPTIONS), mode, digest, True, "generate_fixture_corpus.py")
    (data / "topics.json").write_text("[]")
    with pytest.raises(ValueError, match="inventory"):
        figure_inputs(data, config, complete=True)
    assert _files(historical) == original


@pytest.mark.parametrize("marked", [False, True], ids=["unverified", "synthetic"])
def test_retained_script_refuses_before_writing_even_a_token_free_chapter(tmp_path: Path, marked: bool) -> None:
    project = tmp_path / "templates" / "refuse_demo"
    scripts = project / "scripts"
    scripts.mkdir(parents=True)
    for name in ("_bootstrap.py", "05_inject_variables.py"):
        shutil.copy2(PROJECT / "scripts" / name, scripts)
    shutil.copy2(PROJECT / "pyproject.toml", project)
    shutil.copytree(PROJECT / "src", project / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    source = project / "docs/manuscript"
    source.mkdir(parents=True)
    for name in ("config.yaml", "retained_inputs.json"):
        shutil.copy2(PROJECT / "docs/manuscript" / name, source)
    (source / "06_appendix_tooling.md").write_text("Retained appendix only.\n")
    output = project / "output"
    output.mkdir()
    if marked:
        (output / "synthetic_demo.json").write_text('{"input_kind": "synthetic"}')
    original = _files(output)
    for flags in (["--dry-run"], []):
        result = run_bounded_subprocess(
            [sys.executable, "-IB", "scripts/05_inject_variables.py", "--project", project.name, *flags],
            cwd=project, env=build_bounded_env(), timeout=60,
        )
        assert not result.timed_out and not result.custody_refused and not result.command_error
        reason = "Synthetic demonstration output" if marked else "retained input manifest"
        assert result.returncode == 1 and reason in result.stderr + result.stdout, result.stderr[-1600:]
        assert _files(output) == original and not (output / "manuscript").exists()


def test_refuse_project_output_and_existing_fixture_targets(tmp_path: Path) -> None:
    project = tmp_path / "project"
    output = project / "output"
    output.mkdir(parents=True)
    alias = tmp_path / "alias"
    alias.symlink_to(output, target_is_directory=True)
    for parent in (project, output, alias):
        with pytest.raises(ValueError, match="outside the project"):
            run_offline_demo(project, parent=parent)
    for parent in (output, alias):
        with pytest.raises(ValueError, match="project output"):
            write_fixture(project, parent / "corpus.jsonl", term="example", n=2, seed=42)
    assert list(output.iterdir()) == []
    target = tmp_path / "fresh.jsonl"
    write_fixture(project, target, term="example", n=2, seed=42)
    before = target.read_bytes()
    with pytest.raises(FileExistsError):
        write_fixture(project, target, term="another", n=1, seed=42)
    assert target.read_bytes() == before and len(before.splitlines()) == 2
