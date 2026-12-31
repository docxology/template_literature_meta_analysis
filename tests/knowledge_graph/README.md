# Knowledge Graph Tests (`tests/knowledge_graph/`)

Test suite for verifying the probabilistic evidence scoring, nanopublication structuring, and LLM string parsing pipelines without relying on an active network connection.

## Focus Areas

- Progressive JSON-parsing fallback logic recovering hallucinated schema breaks.
- Citation-weighted hypothesis bounds checking.
- Output validation for TriG / RDF and JSONL semantic compliance constraints.

## Running the Tests

Follow the [standalone setup](../../STANDALONE.md#validation-commands).
Run the [focused tests](../../docs/testing/knowledge_graph.md) from the checkout root
and the [full local checks](../../docs/verification.md) for coverage.
See [AGENTS.md](AGENTS.md) for the module’s testing requirements.
