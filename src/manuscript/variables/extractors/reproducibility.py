"""Reproducibility-assessment aggregate scores and low-scoring-paper table.

Reads the two artifacts written by :func:`reproducibility.runner.run_reproducibility_pipeline`:

- ``reproducibility_summary.json`` -- corpus-level aggregates
  (``mean_composite_score``, ``n_papers_scored``, ``n_low_score``,
  ``low_score_threshold``).
- ``reproducibility_scores.json`` -- per-paper
  :class:`~reproducibility.scoring.ReproducibilityScore` dicts, keyed by
  ``paper_id``.

Both files are optional (the reproducibility-assessment stage is opt-in, same
as the knowledge-graph stage in :mod:`manuscript.variables.extractors.hypotheses`):
when either is not yet generated, ``ctx.load_json`` returns ``{}`` and this
extractor emits placeholder values rather than raising.
"""

from __future__ import annotations

from template_literature_meta_analysis.manuscript.variables._logging import logger
from template_literature_meta_analysis.manuscript.variables.context import ExtractContext

_DEFAULT_LOW_SCORE_THRESHOLD = 0.5
_MAX_TABLE_ROWS = 15
_TABLE_HEADER = ["| Paper | Composite | Content | Structural |", "| --- | --- | --- | --- |"]


def _workflow_coverage(scores: dict[str, object]) -> str:
    """Count reported extraction and quote checks without rating individual papers."""
    rows = [row for row in scores.values() if isinstance(row, dict)]
    if not rows or len(rows) != len(scores):
        return "No usable workflow score records are available."
    node_counts = [row.get("n_nodes") for row in rows]
    known = [n for n in node_counts if type(n) is int and n >= 0]
    rates = [row.get("quote_verification_rate") for row in rows]
    observed = [rate for rate in rates if type(rate) in (float, int) and 0 <= rate <= 1]
    return (
        f"The retained file has {len(rows)} workflow score records. "
        f"Node counts are available for {len(known)} records, including {known.count(0)} with no nodes. "
        f"Quote verification rates were recorded for {len(observed)}, including {observed.count(0)} at zero. "
        f"Rates were missing or invalid for {len(rows) - len(observed)}."
    )


def _valid_score(value: object) -> bool:
    return type(value) in (float, int) and 0 <= value <= 1


def _display_score(value: object) -> str:
    return f"{value:.3f}" if _valid_score(value) else "pending"


def extract_reproducibility(ctx: ExtractContext) -> dict[str, str]:
    """Process extract reproducibility."""
    variables: dict[str, str] = {}
    summary = ctx.load_json("reproducibility_summary.json")
    scored = summary.get("n_papers_scored")
    low = summary.get("n_low_score")
    available = type(scored) is int and scored >= 0
    variables["REPRODUCIBILITY_N_PAPERS_SCORED"] = str(scored) if available else "pending"
    variables["REPRODUCIBILITY_LOW_SCORE_COUNT"] = (
        str(low) if available and type(low) is int and 0 <= low <= scored else "pending"
    )
    variables["REPRODUCIBILITY_MEAN_SCORE"] = (
        _display_score(summary.get("mean_composite_score")) if available and scored else "pending"
    )
    low_score_threshold = summary.get("low_score_threshold", _DEFAULT_LOW_SCORE_THRESHOLD)

    scores = ctx.load_json("reproducibility_scores.json")
    variables["WORKFLOW_COVERAGE"] = _workflow_coverage(scores)
    table_rows = list(_TABLE_HEADER)
    if scores and _valid_score(low_score_threshold):
        low_scoring = [
            (paper_id, data)
            for paper_id, data in scores.items()
            if isinstance(data, dict) and _valid_score(data.get("composite_score"))
            and data["composite_score"] < low_score_threshold
        ]
        low_scoring.sort(key=lambda item: item[1]["composite_score"])
        for paper_id, data in low_scoring[:_MAX_TABLE_ROWS]:
            table_rows.append(
                f"| {str(paper_id)[:40]} | {_display_score(data.get('composite_score'))} "
                f"| {_display_score(data.get('content_score'))} | {_display_score(data.get('structural_score'))} |"
            )
    else:
        logger.info("Workflow score rows or threshold unavailable")
    variables["REPRODUCIBILITY_TABLE"] = "\n".join(table_rows)
    return variables
