"""Placeholder injection into manuscript markdown."""

from __future__ import annotations

import math
import re

from template_literature_meta_analysis.graph_report import RANKINGS
from template_literature_meta_analysis.manuscript.variables._logging import logger

_MISSING = {
    "", "pending", "n/a", "nan", "+nan", "-nan", "inf", "-inf", "+inf", "infinity", "-infinity",
    "+infinity", "none", "null", "unavailable", "—",
}
_GRAPH_TABLES = {f"TOP_{name.upper()}_TABLE" for name in RANKINGS}


def _available(name: str, value: str) -> bool:
    """Check cells as well as the container. Only the hypothesis status may intentionally be pending."""
    if not isinstance(value, str) or value.strip().casefold() in _MISSING:
        return False
    if name in {"REFERENCE_COVERAGE", "IN_DEGREE_SUMMARY"}:
        return "unavailable" not in value.casefold()
    if not name.endswith("_TABLE"):
        return True
    lines = value.strip().splitlines()
    if len(lines) < 3 or any(not line.startswith("|") or not line.endswith("|") for line in lines):
        return False
    rows = [[cell.strip() for cell in line[1:-1].split("|")] for line in lines]
    if not rows[0] or any(len(row) != len(rows[0]) for row in rows):
        return False
    if any(not re.fullmatch(r":?-{3,}:?", cell) for cell in rows[1]):
        return False
    for position, cells in enumerate(rows[2:], 1):
        if name == "HYPOTHESIS_TABLE":
            if len(cells) != 4 or cells[-1] not in {"pending", "withheld"}:
                return False
            cells = cells[:-1]
        if any(cell.strip("` ").casefold() in _MISSING for cell in cells):
            return False
        if name in _GRAPH_TABLES:
            if len(cells) != 3 or cells[0] != str(position):
                return False
            try:
                if not math.isfinite(float(cells[-1])):
                    return False
            except ValueError:
                return False
    return True


def inject_variables(
    content: str,
    variables: dict[str, str],
    filename: str = "<unknown>",
    lenient: bool = False,
) -> str:
    """Process inject variables."""
    replaced_count = 0
    missing_vars: list[str] = []

    def replacer(match: re.Match[str]) -> str:
        """Process replacer."""
        nonlocal replaced_count
        var_name = match.group(1)
        if "RETAINED_PROVENANCE" in variables and not _available(var_name, variables.get(var_name, "")):
            raise RuntimeError(f"Unavailable retained measurement in {filename}: {var_name}")
        if var_name in variables:
            replaced_count += 1
            return variables[var_name]
        missing_vars.append(var_name)
        return match.group(0)

    result = re.sub(r"\{\{(\w+)\}\}", replacer, content)
    if replaced_count > 0:
        logger.info("Injected %d variables into %s", replaced_count, filename)
    if missing_vars:
        unique_missing = sorted(set(missing_vars))
        if lenient:
            logger.warning("Unresolved variables in %s: %s", filename, ", ".join(unique_missing))
        else:
            raise RuntimeError(f"Unresolved variables in {filename}: {', '.join(unique_missing)}")
    return result
