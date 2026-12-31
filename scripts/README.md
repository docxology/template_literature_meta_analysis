# Scripts - Literature Meta-Analysis Pipeline

Project-specific stage wrappers. Each script delegates computation to `src/` and handles CLI arguments, paths, logging, and sequencing.

## Stage Commands

Run the synthetic example from the prepared project root.

```bash
.venv/bin/python -IB scripts/generate_fixture_corpus.py --demo
```

`--demo` creates a private directory outside the project, assesses the generated
metadata, runs the analysis and writes labeled charts. It stops before stage 05.
Use `--parent` to select an existing external directory, or `--dpi` to change
chart resolution. The separate `--out PATH` option creates only a new JSONL
fixture. It refuses existing files and project output paths. Each generated
record carries the origin, seed, term and count. Ordinary 02 rejects these
records. Use the demo to analyze a fixture and export labeled charts.

For the bundled manuscript, follow the [retained procedure](../docs/rendering_pipeline.md#rebuild-the-retained-report)
in a separate source project. Verify all retained inputs before running 02, 04
and 05 and confirm their hashes after each step. These three stages are the
entire default allowlist. Run stage 06 separately for new inputs only. It
refuses an existing assessment or inventory. Stage 03 can emit empty score
keys at a zero cap. Preserve the original summaries.

## Pipeline Notes

- Keep the tracked snapshot and complete variable map out of the demonstration.
- Stage 02 requires a fresh analysis destination and records corpus, configuration
  and companion digests in `descriptive_stats.json`.
- Stage 04 accepts only a fresh figure directory. Use `--allow-partial` for
  diagnostics only. Missing registry support or a failed chart aborts the build.
- Stage 05 checks the complete registry for retained chapters. Redirecting 04
  alone leaves 05 looking in the original project.
- Retrieval and model-backed work require separate preparation. For optional
  full-text and reproducibility work, run 11 before 10 in its own workspace.
