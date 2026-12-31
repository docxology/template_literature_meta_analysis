"""Bind the retained project to the same read-only evidence throughout stages 02, 04 and 05."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from template_literature_meta_analysis.config import (
    DEFAULT_MAX_FEATURES,
    DEFAULT_MIN_YEAR,
    DEFAULT_N_TOPICS,
    DEFAULT_SEED,
    resolve_manuscript_dir,
)
from template_literature_meta_analysis.reporting import file_sha256, unique_fields

RETAINED_FILES = frozenset({
    "corpus.jsonl",
    "retrieval_report.json",
    "fulltext_assessment.json",
    "assertion_summary.json",
    "hypothesis_scores.json",
    "hypothesis_trends.json",
    "reproducibility_summary.json",
    "reproducibility_scores.json",
})
RETAINED_OPTIONS = {
    "min_year": DEFAULT_MIN_YEAR,
    "max_features": DEFAULT_MAX_FEATURES,
    "n_topics": DEFAULT_N_TOPICS,
    "seed": DEFAULT_SEED,
}


def _read(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular retained file: {path.name}")
    return path.read_bytes()


def _options_match(options: object) -> bool:
    return isinstance(options, dict) and all(
        type(options.get(key)) is int and options[key] == value for key, value in RETAINED_OPTIONS.items()
    )


@dataclass(frozen=True)
class ReviewedInputs:
    """The manifest binds all eight evidence files, the live configuration and stage 02 defaults."""

    manifest_sha256: str
    corpus_sha256: str
    config_sha256: str

    def check_scope(self, scope: object) -> None:
        if (
            not isinstance(scope, dict)
            or scope.get("input_kind") != "analysis"
            or scope.get("retained_manifest_sha256") != self.manifest_sha256
            or scope.get("corpus_sha256") != self.corpus_sha256
            or scope.get("config_sha256") != self.config_sha256
            or not _options_match(scope)
        ):
            raise ValueError("Stage 02 inputs or options differ from the retained input manifest")


def reviewed_inputs(project: Path, output: Path, *, analysis: bool = False) -> ReviewedInputs | None:
    """Check project-local evidence only. External demos and unpinned projects cannot gain a binding."""
    if output.resolve() != (project / "output").resolve():
        return None
    source = resolve_manuscript_dir(project)
    path = source / "retained_inputs.json"
    if not path.is_symlink() and not path.exists():
        return None
    data = output / "data"
    marker = output / "synthetic_demo.json"
    if (
        output.is_symlink() or data.is_symlink() or source.is_symlink() or source.parent.is_symlink()
        or marker.is_symlink() or marker.exists()
    ):
        raise ValueError("Linked or synthetic paths cannot supply retained evidence")
    raw = _read(path)
    manifest = json.loads(raw, object_pairs_hook=unique_fields)
    if not isinstance(manifest, dict) or manifest.get("schema") != "retained-analysis/v2":
        raise ValueError("Invalid retained input manifest")
    hashes = manifest.get("data_sha256")
    options = manifest.get("analysis_options")
    config = file_sha256(source / "config.yaml")
    if (
        not isinstance(hashes, dict) or set(hashes) != RETAINED_FILES
        or not _options_match(options) or options != RETAINED_OPTIONS
        or manifest.get("config_sha256") != config
        or any(file_sha256(data / name) != digest for name, digest in hashes.items())
    ):
        raise ValueError("Reviewed inputs, settings or configuration changed")
    reviewed = ReviewedInputs(hashlib.sha256(raw).hexdigest(), hashes["corpus.jsonl"], config)
    if analysis:
        report = json.loads(_read(data / "descriptive_stats.json"), object_pairs_hook=unique_fields)
        reviewed.check_scope(report.get("analysis_scope") if isinstance(report, dict) else None)
    return reviewed


def recheck_inputs(project: Path, output: Path, expected: ReviewedInputs | None, *, analysis: bool = False) -> None:
    """Also detect removal or replacement of the source manifest during a stage."""
    if reviewed_inputs(project, output, analysis=analysis) != expected:
        raise ValueError("The retained input manifest changed during this stage")
