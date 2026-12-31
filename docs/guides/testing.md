# Testing

[Install the platform wheel and development dependencies](../../STANDALONE.md#validation-commands)
before running the [local checks](../verification.md) from the checkout root.
The suite in `tests/` uses real files, synthetic data and local HTTP responses.
The full command enforces 90% coverage of `src/`.

Hosted Actions are disabled. The workflow definitions alone provide no test
results. Record the tested commit, command, outcome and skips.
