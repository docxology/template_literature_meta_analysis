# Local verification

Hosted GitHub Actions are disabled by design for this repository. The
[test workflow](../.github/workflows/ci.yml) and
[manuscript workflow](../.github/workflows/manuscript-validation.yml) define
steps. A hosted result requires a separate run record for the same commit.

## Local commands

From the standalone checkout root, follow the
[standalone setup](../STANDALONE.md#validation-commands) through installation.
Use Python 3.14 or 3.15, the pinned platform wheel and the project’s `dev`
extra. Dependency preparation can require network access. The checks below
use local files, synthetic fixtures and loopback HTTP servers.

```bash
(
  set -e
  python scripts/check_docs_links.py
  python -m pip check
  python -IB -m pytest tests/ --cov=src --cov-fail-under=90
  render_dir="$(mktemp -d)"
  python .github/checks/render_manuscript.py --root . --output-dir "$render_dir" --formats md
  python .github/checks/render_manuscript.py --root . --output-dir "$render_dir" --check
)
```

## What the checks cover

- The link checker checks relative targets in public Markdown outside staged
  manuscript chapters and excluded directories. It does not fetch external URLs.
- `pip check` checks installed dependencies. The suite exercises the checkout’s
  source and requires at least 90% coverage with branch measurement enabled.
  Installed-wheel acceptance and live provider checks require separate evidence.
- The Markdown check uses only the sections listed in
  [the configuration](manuscript/config.yaml) under `files`. These are
  `standard/standard_overview.md`, `06_appendix_tooling.md` and `99_references.md`.
  The overview lives in a subdirectory so the paper renderer discovers only
  the numbered chapters that the variable injection stage hydrates.
  It checks source and temporary output hashes. The manuscript workflow specifies
  Python 3.12, while the local commands use the prepared project interpreter.
  The check excludes the tokenized abstract and results. It neither regenerates
  the tracked analysis, figures or manuscript nor verifies their scientific claims.

For an [offline demonstration](quickstart.md#execute-the-offline-demonstration),
check the synthetic marker, metadata assessment and 17 labeled charts in the
new directory. Verify that the original project output is unchanged. End the
demonstration there. Verify the actual row count and generator settings,
including the seed, against every row and the marker. Check that ordinary
analysis refuses a standalone fixture before it produces any results.

Before publishing revised engine or subfield counts, follow the
[retained report procedure](rendering_pipeline.md#rebuild-the-retained-report)
in a separate source project. Verify the configuration and all eight reviewed
inputs before and after each command. Check the stage 02 options and manifest
digest, graph computation status and finite ranking rows, including valid
zeros. Run a stage 05 dry run and inspect its result before writing. Check
the new registry and image digests, all numbered chapters, and each table and
figure reference. Verify observed engine attempts and returns separately from
the enabled engines. Include unmatched records in the subfield counts.

## Container reference

The vendored `_template_resources/infrastructure/docker/` assets are
reference-only. `docker-compose.yml` expects the canonical
`<project>/infrastructure/docker/` layout with root `pyproject.toml`,
`uv.lock`, and `.python-version` (pinned `3.14`). Materialize the directory
before invoking Compose, as documented in
[`_template_resources/infrastructure/docker/README.md`](../_template_resources/infrastructure/docker/README.md).
`tests/test_docker_reference_inputs.py` verifies the Dockerfile dependency
`COPY` inputs, root runtime pin and materialized Compose build context
offline; no container build or Docker daemon is exercised.

Record the commit, interpreter, commands, outcomes and any skips or failures
in the review or release record. Keep the intended version consistent across
`pyproject.toml`, `docs/manuscript/config.yaml`, `CITATION.cff`, `codemeta.json`
and `.zenodo.json`. Document changes in the [changelog](../CHANGELOG.md).
