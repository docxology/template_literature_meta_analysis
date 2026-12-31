# Literature Tests (`tests/literature/`)

These tests use synthetic records and a local HTTP server.

## Focus Areas

- Parse Atom XML and JSON responses and exercise retries and pagination.
- Check canonical identifiers, duplicate handling and both retrieval reports.

## Running the Tests

After [standalone setup](../../STANDALONE.md#validation-commands), use the
focused commands below from the checkout root. Run the
[full local checks](../verification.md) separately for coverage.

```bash
python -IB -m pytest tests/literature/ -v

# Check deduplication and retrieval reports
python -IB -m pytest tests/literature/test_corpus.py tests/literature/test_search_runner_httpserver.py -v
```

See the [test guide](../../tests/literature/AGENTS.md) for local HTTP fixture requirements.
