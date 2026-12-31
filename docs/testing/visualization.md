# Visualization Tests (`tests/visualization/`)

The visualization tests use the headless `Agg` backend and synthetic inputs.

## Focus Areas

- Render figures to temporary files and verify that the files contain data.
- Check plotting configuration and behavior with empty inputs.

## Running the Tests

After [standalone setup](../../STANDALONE.md#validation-commands), use the
focused commands below from the checkout root. Run the
[full local checks](../verification.md) separately for coverage.

```bash
python -IB -m pytest tests/visualization/ -v
```

See the [test guide](../../tests/visualization/AGENTS.md) for the headless rendering checks.
