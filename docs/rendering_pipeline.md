# Rendering Pipeline

## Run the offline fixture workflow

After [preparing the project interpreter](../STANDALONE.md#validation-commands),
run this command from the project root.

```bash
.venv/bin/python -IB scripts/generate_fixture_corpus.py --demo
```

The command creates a private `synthetic-litmeta-*` directory under the system
temporary directory. Pass `--parent /path/to/existing-directory` to choose a
parent outside the project. The command prints the new root. Use the final
completion message to distinguish a finished run from an interrupted one.

The generator builds the bundled synthetic example, assesses metadata, runs
stage 02 and calls the complete stage 04 figure producer under that same root.
`synthetic_demo.json` records the generator, seed, corpus size and SHA-256.
The `data/` directory contains the corpus, assessment and analysis products.
The PNGs in `figures/` carry a visible synthetic label. Their registry also
identifies the input kind and records the input and image digests.

Each generated JSONL row carries the generator, term, seed and record count.
Stages 02 and 04 check the fixed demo settings against the marker, the rows
and the actual corpus digest. The stage 02 summary binds the marker bytes.
A standalone `--out` file is for inspection. Ordinary stage 02 rejects generated
rows, including a mixture of generated and other records. Stage 04 refuses
to label them as ordinary analysis. Use `--demo` for synthetic charts.

Stop here for a demonstration. It performs no retrieval, full-text download,
model extraction, manuscript hydration or rendering. A missing search report
does not identify a corpus as synthetic. A zero-paper extraction can create
empty score keys and cannot provide the historical evidence.

## Rebuild the retained report

Use a separate, private project outside any publication or distribution tree.
Keep the historical snapshot intact. Start with fresh output, no linked paths
and a single writer. Verify the [input manifest](manuscript/retained_inputs.json)
against the source configuration and the eight retained files. The v2 manifest
records the historical YAML digest separately from the live digest. Review
the changed allowlist before use. The default order is 02 → 04 → 05. Other
stage descriptions document available tools. Stage 06 runs separately on
new material and refuses an existing assessment or inventory.

Place only the eight reviewed data inputs under
`output/data/`. They include the original corpus and search report, metadata
assessment and historical summaries. Keep the configuration, stage 02 defaults
and the reviewed input files together. Do not regenerate an assessment, rerun
extraction or replace a missing input with a fixture.

From this project root, run the following sequence only after that check.

```bash
.venv/bin/python -IB scripts/02_meta_analysis_pipeline.py &&
.venv/bin/python -IB scripts/04_generate_figures.py --dpi 300 &&
.venv/bin/python -IB scripts/05_inject_variables.py --dry-run
```

Review the dry run and verify the input hashes again. Only then write the
hydrated files.

```bash
.venv/bin/python -IB scripts/05_inject_variables.py
```

Verify all eight input hashes, the configuration and the manifest before and
after each command. Stop on any change. Each retained stage rechecks these
bindings. Stage 02 binds the selection year, feature limit, topic count and
NMF seed. It refuses previous analysis products or existing figures. Stage 04
requires all stage 02 files and checks the configuration, corpus and companion
digests. It builds the [report charts](../src/visualization/README.md) and a
registry in a temporary directory. Its destination must be absent or empty.
A failed chart, missing registry provider or inconsistent file set leaves no
new report in the destination. A complete export requires finite graph
measurements and nonempty PageRank, HITS and betweenness rankings with
recorded computation status. A failed calculation stays unavailable.
Use `--allow-partial` only in a separate fresh directory. A demo subset may
omit companions. To keep “Synthetic demonstration” on its charts, the marker,
corpus, labeling configuration and each present companion must match the
stage 02 summary. A changed or unlisted companion or changed configuration
stops export before drawing. Other partial exports, including detached counts,
show “Unverified diagnostic” on each PNG, caption and text alternative.
The registry records the producing command separately from input origin.
Stage 05 rejects all partial exports for the retained report.

Stage 05 resolves the manuscript source and reads `output/` in its own project.
Changing only the stage 04 destination cannot redirect hydration. The bundled
chapters require `RETAINED_PROVENANCE`, which is unavailable for synthetic,
unverified or changed inputs. Inspect the dry run before any downstream use.
Treat `output/data/manuscript_variables.json` as private because it can include
historical aggregate values and per-paper workflow scores outside the chapters.
Both layouts inspect destination types before computing variables, including
the map and ownership manifest. They reject symbolic links, multiple hard
links and nonregular targets. Existing chapter and auxiliary targets must
match the previous ownership manifest. Unowned numbered chapters stop the
run even if no source file has that name. Enabled transmission bookends
remain under renderer control. Hydration preserves unrelated files. Stage 05
also checks which of them the SDK would include in the paper, both before
writing and against the finished hydration manifest.
The manifest does not establish ownership of the replay map. Stage 05 creates
it with mode `0600` or reuses an identical private map in place. Any difference
in bytes or permissions stops both dry runs and writes before chapter
replacement. Preserve the existing root and use a fresh private project for
changed variables. Writes are confined and atomic per file. Copy only
independently reviewed public artifacts.
A Git ignore rule cannot protect bulk copies. A concurrent writer or I/O
failure can interrupt a sequence of file replacements. Preserve that root
for diagnosis and begin again in a fresh project.

## Verify the hydrated paper

Immediately before the separate render stage, run this read-only check in the
same single-writer project. Stop if it fails or the directory changes.

```bash
.venv/bin/python -IB scripts/05_inject_variables.py --check-render-inputs
```

The SDK must discover exactly the hydrated source chapters, with only
explicitly enabled transmission bookends allowed in addition. The check
requires the exact current variable map at mode `0600` and compares the
normalized results of current substitutions with the files and manifest.
The preamble, configuration and all top-level `.bib` files must also match
their sources and remain identical after the SDK refresh. Native hydration
owns only `references.bib` among bibliographies. The `docs/manuscript` layout
can own several. An extra bibliography or preamble blocks rendering.
Both source and hydrated directories refuse case aliases of `config.yaml`,
`preamble.md` and `references.bib` so a case-insensitive filesystem cannot
open an unowned file under the literal name. Other mixed-case bibliography
names such as `ExtraRefs.bib` remain supported in `docs/manuscript`.
A note such as `notes.md`, a supplement such as `S01_extra.md` or a top-level
`.tex` file can enter the combined paper. These inputs stop the check and
remain untouched. Preserve that directory and hydrate a clean project.
A dry run plans changes and cannot certify a finished roster. Invoking
the shared renderer directly bypasses the project check.

Check every numbered chapter in `output/manuscript/` against its source,
including all substitutions, table anchors, figure paths, captions, alternatives
and references. Resolve `../figures/` from those hydrated chapters. The short
standard Markdown check covers only the files configured for that check.
Review the full paper independently before accepting any scientific or visual
result. The configured adapter list describes the planned search. The retained
report identifies the actual attempts.

Use the monorepo render and validation stages only for a separately reviewed
project with prepared rendering dependencies. Inspect final-size text, legends,
page breaks, diagrams and assets in every requested format. A failed check
calls for diagnosis and a new isolated run. Keep prior products intact.
