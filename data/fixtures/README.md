# `data/fixtures/`

Committed synthetic records for deterministic offline checks.

`modafinil_corpus.jsonl` is a synthetic corpus (80 records, reserved `10.5555/`
test DOIs, generated authors) produced by
[`scripts/generate_fixture_corpus.py`](../../scripts/generate_fixture_corpus.py)
(logic in [`src/literature/fixture_corpus.py`](../../src/literature/fixture_corpus.py)).
Run the [offline demonstration](../../docs/quickstart.md#execute-the-offline-demonstration)
in a prepared project. The generator creates fresh synthetic inputs and labeled
figures in a separate directory. The `--out` alternative writes only a new
fixture file outside project output. Each new row includes the generator,
seed, term and count. Preserve the earlier committed fixture as supplied.
Ordinary analysis refuses generated rows. Use the demonstration for labeled
charts. Neither route hydrates retained chapters or supplies evidence about
modafinil.

See the [local verification guide](../../docs/verification.md) for the separate checks.
