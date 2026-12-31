# Analysis Tests (`tests/analysis/`)

This directory tests the quantitative, text, and temporal analytic functions executing on top of the derived corpus.

## Focus Areas

- Keyword-based taxonomy mapping (Domain A/B/C)
- Citation network dynamics (PageRank/Centrality)
- Mathematical consistency in TF-IDF and NMF text topic modeling systems.

## Running the Tests

After [standalone setup](../../STANDALONE.md#validation-commands), use the
focused commands below from the checkout root. Run the
[full local checks](../verification.md) separately for coverage.

```bash
# Run all analysis tests
python -IB -m pytest tests/analysis/ -v

# Check specific classifier edges
python -IB -m pytest tests/analysis/test_subfield_classifier.py -v
```

See **[AGENTS.md](../../tests/analysis/AGENTS.md)** for detailed module logic verification protocols.
