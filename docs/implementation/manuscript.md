# Manuscript Template Engine

Stage 05 reads the reviewed corpus, reports and analysis products. It writes
hydrated chapters under `output/manuscript/`. See the [extractor inventory](../../src/manuscript/README.md)
and the [retained procedure](../rendering_pipeline.md#rebuild-the-retained-report).

The bundled chapters require `RETAINED_PROVENANCE`. A separate
[manifest](../manuscript/retained_inputs.json) binds the source configuration and
original data files. The script verifies the current registry and PNGs before
writing. Missing or inconsistent coverage measurements remain unavailable.
Strict substitution requires nonempty tables and valid cells. Retained graph
measurements need explicit computation status. The default analysis order
preserves the original metadata assessment.

Both source layouts reject links and nonregular destinations before the dry
run or write. Use a private, single-writer project for native replay. The map
uses owner-only permissions and must stay outside publication artifacts.

`HYPOTHESIS_TABLE` gives the status of each configured question by its declared
ID. The paper uses historical assertion counts and workflow coverage separately.
Per-hypothesis score and direction aliases are excluded. Treat the complete
variable map as private. The synthetic demonstration stops before stage 05.

See the [agent guidance](../../src/manuscript/AGENTS.md) for implementation constraints.
