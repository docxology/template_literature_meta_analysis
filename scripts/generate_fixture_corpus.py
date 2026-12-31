#!/usr/bin/env python3
"""Run the isolated synthetic demo or create a new standalone fixture file."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from _bootstrap import bootstrap_project

PROJECT_ROOT = bootstrap_project()

from template_literature_meta_analysis.literature.fixture_corpus import DEFAULT_N, DEFAULT_SEED, DEFAULT_TERM
from template_literature_meta_analysis.offline_demo import run_offline_demo, write_fixture


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--demo", action="store_true", help="Run the fixed synthetic example in a new directory")
    action.add_argument("--out", type=Path, help="Create only a new fixture JSONL outside project output")
    parser.add_argument("--parent", type=Path, help="Existing parent for --demo, outside the project")
    parser.add_argument("--dpi", type=int, help="Demo chart resolution (default 150)")
    parser.add_argument("--term", default=DEFAULT_TERM, help="ID stem for --out. The example text stays fixed.")
    parser.add_argument("--n", type=int, default=DEFAULT_N)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    if args.demo:
        if (args.term, args.n, args.seed) != (DEFAULT_TERM, DEFAULT_N, DEFAULT_SEED):
            parser.error("Only --out accepts custom fixture settings")
        root = run_offline_demo(PROJECT_ROOT, parent=args.parent, dpi=150 if args.dpi is None else args.dpi)
        print(f"Synthetic demonstration complete: {root}")
    else:
        if args.parent is not None or args.dpi is not None or args.n <= 0:
            parser.error("Use --out with a positive record count and no demo options")
        write_fixture(PROJECT_ROOT, args.out, term=args.term, n=args.n, seed=args.seed)
        print(f"Synthetic fixture: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
