# Reproducibility Tests (`tests/reproducibility/`)

Test suite for verifying workflow-graph construction, content/structural
reproducibility scoring, prompt construction, and LLM extraction/pipeline
orchestration without relying on an active network connection.

## Focus Areas

- Dependency-reference resolution into directed edges vs. dangling-reference
  counting.
- Content score (`Rc`) renormalization and structural score (`Rs`) fixed
  convex combination, hand-checked against literal fixtures.
- Composite score (`R = sqrt(Rc * Rs)`) no-compensation and zero-division
  safety.
- Incremental extraction resume, fulltext-availability gating, and
  unparseable-PDF vs. no-fulltext distinction in the pipeline summary.

## Running the Tests

Follow the [standalone setup](../../STANDALONE.md#validation-commands).
Run the [focused tests](../../docs/testing/reproducibility.md) from the checkout root
and the [full local checks](../../docs/verification.md) for coverage.
See [AGENTS.md](AGENTS.md) for the module’s testing requirements.
