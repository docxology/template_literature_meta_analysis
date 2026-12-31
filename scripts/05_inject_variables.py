#!/usr/bin/env python3
"""Manuscript variable injection script (thin wrapper)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from _bootstrap import bootstrap_project

PROJECT_ROOT = bootstrap_project()

from infrastructure.core.logging.utils import get_logger, log_operation
from infrastructure.rendering.manuscript_injection import validate_project_selection
from template_literature_meta_analysis.manuscript.variables import compute_variables, inject_variables
from template_literature_meta_analysis.manuscript.variables.hydration import (
    hydrate_resolved_manuscript_tree,
    require_render_roster,
    validate_resolved_hydration_paths,
)
from template_literature_meta_analysis.retained_inputs import recheck_inputs, reviewed_inputs

logger = get_logger(__name__)


def resolve_project_dir(project_name: str) -> Path:
    """Validate this project-local script's explicit owner context."""
    return validate_project_selection(PROJECT_ROOT, project_name)


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Inject pipeline variables into manuscript templates")
    parser.add_argument("--project", default=PROJECT_ROOT.name)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true")
    modes.add_argument(
        "--check-render-inputs", action="store_true",
        help="Verify current substitutions, private replay map and SDK render inputs without writing",
    )
    args = parser.parse_args()

    project_dir = resolve_project_dir(args.project)
    manuscript_dir = validate_resolved_hydration_paths(project_dir)
    output_dir = project_dir / "output"
    if not output_dir.exists():
        logger.error("Output directory not found: %s", output_dir)
        return 1

    marker = output_dir / "synthetic_demo.json"
    if marker.exists() or marker.is_symlink():
        logger.error("Synthetic demonstration output cannot hydrate the retained manuscript")
        return 1

    try:
        reviewed = reviewed_inputs(project_dir, output_dir, analysis=True)
    except (OSError, ValueError) as exc:
        logger.error("Cannot verify the retained input manifest: %s", exc)
        return 1

    with log_operation("Manuscript variable injection"):
        variables = compute_variables(output_dir)
        manifest = manuscript_dir / "retained_inputs.json"
        if (manifest.exists() or manifest.is_symlink()) and "RETAINED_PROVENANCE" not in variables:
            logger.error("The retained input manifest does not match the current analysis")
            return 1
        if "RETAINED_PROVENANCE" in variables:
            from template_literature_meta_analysis.visualization.figure_runner import require_report_figures

            require_report_figures(output_dir, manuscript_dir / "config.yaml")

        def render(filename: str, content: str) -> str:
            return inject_variables(content, variables, filename=filename)

        recheck_inputs(project_dir, output_dir, reviewed, analysis=True)
        if args.check_render_inputs:
            require_render_roster(project_dir, variables)
            recheck_inputs(project_dir, output_dir, reviewed, analysis=True)
            logger.info("Verified hydrated manuscript and SDK render inputs")
            return 0

        require_render_roster(project_dir, variables, before_hydration=True)
        files_changed, total_injected = hydrate_resolved_manuscript_tree(
            project_dir, render, dry_run=args.dry_run, variables=variables
        )
        if not args.dry_run:
            require_render_roster(project_dir, variables)
        recheck_inputs(project_dir, output_dir, reviewed, analysis=True)

        logger.info(
            "Variable injection complete: %d variables injected across %d files",
            total_injected,
            files_changed,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
