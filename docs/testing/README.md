# Tests - Literature Meta-Analysis

[Prepare the standalone environment](../../STANDALONE.md#validation-commands)
with the pinned platform wheel and development dependencies. Run the
[local checks](../verification.md) from the checkout root. The full suite
enforces the 90% coverage threshold with this command.

```bash
python -IB -m pytest tests/ --cov=src --cov-fail-under=90
```

The suite uses real fixtures, real files, and `pytest-httpserver`; do not add mocks. See the [test map](../../tests/AGENTS.md) and [test patterns](../test-patterns.md).

Use the [implementation index](../implementation/README.md) for module
contracts. For checks of the generated manuscript, follow the
[monorepo rendering workflow](../rendering_pipeline.md).

## Module guides

- [Analysis](analysis.md)
- [Knowledge graph](knowledge_graph.md)
- [Literature](literature.md)
- [Reproducibility](reproducibility.md)
- [Visualization](visualization.md)
