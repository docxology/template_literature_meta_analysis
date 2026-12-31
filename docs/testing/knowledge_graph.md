# Knowledge Graph Tests (`tests/knowledge_graph/`)

Test suite for verifying the probabilistic evidence scoring, nanopublication structuring, and LLM string parsing pipelines without relying on an active network connection.

## Focus Areas

- Progressive JSON-parsing fallback logic recovering hallucinated schema breaks.
- Citation-weighted hypothesis bounds checking.
- Output validation for TriG / RDF and JSONL semantic compliance constraints.

## Running the Tests

After [standalone setup](../../STANDALONE.md#validation-commands), use the
focused commands below from the checkout root. Run the
[full local checks](../verification.md) separately for coverage.

```bash
# General run
python -IB -m pytest tests/knowledge_graph/ -v

# Target LLM extraction suite (six modules + shared fixtures)
python -IB -m pytest tests/knowledge_graph/test_llm_*.py -v
```

See **[AGENTS.md](../../tests/knowledge_graph/AGENTS.md)** for detailed module logic verification protocols and fixture guidelines.
