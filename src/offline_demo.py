"""Isolated demonstration of the analysis and figure producers on generated records."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from template_literature_meta_analysis.analysis.pipeline_runner import run_meta_analysis_pipeline
from template_literature_meta_analysis.config import DEFAULT_MAX_FEATURES, DEFAULT_MIN_YEAR, DEFAULT_N_TOPICS
from template_literature_meta_analysis.literature.corpus import Corpus
from template_literature_meta_analysis.literature.fixture_corpus import (
    DEFAULT_N,
    DEFAULT_SEED,
    DEFAULT_TERM,
    build_synthetic_corpus,
)
from template_literature_meta_analysis.literature.fulltext_assessment import assess_corpus
from template_literature_meta_analysis.reporting import file_sha256, fixture_origin


def _write_rows(path: Path, corpus: Corpus, *, term: str, n: int, seed: int) -> dict:
    origin = fixture_origin(term, n, seed)
    if len(corpus) != n:
        raise ValueError("Synthetic fixture count differs from the requested count")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        for paper in corpus.papers:
            row = {**paper.to_dict(), "_fixture_origin": origin}
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return origin


def write_fixture(project: Path, path: Path, *, term: str, n: int, seed: int) -> None:
    """Create a separate JSONL fixture without replacing an existing file or its temporary sibling."""
    path = path.expanduser()
    if path.resolve().is_relative_to((project / "output").resolve()):
        raise ValueError("Never write fixtures into project output")
    corpus = build_synthetic_corpus(term, n, seed)
    _write_rows(path, corpus, term=term, n=n, seed=seed)


def run_offline_demo(project: Path, *, parent: Path | None = None, dpi: int = 150) -> Path:
    """Use a fresh private root, stopping before any retained manuscript or evidence stage."""
    base = (parent or Path(tempfile.gettempdir())).expanduser().resolve(strict=True)
    if (
        not base.is_dir()
        or base.is_relative_to(project.resolve())
        or base.is_relative_to((project / "output").resolve())
    ):
        raise ValueError("Choose an existing demo parent outside the project and its output")
    if dpi <= 0:
        raise ValueError("Use a positive DPI")
    root = Path(tempfile.mkdtemp(prefix="synthetic-litmeta-", dir=base))
    print(f"Synthetic demonstration directory: {root}", flush=True)
    data = root / "data"
    path = data / "corpus.jsonl"
    corpus = build_synthetic_corpus()
    origin = _write_rows(path, corpus, term=DEFAULT_TERM, n=DEFAULT_N, seed=DEFAULT_SEED)
    description = {**origin, "corpus_sha256": file_sha256(path)}
    with (root / "synthetic_demo.json").open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(description, indent=2) + "\n")
    assessment = assess_corpus(corpus)
    (data / "fulltext_assessment.json").write_text(json.dumps(assessment, indent=2) + "\n", encoding="utf-8")
    analysis = argparse.Namespace(
        corpus=path, output_dir=root, min_year=DEFAULT_MIN_YEAR, n_topics=DEFAULT_N_TOPICS,
        max_features=DEFAULT_MAX_FEATURES, seed=DEFAULT_SEED,
    )
    run_meta_analysis_pipeline(analysis, project_root=project, synthetic=True)

    from template_literature_meta_analysis.visualization.figure_runner import generate_all_figures

    figures = argparse.Namespace(
        input_dir=data, output_dir=root / "figures", project_root=project, dpi=dpi, require_complete=True,
    )
    generate_all_figures(figures, generated_by="generate_fixture_corpus.py")
    return root
