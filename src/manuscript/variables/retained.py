"""Authorize retained-specific wording only for its reviewed, content-bound inputs."""

from __future__ import annotations

from template_literature_meta_analysis.manuscript.variables.context import ExtractContext
from template_literature_meta_analysis.retained_inputs import reviewed_inputs


def matches_retained_inputs(ctx: ExtractContext) -> bool:
    """A matching row count alone cannot establish the origin of the corpus."""
    if ctx.corpus_size <= 0:
        return False
    try:
        if reviewed_inputs(ctx.project_root, ctx.output_dir, analysis=True) is None:
            return False
    except (OSError, ValueError):
        return False
    report = ctx.load_json("retrieval_report.json")
    return (
        report.get("run_mode") == "retrieval"
        and type(report.get("corpus_records")) is int
        and report["corpus_records"] == ctx.corpus_size
        and isinstance(report.get("engines"), list)
        and any(
            isinstance(row, dict) and row.get("status") in {"ok", "partial"}
            and type(row.get("fetched")) is int and row["fetched"] > 0
            for row in report["engines"]
        )
    )
