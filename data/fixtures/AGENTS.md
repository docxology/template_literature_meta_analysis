# `data/fixtures/` — agent reference

| File | Producer | Contract |
| --- | --- | --- |
| `modafinil_corpus.jsonl` | `scripts/generate_fixture_corpus.py` → `src/literature/fixture_corpus.py::build_synthetic_corpus` | One `Paper.to_dict()` JSON object per line; deterministic for `(term, n, seed)`; byte-stable. |

Use [the synthetic demonstration](../../docs/quickstart.md#execute-the-offline-demonstration)
for analysis. To inspect a regenerated fixture alone, pass `--out` and a
new file path outside project output. Preserve the committed fixture. New exports add
`_fixture_origin` to each generated record. Ordinary analysis rejects them,
including when copied into a different project.
