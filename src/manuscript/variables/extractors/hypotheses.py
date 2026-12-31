"""Report configuration and aggregate history without attributing unbound scores."""

from __future__ import annotations

from template_literature_meta_analysis.knowledge_graph.hypothesis import configured_hypothesis_id
from template_literature_meta_analysis.manuscript.variables._logging import logger
from template_literature_meta_analysis.manuscript.variables.context import ExtractContext
from template_literature_meta_analysis.manuscript.variables.formatters import latex_number


def extract_hypotheses(ctx: ExtractContext) -> dict[str, str]:
    """Process extract hypotheses."""
    variables: dict[str, str] = {}
    assertion = ctx.load_json("assertion_summary.json")
    if type(assertion.get("total_assertions")) is int and assertion["total_assertions"] >= 0:
        total_assertions = assertion["total_assertions"]
        variables["TOTAL_ASSERTIONS"] = latex_number(total_assertions)
        variables["TOTAL_ASSERTIONS_RAW"] = str(total_assertions)
        type_counts = assertion.get("type_counts")
        variables["ASSERTION_SUPPORT_PCT"] = "pending"
        variables["ASSERTION_CONTRADICT_PCT"] = "pending"
        if isinstance(type_counts, dict):
            supports = type_counts.get("supports")
            contradicts = type_counts.get("contradicts")
            if (
                type(supports) is int and type(contradicts) is int and min(supports, contradicts) >= 0
                and 0 < supports + contradicts <= total_assertions
            ):
                directional = supports + contradicts
                variables["ASSERTION_SUPPORT_PCT"] = f"{supports / directional * 100:.1f}"
                variables["ASSERTION_CONTRADICT_PCT"] = f"{contradicts / directional * 100:.1f}"
    else:
        logger.info("Retained assertion count unavailable")
        variables["TOTAL_ASSERTIONS"] = "pending"
        variables["TOTAL_ASSERTIONS_RAW"] = "pending"

    # An ID match alone cannot verify the exact claim, prompt or extraction history.
    # Do not expose legacy numeric aliases or per-ID direction counts to other templates.
    scores = ctx.load_json("hypothesis_scores.json")
    hyp_defs = ctx.cfg.get("project_config", {}).get("hypothesis_definitions", {}) or {}
    variables["N_HYPOTHESES"] = str(len(hyp_defs))

    hyp_list_parts: list[str] = []
    hyp_table = ["| ID | Configured hypothesis | Scope | Score status |", "| --- | --- | --- | --- |"]
    for hid, hdef in hyp_defs.items():
        evidence_id = configured_hypothesis_id(hid, hdef)
        hname = str(hdef.get("name", hid))
        hscope = str(hdef.get("scope", ""))
        hyp_list_parts.append(f"{hid} {hname}")
        # A zero-cap run can create every score key even without a single assertion.
        has_record = evidence_id in scores and variables["TOTAL_ASSERTIONS_RAW"] != "0"
        status = "withheld" if has_record else "pending"
        hyp_table.append(f"| {hid} | {hname} | {hscope} | {status} |")
    variables["HYPOTHESIS_LIST"] = "; ".join(hyp_list_parts)
    variables["HYPOTHESIS_TABLE"] = "\n".join(hyp_table)
    return variables
