"""Subfield classification variables."""

from __future__ import annotations

from template_literature_meta_analysis.manuscript.variables.context import ExtractContext
from template_literature_meta_analysis.manuscript.variables.formatters import humanize_key, humanize_list


def extract_subfields(ctx: ExtractContext) -> dict[str, str]:
    """Show all analyzed records but rank only matched domains."""
    subfield_cfg = ctx.cfg.get("project_config", {}).get("subfield_keywords", {}) or {}
    subfield_names = [name for name in subfield_cfg if name != "unclassified"]
    variables = {
        "N_SUBFIELDS": str(len(subfield_names)),
        "SUBFIELD_LIST": humanize_list([humanize_key(k) for k in subfield_names]),
    }
    counts = ctx.load_json("subfield_classification.json")
    if any(type(value) is not int or value < 0 for value in counts.values()):
        counts = {}
    total = sum(counts.values())
    # Match the donut threshold on unrounded counts, before formatting the percentages.
    small = [
        f"{humanize_key(name)} ({count})"
        for name, count in counts.items()
        if type(count) is int and 0 < count < 0.02 * total
    ]
    if not total:
        variables["OTHER_SLICE_DETAIL"] = "The composition of Other is unavailable."
    elif small:
        variables["OTHER_SLICE_DETAIL"] = f"Other contains only {humanize_list(small)}."
    else:
        variables["OTHER_SLICE_DETAIL"] = "No group contributes to Other."
    table_rows = ["| Subfield | Papers | Share |", "| --- | --- | --- |"]
    if not subfield_names:
        subfield_names = [k for k in counts if not str(k).startswith("_") and k != "unclassified"]
    table_names = list(subfield_names)
    if "unclassified" in counts:
        table_names.append("unclassified")
    for name in table_names:
        count = counts.get(name)
        share = f"{count / total * 100:.1f}%" if count is not None and total else "—"
        table_rows.append(f"| {humanize_key(name)} | {count if count is not None else '—'} | {share} |")
    variables["SUBFIELD_TABLE"] = "\n".join(table_rows)
    if total > 0 and any(counts.get(name, 0) > 0 for name in subfield_names):
        top_name = max(subfield_names, key=lambda n: counts.get(n, 0))
        variables["TOP_SUBFIELD"] = humanize_key(top_name)
        variables["TOP_SUBFIELD_PCT"] = f"{counts.get(top_name, 0) / total * 100:.1f}"
    else:
        variables["TOP_SUBFIELD"] = "—"
        variables["TOP_SUBFIELD_PCT"] = "—"
    return variables
