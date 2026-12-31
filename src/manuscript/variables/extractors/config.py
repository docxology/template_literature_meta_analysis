"""Config-driven domain tokens."""

from __future__ import annotations

import json
import re

from template_literature_meta_analysis.manuscript.variables.context import ExtractContext
from template_literature_meta_analysis.manuscript.variables.formatters import humanize_list, latex_number


def _retrieval_summary(ctx: ExtractContext, labels: set[str]) -> str:
    """Describe recorded attempts and pre-filter returns, without inferring corpus origin."""
    unknown = "Engine coverage is unavailable from the retained retrieval evidence."
    try:
        report = ctx.load_json("retrieval_report.json")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return unknown
    rows = report.get("engines")
    if (
        report.get("run_mode") != "retrieval"
        or type(report.get("corpus_records")) is not int
        or report["corpus_records"] != ctx.corpus_size
        or not isinstance(rows, list)
        or not rows
    ):
        return unknown

    # One arXiv adapter can issue several separately recorded queries.
    attempted: dict[str, bool] = {}
    for row in rows:
        if not isinstance(row, dict):
            return unknown
        status = row.get("status")
        if status == "skipped":
            continue
        name = re.sub(r"^arXiv\[\d+\]$", "arXiv", str(row.get("source", "")))
        fetched = row.get("fetched")
        if name not in labels or status not in ("ok", "partial", "error") or type(fetched) is not int or fetched < 0:
            return unknown
        if status == "error" and fetched:
            return unknown
        attempted[name] = attempted.get(name, False) or fetched > 0

    if not attempted:
        return "The retrieval report records no engine attempts."
    returned = [name for name, has_records in attempted.items() if has_records]
    noun = "engine" if len(attempted) == 1 else "engines"
    summary = f"The retrieval report records attempts for {len(attempted)} {noun} ({humanize_list(list(attempted))})."
    if not returned:
        return summary + " None returned records."
    return summary + f" Of these, {len(returned)} returned records before filtering ({humanize_list(returned)})."


def extract_config_tokens(ctx: ExtractContext) -> dict[str, str]:
    """Extract configuration-based template variables.

    Returns domain-agnostic configuration tokens including search terms,
    enabled engines, and corpus size. Handles missing configuration gracefully
    with sensible fallbacks.
    """
    variables: dict[str, str] = {}

    # Search configuration with fallbacks
    search_cfg = ctx.cfg.get("project_config", {}).get("search", {})
    term = str(search_cfg.get("term") or "the target topic")
    variables["SEARCH_TERM"] = term
    variables["SEARCH_TERM_TITLE"] = term.title()

    # Keywords and relevance terms
    keywords = ctx.cfg.get("keywords") or []
    variables["KEYWORDS_LIST"] = ", ".join(str(k) for k in keywords)
    rel_kw = search_cfg.get("relevance_keywords") or []
    variables["KEYWORDS_RELEVANCE"] = ", ".join(str(k) for k in rel_kw)

    # Engine configuration with pretty names
    engines_cfg = search_cfg.get("engines") or {}
    engine_labels = {
        "arxiv": "arXiv",
        "openalex": "OpenAlex",
        "semantic_scholar": "Semantic Scholar",
        "crossref": "Crossref",
        "pubmed": "PubMed",
        "sovietrxiv": "SovietRxiv",
        "chinarxiv": "ChinaRxiv",
        "europepmc": "Europe PMC",
        "biorxiv": "bioRxiv",
        "medrxiv": "medRxiv",
    }

    # These existing tokens describe configuration only.
    enabled = [engine_labels.get(name, name) for name, on in engines_cfg.items() if on]
    if not engines_cfg:
        enabled = list(engine_labels.values())

    variables["N_ENGINES"] = str(len(enabled))
    variables["ENGINE_LIST"] = humanize_list(enabled) or "none"
    variables["RETRIEVAL_SUMMARY"] = _retrieval_summary(ctx, set(engine_labels.values()))

    corpus_size = ctx.corpus_size
    variables["CORPUS_SIZE"] = str(corpus_size)
    variables["CORPUS_SIZE_LATEX"] = latex_number(corpus_size)

    return variables
